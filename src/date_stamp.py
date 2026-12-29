"""The date on saved photos: '29.12.26 18:30' bottom right, instead of '2026/12/29 18:30:52' bottom left.

The camera draws the date on a one-bit layer (800x64 dots, one colour) that its picture chip lays over a
photo while it is still 640 dots wide; the photo is enlarged afterwards. Three calls are redirected here. For
any width other than 640 (video, preview) they go on to the original routines, in the original white.

FONT holds only ten digits, '.', ' ' and ':' drawn from Liberation Sans Bold (see LICENSE-font).
"""

import struct

from assembler import Asm, call
from filters import TABLES, VIDEO
from firmware import BASE

START = TABLES[VIDEO][0] + BASE  # where the video screen's layout table was (see filters.py)
COLOUR = (255, 132, 24)  # red, green, blue. White: (255, 255, 255)
SWAP = False  # the order of the two colour numbers is a guess: if orange comes out blue, set True

PICK, DRAW = 0x02048EE4, 0x02048DB0  # original: choose letters for a picture width; write the text
CALLS = {  # call: (original target, new routine)
    0x02045EBC: (PICK, 'pick'),  # preview
    0x02045FA0: (PICK, 'pick'),  # photo and video
    0x02045BD0: (DRAW, 'draw'),
}
COLOURS = 0x0208B8BC  # three words: second colour number, first colour number, brightness
WHITE = (255, 128, 128)  # brightness, first and second colour number
PHOTO_WIDE = 640
OURS = 4  # the original letter sets are 0, 1 and 3
ROWS = 10
HEIGHT = 12  # of the original small letters, so the camera places the layer where it always did
FIRST_BYTE = 64  # layer starts at 16, so the text covers 528 to 623 of 640
SIGN, END = 0x80, 0xFF
# Where each character is in '2026/12/29 18:30:52'; from SIGN up: a sign (10 '.', 11 ' ', 12 ':').
ORDER = bytes((8, 9, 0x8A, 5, 6, 0x8A, 2, 3, 0x8B, 11, 12, 0x8C, 14, 15, END))
# Ten rows for each of 0-9 (8 dots wide), then '.', ' ' and ':' (4 dots wide).
FONT = bytes.fromhex(
    '187e6666666666667e3c'  # 0
    '18387818181818181c7f'  # 1
    '1c7e66060e1c38707e7e'  # 2
    '387e66061c1c06467e3c'  # 3
    '0c0e1e362666ceff0606'  # 4
    '7e7e60607e6607466e3c'  # 5
    '1c3e66607e666666763c'  # 6
    '7e7e060c0c1818103030'  # 7
    '3c7e66663c7e6666663c'  # 8
    '387e6666667e16066e3c'  # 9
    '00000000000000000606'  # full stop
    '00000000000000000000'  # space
    '00000006060000000606'  # colon
)


def yuv(colour):
    r, g, b = colour
    y = 0.299 * r + 0.587 * g + 0.114 * b
    u, v = round(128 + 0.564 * (b - y)), round(128 + 0.713 * (r - y))
    return round(y), *((v, u) if SWAP else (u, v))


class StampCode(Asm):
    """r3 text, r4 place in the layer, r5 bytes from one row to the next, r7 row of the font."""

    def __init__(self, start, font):
        super().__init__(start)
        self.font, self.order = font, font + len(FONT)

    def set_colour(self, numbers):
        for offset, value in zip((8, 4, 0), numbers, strict=True):
            self.addi(5, 0, value)
            self.sw(4, offset, 5)

    def pick(self):
        """pick(width): letter set in the low byte, its height above. Also sets the colour."""
        self.label('pick')
        self.andi(3, 3, 0xFFFF)
        self.const(4, COLOURS)
        self.sfeqi(3, PHOTO_WIDE)
        self.bf('photo')
        self.set_white()
        self.go(PICK)
        self.label('photo')
        self.set_colour(yuv(COLOUR))
        self.addi(11, 0, HEIGHT << 8 | OURS)
        self.jr(9)

    def set_white(self):
        brightness, middle, _ = WHITE
        self.addi(5, 0, brightness)
        self.sw(4, 8, 5)
        self.addi(5, 0, middle)
        self.sw(4, 4, 5)
        self.sw(4, 0, 5)

    def draw(self):
        """draw(text, layer, layer width, letter set). Writes whole bytes: nothing old can stay behind."""
        self.label('draw')
        self.andi(6, 6, 255)
        self.sfeqi(6, OURS)
        self.bf('ours')
        self.go(DRAW)
        self.label('ours')
        self.andi(5, 5, 0xFFFF)
        self.srli(5, 5, 3)
        self.ori(11, 4, 0)
        self.addi(4, 4, FIRST_BYTE)
        self.const(7, self.font)
        self.addi(12, 7, ROWS)
        self.label('row')
        self.const(6, self.order)
        self.ori(8, 4, 0)
        self.addi(13, 0, 0)  # dots waiting to be written
        self.addi(15, 0, 0)  # how many: 0 or 4
        self.one_row()
        self.add(4, 4, 5)
        self.addi(7, 7, 1)
        self.sfne(7, 12)
        self.bf('row')
        self.jr(9)

    def one_row(self):
        self.label('next')
        self.next_character()
        self.add_dots()
        self.sfgeui(15, 8)
        self.bnf('next')
        self.addi(15, 15, -8)
        self.sfeqi(15, 0)
        self.ori(17, 13, 0)
        self.bf('even')
        self.srli(17, 13, 4)
        self.label('even')
        self.sb(8, 0, 17)
        self.addi(8, 8, 1)
        self.j('next')
        self.label('row done')

    def next_character(self):
        """r17 = its number in the font; makes space for its dots in r13."""
        self.lbz(17, 6, 0)
        self.addi(6, 6, 1)
        self.sfeqi(17, END)
        self.bf('row done')
        self.sfgeui(17, SIGN)
        self.bf('sign')
        self.add(17, 17, 3)
        self.lbz(17, 17, 0)
        self.addi(17, 17, -ord('0'))
        self.slli(13, 13, 8)
        self.addi(15, 15, 8)
        self.j('dots')
        self.label('sign')
        self.andi(17, 17, 15)
        self.slli(13, 13, 4)
        self.addi(15, 15, 4)
        self.label('dots')

    def add_dots(self):
        self.slli(19, 17, 3)
        self.add(17, 17, 17)
        self.add(17, 17, 19)  # times ten: the rows of one character
        self.add(17, 17, 7)
        self.lbz(17, 17, 0)
        self.or_(13, 13, 17)


def assemble(start, font):
    a = StampCode(start, font)
    a.pick()
    a.draw()
    return a


def code(start):
    """The two routines and where each starts. The font and the order table follow the instructions."""
    size = 4 * len(assemble(start, start).w)
    a = assemble(start, start + size)
    assert 4 * len(a.w) == size, 'the font moved while its address was being filled in'
    return a.finish(), a.labels


def patch(d, start=START):
    """Put the new routines at memory address `start`, a multiple of 4, in room that must be empty."""
    body, labels = code(start)
    body += FONT + ORDER
    body += bytes(-len(body) % 4)
    at = start - BASE
    assert start % 4 == 0 and not any(d[at : at + len(body)]), 'the place for the new date is in use'
    out = bytearray(d)
    out[at : at + len(body)] = body
    for place, (old, new) in CALLS.items():
        found = struct.unpack_from('<I', d, place - BASE)[0]
        assert found == call(place, old), f'unexpected call at {place:#x}'
        struct.pack_into('<I', out, place - BASE, call(place, labels[new]))
    return bytes(out)
