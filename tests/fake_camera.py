"""Stand-ins for the camera on USB: they run the real helpers against a made-up chip or clock."""

import random
import struct

import backup as B
import clock
import known
from openrisc import STOP, Processor

KEPT = (1, 2, 10, 14, 16, 18, 20)  # the loader's own registers, which a helper must not lose
WATCHDOG, SELECT, DATA, READY = 0x880C, 0x9000, 0x9250, 0x9248
NOT_SELECTED = 0x4000
IDENTIFY, READ, STATUS, ALLOW, ERASE, PROGRAM = 0x9F, 0x03, 0x05, 0x06, 0x20, 0x02
CLOCK_CONTROL, CLOCK_DATA = 0x88E0, 0x88EC
SET, GET, MARKER = 0xF0, 0xE0, 0x52


class Loader(Processor):
    """The camera in its loader: 64 KB of memory that USB can write, read and run."""

    def __init__(self):
        super().__init__()
        self.memory = bytearray(0x10000)
        self.dev, self.tag, self.ep_in, self.ep_out = self, 0, 0x81, 1
        self.pending = None  # where the next USB data goes
        self.released = False

    def write(self, end, data, timeout=0):
        if self.pending is None:
            self.pending = struct.unpack('<III', data[16:28])[1]
        else:
            self.fill(self.pending, data)
            self.pending = None
        return len(data)

    def fill(self, address, data):
        self.memory[address : address + len(data)] = data
        self.steps.clear()

    def read(self, end, n, timeout=0):
        return struct.pack('<4sIIB', b'USBS', self.tag, 0, 0)

    def rom_read(self, address, n):
        return bytes(self.memory[address : address + n])

    def release(self):
        self.released = True

    def cmd(self, command, n, timeout=0):
        _, parameter, entry = struct.unpack('<III', command[1:13])
        self.run_helper(entry, parameter)

    def load(self, address, size):
        assert address + size <= len(self.memory), f'bad read {address:x}'
        return int.from_bytes(self.memory[address : address + size], 'little')

    def store(self, address, value, size):
        assert address + size <= len(self.memory), f'bad write {address:x}'
        self.memory[address : address + size] = (value & (1 << 8 * size) - 1).to_bytes(size, 'little')
        self.steps.pop(address & ~3, None)
        self.steps.pop(address + size - 1 & ~3, None)

    def fetch(self, pc):
        return known.helper(self.load(pc, 4))

    def run_helper(self, entry, parameter):
        kept = [random.getrandbits(32) for _ in KEPT]
        for register, value in zip(KEPT, kept, strict=True):
            self.r[register] = value
        self.r[3], self.r[9] = parameter, STOP
        self.run(entry, 12_000_000)
        assert [self.r[k] for k in KEPT] == kept, 'a loader register was damaged'


class FakeCamera(Loader):
    """The loader with a storage chip that can only be read."""

    def __init__(self, image, chip=B.CHIP, stuck=False):
        super().__init__()
        self.image, self.chip, self.stuck = image, chip, stuck
        self.selected, self.message, self.commands, self.received = False, [], set(), 0

    def exchange(self, value):
        """One byte to the chip and one back."""
        assert self.selected, 'transfer while chip not selected'
        self.message.append(value)
        return self.answer(self.message, len(self.message))

    def answer(self, message, n):
        if n == 1:
            self.commands.add(message[0])
        elif message[0] == IDENTIFY:
            return self.chip[n - 2]
        elif message[0] == READ and n > 4:
            return self.image[int.from_bytes(message[1:4], 'big') + n - 5]
        return 0

    def select(self, value):
        selected = not value & NOT_SELECTED
        if selected and not self.selected:
            self.message = []
        self.selected = selected

    def set_special(self, number, value):
        if number == SELECT:
            self.select(value)
        # Start-up clears the data register too; only inside the helper's byte routine is it a transfer
        if number == DATA and SELECT in self.special and self.r[9] != STOP:
            self.received = 0 if self.stuck else self.exchange(value & 255)
        super().set_special(number, value)

    def get_special(self, number):
        if number == READY:
            return 0 if self.stuck else 1
        if number == DATA:
            return self.received
        return 0 if number == WATCHDOG else super().get_special(number)

    def run_helper(self, entry, parameter):
        super().run_helper(entry, parameter)
        assert not self.selected, 'chip left selected'


