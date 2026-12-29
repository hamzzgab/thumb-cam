"""A small assembler for the camera's processor (little-endian OpenRISC, no delay slot).

Used for the helpers that run in the camera's memory and for the routines added to its firmware.
Derived from tbelbek/luxorparts-kdc030d-re (MIT, see LICENSE-usb).
"""

import struct


def call(at, to):
    """The instruction at address `at` that calls the routine at `to`."""
    return 1 << 26 | (to - at >> 2) & 0x3FFFFFF


class Asm:
    def __init__(self, base):
        self.base = base
        self.w = []
        self.labels = {}
        self.fix = []

    def emit(self, word):
        self.w.append(word & 0xFFFFFFFF)

    def label(self, n):
        self.labels[n] = self.base + 4 * len(self.w)

    # -- ALU / immediate --
    def movhi(self, d, imm):
        self.emit(0x6 << 26 | d << 21 | (imm & 0xFFFF))

    def ori(self, d, a, imm):
        self.emit(0x2A << 26 | d << 21 | a << 16 | (imm & 0xFFFF))

    def andi(self, d, a, imm):
        self.emit(0x29 << 26 | d << 21 | a << 16 | (imm & 0xFFFF))

    def addi(self, d, a, imm):
        self.emit(0x27 << 26 | d << 21 | a << 16 | (imm & 0xFFFF))

    def add(self, d, a, b):
        self.emit(0x38 << 26 | d << 21 | a << 16 | b << 11)

    def sub(self, d, a, b):
        self.emit(0x38 << 26 | d << 21 | a << 16 | b << 11 | 2)

    def mul(self, d, a, b):
        self.emit(0x38 << 26 | d << 21 | a << 16 | b << 11 | 0x306)

    def divu(self, d, a, b):
        self.emit(0x38 << 26 | d << 21 | a << 16 | b << 11 | 0x30A)

    def slli(self, d, a, n):
        self.emit(0x2E << 26 | d << 21 | a << 16 | n)

    def const(self, d, v):  # load 32-bit constant
        self.movhi(d, (v >> 16) & 0xFFFF)
        if v & 0xFFFF:
            self.ori(d, d, v & 0xFFFF)

    def lwz(self, d, a, off):
        self.emit(0x21 << 26 | d << 21 | a << 16 | (off & 0xFFFF))

    def lbz(self, d, a, off):
        self.emit(0x23 << 26 | d << 21 | a << 16 | (off & 0xFFFF))

    def lhz(self, d, a, off):
        self.emit(0x25 << 26 | d << 21 | a << 16 | (off & 0xFFFF))

    def lhs(self, d, a, off):
        self.emit(0x26 << 26 | d << 21 | a << 16 | (off & 0xFFFF))

    def sh(self, a, off, b):
        self.emit(0x37 << 26 | ((off >> 11) & 31) << 21 | a << 16 | b << 11 | (off & 0x7FF))

    def sw(self, a, off, b):
        self.emit(0x35 << 26 | ((off >> 11) & 31) << 21 | a << 16 | b << 11 | (off & 0x7FF))

    def sb(self, a, off, b):
        self.emit(0x36 << 26 | ((off >> 11) & 31) << 21 | a << 16 | b << 11 | (off & 0x7FF))

    def mfspr(self, d, a, k):
        self.emit(0x2D << 26 | d << 21 | a << 16 | (k & 0xFFFF))

    def mtspr(self, a, b, k):
        self.emit(0x30 << 26 | ((k >> 11) & 31) << 21 | a << 16 | b << 11 | (k & 0x7FF))

    def and_(self, d, a, b):
        self.emit(0x38 << 26 | d << 21 | a << 16 | b << 11 | 3)

    def or_(self, d, a, b):
        self.emit(0x38 << 26 | d << 21 | a << 16 | b << 11 | 4)

    def srli(self, d, a, sh):
        self.emit(0x2E << 26 | d << 21 | a << 16 | (sh & 31) | (1 << 6))

    def jal(self, target):
        self.emit(1 << 26 | (((target - (self.base + 4 * len(self.w))) >> 2) & 0x3FFFFFF))

    def go(self, target):  # jump out of the routine; r9 still says where to return to
        self.emit((target - (self.base + 4 * len(self.w)) >> 2) & 0x3FFFFFF)

    def jall(self, n):
        self._mark(n, 1)  # l.jal to a (possibly forward) label

    def jr(self, b):
        self.emit(0x11 << 26 | b << 11)

    def sfeq(self, a, b):
        self.emit(0x39 << 26 | a << 16 | b << 11)

    def sfgesi(self, a, imm):  # as a signed number
        self.emit(0x2F << 26 | 11 << 21 | a << 16 | (imm & 0xFFFF))

    def sfne(self, a, b):
        self.emit(0x39 << 26 | 1 << 21 | a << 16 | b << 11)

    def sfgeui(self, a, imm):
        self.emit(0x2F << 26 | 3 << 21 | a << 16 | (imm & 0xFFFF))

    def sfgeu(self, a, b):
        self.emit(0x39 << 26 | 3 << 21 | a << 16 | b << 11)

    def sfeqi(self, a, imm):
        self.emit(0x2F << 26 | 0 << 21 | a << 16 | (imm & 0xFFFF))

    def sfnei(self, a, imm):
        self.emit(0x2F << 26 | 1 << 21 | a << 16 | (imm & 0xFFFF))

    def bf(self, n):
        self._mark(n, 4)

    def bnf(self, n):
        self._mark(n, 3)

    def j(self, n):
        self._mark(n, 0)

    def _mark(self, name, op):
        self.fix.append((len(self.w), op, name))
        self.emit(0)

    def nop(self):
        self.emit(0x15000000)  # l.nop (op 0x05), not 0x15<<26

    # SPR constant-address helpers (scratch: r2,r3)
    def wrspr(self, spr, val):
        self.const(2, val)
        self.mtspr(0, 2, spr)

    def updspr(self, spr, mask, val):  # SPR = (SPR & ~mask) | (val & mask)
        self.mfspr(2, 0, spr)
        self.const(3, (~mask) & 0xFFFFFFFF)
        self.and_(2, 2, 3)
        self.const(3, val & mask)
        self.or_(2, 2, 3)
        self.mtspr(0, 2, spr)

    def finish(self):
        for idx, op, name in self.fix:
            disp = (self.labels[name] - (self.base + 4 * idx)) >> 2
            self.w[idx] = (op << 26 | (disp & 0x3FFFFFF)) & 0xFFFFFFFF
        return b''.join(struct.pack('<I', x) for x in self.w)
