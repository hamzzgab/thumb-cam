"""The photo, video and playback labels: a rounded box around their text instead of a black bar."""

import struct

from assembler import call
from drawing import AT_LEFT, AT_RIGHT, CENTRE, FILL
from filters import LABEL as FILTER_NAME
from filters import PHOTO, VIDEO, WORDS
from filters import ROW as LAYOUT_ROW
from firmware import BASE

OLD_TEXT = 0x0204D32C  # the camera's own routine
PLAYBACK = 0x85310  # like PHOTO and VIDEO: the place of its layout table is at +4
HIDDEN, BLACK, CLEAR, YELLOW, RED, GREY = (
    0,
    1,
    249,
    30,
    254,
    33,
)  # CLEAR is what the photo screen is filled with
AWAY = (152, 192, 4, 3)
# Boxes are x, y, wide, high on the 320x240 grid
LABELS = {  # screen: {item: (box, side, colour)}
    PHOTO: {
        12: (AWAY, 1, HIDDEN),
        3: ((216, 195, 100, 39), AT_RIGHT, GREY),
        FILTER_NAME: ((4, 195, 160, 39), AT_LEFT, YELLOW),
    },
    VIDEO: {
        13: (AWAY, 1, HIDDEN),
        2: ((216, 195, 100, 39), AT_RIGHT, YELLOW),
        FILTER_NAME: ((4, 195, 160, 39), AT_LEFT, YELLOW),
    },
    PLAYBACK: {
        11: ((4, 195, 170, 39), AT_LEFT, GREY),
        12: ((190, 195, 126, 39), AT_RIGHT, YELLOW),
        2: (AWAY, 1, HIDDEN),
        14: ((104, 9, 112, 39), CENTRE, YELLOW),
    },
}
LONGEST = 20  # characters


# ---- label: r2 item, r14 words, then x, r18 side, r20 colour, r22 wide; the shortened words are on the stack


def label(a):
    """label(item, clip, words, letters, side, colour, box, -): a photo, video or playback label."""
    leave_others_alone(a)
    a.begin(24, 2, 14, 18, 20, 22)
    a.move(2, 3)
    a.move(14, 5)
    a.move(18, 7)
    a.move(20, 8)
    a.addi(4, 0, CLEAR)
    a.jal(FILL)
    a.sfeqi(20, HIDDEN)
    a.bf('done')
    shorten(a)
    measure(a)
    find_left(a)
    draw_box(a)
    pick_ramp(a)
    a.addi(3, 14, 4)
    a.lhs(4, 2, 4)
    a.move(5, 1)
    a.letters(6, 'small')
    a.addi(8, 0, 0)
    a.our('text')
    a.our('flush')
    a.label('done')
    a.end()


def leave_others_alone(a):
    """Only text in memory, in the small letters on black, is a label. messages.py draws the rest."""
    a.lwz(12, 1, 0)
    a.sfeqi(12, BLACK)
    a.bnf('old')
    a.sfeqi(6, 0)
    a.bnf('old')
    a.srli(12, 5, 24)
    a.sfeqi(12, 2)
    a.bf('ours')
    a.label('old')
    a.go_on_in('other')
    a.label('ours')


def shorten(a):
    """Copy the words, without zeros in front of a number and without the end of a file name."""
    a.addi(5, 1, 0)
    a.addi(6, 1, LONGEST)
    a.addi(4, 0, 1)  # 1 at the start of a number
    a.label('letter')
    a.lbz(3, 14, 0)
    a.sfeqi(3, 0)
    a.bf('copied')
    a.lbz(7, 14, 1)
    a.addi(14, 14, 1)
    a.sfeqi(3, ord('.'))
    a.bnf('not a dot')
    a.sfgeui(7, ord('A'))
    a.bf('copied')
    a.label('not a dot')
    a.sfeqi(4, 0)
    a.bf('keep')
    a.sfeqi(3, ord('0'))
    a.bnf('keep')
    a.addi(7, 7, -ord('0'))
    a.sfgeui(7, 10)
    a.bnf('letter')
    a.label('keep')
    copy_letter(a)
    a.label('copied')
    a.sb(5, 0, 0)


def copy_letter(a):
    a.addi(4, 0, 0)
    a.sfeqi(3, ord('/'))
    a.bnf('same number')
    a.addi(4, 0, 1)
    a.label('same number')
    a.sb(5, 0, 3)
    a.addi(5, 5, 1)
    a.sfeq(5, 6)
    a.bnf('letter')


def measure(a):
    """r22 = width of the box: the words and 4 dots on each side. Nothing is drawn without words."""
    a.sfeq(5, 1)
    a.bf('done')
    a.move(5, 1)
    a.addi(7, 0, 0)
    a.addi(8, 0, 0)
    a.letters(6, 'small')
    a.our('text')
    a.addi(22, 11, 8)


def find_left(a):
    """r14 = left edge of the box, for the side it belongs to."""
    a.lhs(14, 2, 0)
    a.sfeqi(18, AT_LEFT)
    a.bf('placed')
    a.lhs(5, 2, 2)
    a.addi(5, 5, 1)
    a.sub(5, 5, 22)
    a.sfeqi(18, AT_RIGHT)
    a.bf('right')
    a.add(5, 5, 14)
    a.srli(5, 5, 1)
    a.label('right')
    a.move(14, 5)
    a.label('placed')


def draw_box(a):
    a.move(3, 14)
    a.lhs(4, 2, 4)
    a.move(5, 22)
    a.addi(6, 0, 13)
    a.ramp(7, 'ink')
    a.corners(8, 'label')
    a.our('pill')


def pick_ramp(a):
    a.ramp(7, 'white')
    a.sfeqi(20, YELLOW)
    a.bnf('not yellow')
    a.ramp(7, 'yellow')
    a.label('not yellow')
    a.sfeqi(20, RED)
    a.bnf('not red')
    a.ramp(7, 'red')
    a.label('not red')


ROUTINES = (label,)

# ---- Where the camera's own code and tables are changed

DRAWS_LABELS = 0x0201D114  # the call that draws a label's text
SIDE = 0x9CA00000 | AT_RIGHT  # recording time: the box ends at the right edge
OLD_SIDE = 0xA8A40000


def hooks(at):
    """{address: (old instruction, new instruction)}"""
    return {
        DRAWS_LABELS: (call(DRAWS_LABELS, OLD_TEXT), call(DRAWS_LABELS, at['label'])),
        0x0200D60C: (OLD_SIDE, SIDE),
        0x0200E550: (OLD_SIDE, SIDE),
    }


def layout_rows(d, screen):
    """{item number: place of its row in the screen's layout table}"""
    at, out = struct.unpack_from('<I', d, screen + 4)[0] - BASE, {}
    while struct.unpack_from('<I', d, at)[0]:
        out[struct.unpack_from('<h', d, at + 4)[0]] = at
        at += LAYOUT_ROW
    return out


def set_labels(d):
    out = bytearray(d)
    for screen, items in LABELS.items():
        rows = layout_rows(d, screen)
        for number, (box, side, colour) in items.items():
            assert number in rows, f'label {number} is missing on screen {screen:#x}'
            at = rows[number]
            is_text = struct.unpack_from('<I', d, at)[0] == WORDS
            assert is_text and d[at + 16] == BLACK and d[at + 34] == 0, f'label {number} is not as expected'
            struct.pack_into('<4h', out, at + 6, *box)
            out[at + 32 : at + 34] = bytes((side, colour))
    return bytes(out)
