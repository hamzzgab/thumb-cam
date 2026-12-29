"""Runs single routines of the camera's program under strict rules, for the tests."""

import random

import known
from firmware import BASE
from openrisc import MASK, STOP, Processor

KEPT = (1, 2, 9, 10, 14, 16, 18, 20, 22, 24, 26, 28, 30)  # a routine must hand these back unchanged
LOST = (3, 4, 5, 6, 7, 8, 12, 13, 15, 17, 19)  # any call may change these


class Routine(Processor):
    """Registers start random, memory outside the program is unknown until set, and all writes are noted."""

    def __init__(self, image, words=None, top=0x85E00, limit=5000):
        super().__init__()
        self.image, self.top, self.limit = image, top, limit
        self.memory = {}
        self.writes = []
        for address, value in (words or {}).items():
            self.put(address, value, 4)

    def byte(self, address):
        if address in self.memory:
            return self.memory[address]
        at = address - BASE
        assert 0x2400 <= at < self.top, f'read of unknown memory {address:x}'
        return self.image[at]

    def load(self, address, size):
        assert address % size == 0
        return sum(self.byte(address + i) << 8 * i for i in range(size))

    def put(self, address, value, size):
        assert address % size == 0
        for i in range(size):
            self.memory[address + i] = value >> 8 * i & 255

    def store(self, address, value, size):
        self.put(address, value, size)
        self.writes.append((address, size))

    def fetch(self, pc):
        return known.program(self.load(pc, 4))

    def run_stub(self, stub):
        super().run_stub(stub)
        for register in LOST:
            self.r[register] = random.getrandbits(32)

    def text(self, address):
        out = b''
        while value := self.byte(address + len(out)):
            out += bytes([value])
        return out.decode()

    def start(self, entry, registers, stubs):
        self.r = [0, *(random.getrandbits(32) for _ in range(31))]
        self.r[9] = STOP
        for register, value in registers.items():
            self.r[register] = value & MASK
        self.stubs = stubs
        kept = [self.r[k] for k in KEPT]
        steps = self.run(entry, self.limit)
        assert [self.r[k] for k in KEPT] == kept, 'a saved register was lost'
        return steps
