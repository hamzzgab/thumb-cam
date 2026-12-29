"""Photo screen: show free space ('58.0GB', or 'NO CARD') instead of a 7-digit 'photos left' number.

Only the number-to-text part of the routine at 0x02007fd8 is replaced. Its entry, its last nine
instructions (which put the text on screen), its stack use and its text buffer all stay the same.
"""

import hashlib

from assembler import Asm
from firmware import BASE

START, TAIL = 0x02007FD8, 0x020080F8  # replaced part; TAIL onwards is untouched
OLD_SHA = '498ff03de08bc3bf9c8290e084f9dff4edc16b51f3902a550976268a821bfbc8'
TEXT, FREE_KB = 0x0208A218, 0x0208D11C + 84  # text buffer (8 bytes); the camera's own live figure
CARD = 0x0208D11C + 5  # card state: 0 = no card, as the camera's own card icon uses it


class FreeSpaceText(Asm):
    """r2 = text buffer, r8 = next place in it, r7 = whole GB, r6 = tenths."""

    def put_character(self, character):
        self.addi(4, 0, ord(character))
        self.sb(8, 0, 4)

    def put_digit(self, register):
        self.addi(register, register, ord('0'))
        self.sb(8, 0, register)
        self.addi(8, 8, 1)

    def split(self, divisor):
        """r4 = r7 / divisor, r7 = the rest."""
        self.addi(5, 0, divisor)
        self.divu(4, 7, 5)
        self.mul(5, 4, 5)
        self.sub(7, 7, 5)

    def begin(self):
        """r3 holds the window and must reach the tail unchanged."""
        self.sw(1, -8, 2)
        self.sw(1, -4, 9)
        self.sw(1, -12, 1)
        self.addi(1, 1, -12)
        self.const(2, TEXT)
        self.ori(8, 2, 0)
        self.lbz(4, 2, CARD - TEXT)
        self.lwz(6, 2, FREE_KB - TEXT)
        self.sfeqi(4, 0)
        self.bnf('space')

    def no_card(self):
        for offset, letters in ((0, b'NO C'), (4, b'ARD\0')):
            self.const(4, int.from_bytes(letters, 'little'))
            self.sw(2, offset, 4)
        self.j('done')

    def measure(self):
        self.label('space')
        self.srli(7, 6, 20)
        self.slli(6, 6, 12)  # keep only the part below a whole GB
        self.srli(6, 6, 12)
        self.addi(5, 0, 10)
        self.mul(6, 6, 5)
        self.srli(6, 6, 20)
        self.sfgeui(7, 100)
        self.bf('big')

    def below_100(self):
        self.split(10)
        self.sfeqi(4, 0)
        self.bf('ones')
        self.put_digit(4)
        self.label('ones')
        self.put_digit(7)
        self.put_character('.')
        self.addi(8, 8, 1)
        self.put_digit(6)
        self.j('unit')

    def from_100(self):
        self.label('big')
        self.sfgeui(7, 1000)
        self.bnf('fits')
        self.addi(7, 0, 999)
        self.label('fits')
        self.split(100)
        self.put_digit(4)
        self.split(10)
        self.put_digit(4)
        self.put_digit(7)

    def finish_text(self):
        self.label('unit')
        self.put_character('G')
        self.addi(4, 0, ord('B'))
        self.sb(8, 1, 4)
        self.sb(8, 2, 0)
        self.label('done')

    def fill_up_to_tail(self):
        used = len(self.w) + 1
        assert self.base + 4 * used <= TAIL, f'{used} instructions do not fit'
        while self.base + 4 * len(self.w) < TAIL - 4:
            self.nop()
        self.addi(4, 0, 3)  # label number 3, as before


def code():
    a = FreeSpaceText(START)
    a.begin()
    a.no_card()
    a.measure()
    a.below_100()
    a.from_100()
    a.finish_text()
    a.fill_up_to_tail()
    return a.finish()


def patch(d):
    at, new = START - BASE, code()
    assert hashlib.sha256(d[at : at + len(new)]).hexdigest() == OLD_SHA, 'routine is not the expected one'
    return d[:at] + new + d[at + len(new) :]
