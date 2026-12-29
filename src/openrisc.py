"""The camera's processor (little-endian OpenRISC, no delay slot), one instruction at a time.

`decode` turns an instruction word into a small function run(cpu, pc) that returns the next address. A `cpu`
has registers `r`, a `flag`, and the methods load, store, get_special and set_special.
"""

import operator
from functools import cache

MASK = 0xFFFFFFFF
WORD, HALF, BYTE = 4, 2, 1


class Stuck(Exception):
    """The program did something this simulator does not know or allow."""


def signed(value, bits=32):
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


def signed_div(x, y):
    x, y = signed(x), signed(y)
    quotient = abs(x) // abs(y)
    return quotient if (x < 0) == (y < 0) else -quotient


ARITHMETIC = {
    0: operator.add,
    2: operator.sub,
    3: operator.and_,
    4: operator.or_,
    5: operator.xor,
    8: lambda x, y: x << (y & 31),
    0x48: lambda x, y: x >> (y & 31),
    0x88: lambda x, y: signed(x) >> (y & 31),
    0x306: operator.mul,
    0x309: signed_div,
    0x30A: operator.floordiv,
}
SHIFTS = (ARITHMETIC[8], ARITHMETIC[0x48], ARITHMETIC[0x88])
COMPARE = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)
SIGNED_COMPARE = 8  # comparison numbers from here on treat both sides as signed


class Fields:
    """The parts of an instruction word."""

    def __init__(self, word):
        self.word = word
        self.d, self.a, self.b = word >> 21 & 31, word >> 16 & 31, word >> 11 & 31
        self.low = word & 0xFFFF
        self.offset = signed(self.low, 16) & MASK
        self.split = self.d << 11 | word & 0x7FF  # store and special-register numbers are in two parts
        self.jump = 4 * signed(word & 0x3FFFFFF, 26)


def jump(f):
    return lambda cpu, pc: pc + f.jump


def call(f):
    def run(cpu, pc):
        cpu.r[9] = pc + 4
        return pc + f.jump

    return run


def branch(wanted):
    def build(f):
        return lambda cpu, pc: pc + (f.jump if cpu.flag == wanted else 4)

    return build


def nothing(f):
    return lambda cpu, pc: pc + 4


def jump_register(f):
    return lambda cpu, pc: cpu.r[f.b]


def call_register(f):
    def run(cpu, pc):
        target, cpu.r[9] = cpu.r[f.b], pc + 4
        return target

    return run


def load_high(f):
    def run(cpu, pc):
        cpu.r[f.d] = f.low << 16
        return pc + 4

    return run


def with_constant(action, constant):
    """d = action(a, constant part of the instruction)."""

    def build(f):
        value, d, a = getattr(f, constant), f.d, f.a

        def run(cpu, pc):
            cpu.r[d] = action(cpu.r[a], value) & MASK
            return pc + 4

        return run

    return build


def shift_constant(f):
    kind = f.word >> 6 & 3
    if kind >= len(SHIFTS):
        raise Stuck(f'unknown shift {f.word:08x}')
    action, amount = SHIFTS[kind], f.word & 31

    def run(cpu, pc):
        cpu.r[f.d] = action(cpu.r[f.a], amount) & MASK
        return pc + 4

    return run


def arithmetic(f):
    action = ARITHMETIC.get(f.word & 0x7FF)
    if action is None:
        raise Stuck(f'unknown sum {f.word:08x}')
    d, a, b = f.d, f.a, f.b

    def run(cpu, pc):
        cpu.r[d] = action(cpu.r[a], cpu.r[b]) & MASK
        return pc + 4

    return run


def load(size, extend=False):
    def build(f):
        d, a, offset, bits = f.d, f.a, f.offset, 8 * size

        def run(cpu, pc):
            value = cpu.load(cpu.r[a] + offset & MASK, size)
            cpu.r[d] = signed(value, bits) & MASK if extend else value
            return pc + 4

        return run

    return build


def store(size):
    def build(f):
        a, b, offset = f.a, f.b, signed(f.split, 16)

        def run(cpu, pc):
            cpu.store(cpu.r[a] + offset & MASK, cpu.r[b], size)
            return pc + 4

        return run

    return build


def compare(constant):
    def build(f):
        as_signed = f.d >= SIGNED_COMPARE
        action = COMPARE[f.d - SIGNED_COMPARE if as_signed else f.d]
        a, b, value = f.a, f.b, f.offset

        def run(cpu, pc):
            x, y = cpu.r[a], value if constant else cpu.r[b]
            cpu.flag = action(signed(x), signed(y)) if as_signed else action(x, y)
            return pc + 4

        return run

    return build


def read_special(f):
    def run(cpu, pc):
        cpu.r[f.d] = cpu.get_special(cpu.r[f.a] | f.low)
        return pc + 4

    return run


def write_special(f):
    def run(cpu, pc):
        cpu.set_special(cpu.r[f.a] | f.split, cpu.r[f.b])
        return pc + 4

    return run


INSTRUCTIONS = {
    0x00: jump,
    0x01: call,
    0x03: branch(False),
    0x04: branch(True),
    0x05: nothing,
    0x06: load_high,
    0x11: jump_register,
    0x12: call_register,
    0x21: load(WORD),
    0x23: load(BYTE),
    0x24: load(BYTE, extend=True),
    0x25: load(HALF),
    0x26: load(HALF, extend=True),
    0x27: with_constant(operator.add, 'offset'),
    0x29: with_constant(operator.and_, 'low'),
    0x2A: with_constant(operator.or_, 'low'),
    0x2B: with_constant(operator.xor, 'offset'),
    0x2D: read_special,
    0x2E: shift_constant,
    0x2F: compare(constant=True),
    0x30: write_special,
    0x35: store(WORD),
    0x36: store(BYTE),
    0x37: store(HALF),
    0x38: arithmetic,
    0x39: compare(constant=False),
}


@cache
def decode(word):
    build = INSTRUCTIONS.get(word >> 26)
    if build is None:
        raise Stuck(f'unknown instruction {word:08x}')
    return build(Fields(word))


STOP = 0xDEAD0000  # the return address that ends a run


class Steps(dict):
    """Instructions read so far, by address. Forget one when its memory changes."""

    def __init__(self, fetch):
        super().__init__()
        self.fetch = fetch

    def __missing__(self, pc):
        step = self[pc] = self.fetch(pc)
        return step


class Processor:
    """Runs a program until it returns. Subclasses supply the memory through load and store."""

    def __init__(self):
        self.r = [0] * 32
        self.flag = False
        self.special = {}
        self.steps = Steps(self.fetch)
        self.stubs = {}  # address: function(cpu, r) that stands in for a routine

    def fetch(self, pc):
        return decode(self.load(pc, WORD))

    def get_special(self, number):
        return self.special.get(number, 0)

    def set_special(self, number, value):
        self.special[number] = value

    def run_stub(self, stub):
        self.r[11] = (stub(self, self.r) or 0) & MASK

    def run(self, entry, limit):
        """Run from `entry` until the program returns; give the number of steps."""
        pc, steps, stubs, step = entry, 0, self.stubs, self.steps
        try:
            while pc != STOP:
                steps += 1
                if steps > limit:
                    raise Stuck('endless loop')
                if pc in stubs:
                    self.run_stub(stubs[pc])
                    pc = self.r[9]
                    continue
                pc = step[pc](self, pc)
                self.r[0] = 0
        except (Stuck, ZeroDivisionError, IndexError) as error:
            raise Stuck(f'{error} at {pc:x}, called from {self.r[9]:x}') from error
        return steps