class WritableCamera(FakeCamera):
    """A chip that also erases and programs, with faults to choose from."""

    def __init__(self, image, erase_size=4096, locked=(), fail_once=(), **options):
        super().__init__(bytearray(image), **options)
        self.allowed, self.erase_size = False, erase_size
        self.locked, self.fail_once = set(locked), set(fail_once)
        self.touched = set()

    def answer(self, message, n):
        if message[0] == STATUS and n > 1:
            return self.allowed << 1
        return super().answer(message, n)

    def select(self, value):
        if value & NOT_SELECTED and self.selected:
            self.finish()
        super().select(value)

    def finish(self):
        """The chip acts when it is deselected."""
        command = self.message[0] if self.message else None
        if command == ALLOW:
            self.allowed = True
        if command in (ERASE, PROGRAM):
            assert self.allowed, 'write without enable'
            self.allowed = False
            address = int.from_bytes(bytes(self.message[1:4]), 'big')
            self.change(command, address, address & ~4095)

    def change(self, command, address, block):
        if block in self.locked:
            return
        self.touched.add(block)
        if command == ERASE:
            start = address - address % self.erase_size
            self.image[start : start + self.erase_size] = b'\xff' * self.erase_size
            return
        data = self.message[4:]
        assert address % 256 + len(data) <= 256, 'write crosses a page'
        for i, value in enumerate(data):
            self.image[address + i] &= value
        if block in self.fail_once:
            self.fail_once.discard(block)
            self.image[address] ^= 1


class ClockCamera(Loader):
    """The loader with a clock circuit. `t` is the time that has passed, in seconds."""

    def __init__(self, start, marker=b'RTC\0', ticking=True, dead=False, ignore=False):
        super().__init__()
        self.t = self.last = self.since = 0.0
        self.count = int((start - clock.EPOCH).total_seconds())
        self.marker, self.ticking, self.dead, self.ignore = marker, ticking, dead, ignore
        self.message, self.out, self.sets, self.used = [], 0, 0, set()
        self.special = {CLOCK_CONTROL: 0x1034}

    def cmd(self, command, n, timeout=0):
        assert self.t - self.last < 0.5, 'left idle, camera restarted'
        self.last = self.t
        self.t += 0.01
        super().cmd(command, n, timeout)

    def value(self):
        return self.count + (int(self.t - self.since) if self.ticking else 0)

    def set_special(self, number, value):
        self.used.add(number)
        before = self.special.get(number, 0)
        super().set_special(number, value)
        if number == CLOCK_CONTROL:
            assert not value & 0x200, 'switched on the clock interrupt'
            if value & 0x100 and not before & 0x100:
                self.message = []
                self.latch = struct.pack('>I', self.value())
        if number == CLOCK_DATA:
            assert self.special[CLOCK_CONTROL] & 0x140 == 0x140, 'clock circuit not enabled'
            self.message.append(value)
            self.out = self.answer(self.message[0], len(self.message))

    def answer(self, command, n):
        assert command in (GET, SET, MARKER), hex(command)
        if command == GET and n > 1:
            return self.latch[n - 2]
        if command == MARKER and n > 2:
            assert self.message[1] == 4
            return self.marker[n - 3]
        if command == SET and n == 5:
            self.accept()
        return 0

    def accept(self):
        self.sets += 1
        if not self.ignore:
            self.count = int.from_bytes(bytes(self.message[1:]), 'big')
            self.since = self.t

    def get_special(self, number):
        if number == CLOCK_DATA:
            return self.out
        if number == WATCHDOG:
            return 0
        value = super().get_special(number)
        return value | 8 if number == CLOCK_CONTROL and self.dead else value
