"""Every word outside the lists and labels, in smooth letters: messages, the version, the self-timer's digits,
and the time while a video records.

The camera draws them all through one call, which labels.py already catches. What is not a label comes here.
A message is dark on a yellow box in the middle. The layout tables say which texts are messages: see DARK.
"""

import struct

from assembler import call
from drawing import AT_LEFT, AT_RIGHT, CENTRE, FILL
from firmware import BASE
from menu_lists import BLACK, OLD_TEXT
from menu_texts import LONGEST

TIMER_LETTERS = 3  # the camera's own big digits
DARK, WHITE = 1, 251  # colours of a text; dark means: a message, on a yellow box
RED = 254
NO_BOX = 255
EDGE = 7  # yellow on each side of a message
ON_BLACK = range(0x8100005B, 0x81000060)  # no files, no power, and the three about formatting
FOREIGN_WIDE = 150  # for words in the camera's own letters, whose width we don't know


def find(a):
    """find(words, room): the text to draw in our letters, or 0. `words` is a text in memory or the
    number of one of the camera's words."""
    a.begin(0, 2)
    a.move(2, 4)
    a.move(11, 3)
    a.srli(5, 3, 24)
    a.sfeqi(5, 2)
    a.bf('done')
    a.sfeqi(5, 0x81)
    a.bnf('none')
    a.our('fetch')
    a.sfeqi(11, 0)
    a.bf('done')
    a.move(11, 2)
    a.j('done')
    a.label('none')
    a.addi(11, 0, 0)
    a.label('done')
    a.end()


# ---- other: r2 item, r14 clip, r18 words, then ramp for the box, r20 our text, r22 side, then x,
# r24 colour, r26 y, r28 letters, then width, r30 ramp


def other(a):
    """other(item, clip, words, letters, side, colour, box, -): any text that is not a label."""
    a.sfeqi(6, TIMER_LETTERS)
    a.bnf('small')
    a.go_on_in('timer')
    a.label('small')
    a.begin(8 + LONGEST + 3 + 4, 2, 14, 18, 20, 22, 24, 26, 28, 30)
    a.take(2, 14, 18, 28, 22, 24)
    a.move(3, 18)
    a.addi(4, 1, 8)
    a.our('find')
    a.move(20, 11)
    find_middle(a)
    a.move(6, 18)
    a.sfeqi(24, DARK)
    a.bnf('no message')
    clear_screen(a)
    a.label('no message')
    a.sfeqi(20, 0)
    a.bnf('ours')
    a.sfeqi(24, DARK)
    a.bf('foreign message')
    as_before(a)
    a.label('ours')
    measure(a)
    find_x(a)
    pick_ramp(a)
    a.move(3, 22)
    a.move(4, 26)
    a.move(5, 20)
    a.letters(6, 'big')
    a.move(7, 30)
    a.addi(8, 0, 0)
    a.our('text')
    a.j('drawn')
    a.label('foreign message')
    foreign_message(a)
    a.label('drawn')
    a.our('flush')
    a.end()


def clear_screen(a):
    """The words of a finished message move to r6, and r18 becomes the ramp for its box. Messages that come up
    over a list, or without a picture, get a black screen; the others leave the picture visible."""
    a.ramp(18, 'gold')
    a.const(5, ON_BLACK[0])
    a.sub(5, 6, 5)
    a.sfgeui(5, len(ON_BLACK))
    a.bf('no message')
    a.ramp(18, 'yellow')
    a.sw(1, 8 + LONGEST + 3, 6)
    a.addi(5, 0, 159)
    a.sh(1, 0, 0)
    a.sh(1, 2, 5)
    a.addi(5, 0, 79)
    a.sh(1, 4, 0)
    a.sh(1, 6, 5)
    a.move(3, 1)
    a.addi(4, 0, BLACK)
    a.jal(FILL)
    a.lwz(6, 1, 8 + LONGEST + 3)


def find_middle(a):
    """r26 = top of a row of 16 dots in the middle of the item."""
    a.lhs(26, 2, 4)
    a.lhs(5, 2, 6)
    a.add(26, 26, 5)
    a.addi(26, 26, 1)
    a.srli(26, 26, 1)
    a.addi(26, 26, -8)


def as_before(a):
    """The camera's own letters, exactly as it asked for them. Its last two arguments are on its stack."""
    for argument, register in zip(range(3, 9), (2, 14, 18, 28, 22, 24), strict=True):
        a.move(argument, register)
    a.leave_to(OLD_TEXT)


def measure(a):
    a.move(5, 20)
    a.letters(6, 'big')
    a.addi(7, 0, 0)
    a.addi(8, 0, 0)
    a.our('text')
    a.move(28, 11)


def find_x(a):
    """r22 = left edge of the words, for the side they belong to."""
    a.sfeqi(22, AT_LEFT)
    a.lhs(4, 2, 0)
    a.lhs(5, 2, 2)
    a.move(22, 4)
    a.bf('placed')
    a.add(5, 5, 4)
    a.addi(5, 5, 1)
    a.sub(5, 5, 28)
    a.srli(22, 5, 1)
    a.label('placed')


def pick_ramp(a):
    """White, or dark with a yellow box behind it."""
    a.ramp(30, 'white')
    a.sfeqi(24, RED)
    a.bnf('not red')
    a.ramp(30, 'red')
    a.label('not red')
    a.sfeqi(24, DARK)
    a.bnf('no box')
    a.ramp(30, 'dark')
    a.addi(3, 22, -EDGE)
    a.addi(5, 28, 2 * EDGE)
    yellow_box(a)
    a.label('no box')


def yellow_box(a):
    a.move(4, 26)
    a.addi(6, 0, 16)
    a.move(7, 18)
    a.corners(8, 'row')
    a.our('pill')


def foreign_message(a):
    a.move(20, 6)
    a.addi(3, 0, (160 - FOREIGN_WIDE) // 2)
    a.addi(5, 0, FOREIGN_WIDE)
    yellow_box(a)
    a.addi(3, 0, NO_BOX)
    a.sw(1, 0, 3)
    a.sw(1, 4, 3)
    a.move(3, 2)
    a.move(4, 14)
    a.move(5, 20)
    a.addi(6, 0, 0)
    a.addi(7, 0, CENTRE)
    a.addi(8, 0, DARK)
    a.jal(OLD_TEXT)


# ---- timer: r2 item, r14 words, r18 x, r20 y, r22 the two parts being drawn: 0 top, 2 below


def timer(a):
    """timer(item, clip, words): the big digits of the self-timer. Each is stored as four tiles."""
    a.begin(16, 2, 14, 18, 20, 22)
    a.move(2, 3)
    a.move(14, 5)
    a.addi(22, 0, 0)
    tile_names(a)
    a.move(5, 1)
    a.letters(6, 'timer')
    a.addi(7, 0, 0)
    a.addi(8, 0, 0)
    a.our('text')
    a.lhs(3, 2, 0)
    a.lhs(18, 2, 2)
    a.add(18, 18, 3)
    a.addi(18, 18, 1)
    a.sub(18, 18, 11)
    a.srli(18, 18, 1)
    a.lhs(20, 2, 4)
    a.addi(20, 20, 6)
    a.label('half')
    a.move(3, 18)
    a.move(4, 20)
    a.move(5, 1)
    a.letters(6, 'timer')
    a.ramp(7, 'glass')
    a.addi(8, 0, 0)
    a.our('text')
    a.sfeqi(22, 0)
    a.bnf('done')
    a.addi(22, 0, 2)
    a.addi(20, 20, 14)
    a.j('names')
    a.label('done')
    a.our('flush')
    a.end()


def tile_names(a):
    """Write the characters of this half's tiles to the stack: two for each digit, at most three digits."""
    a.label('names')
    a.move(4, 14)
    a.move(5, 1)
    a.addi(7, 1, 6)
    a.label('digit')
    a.lbz(3, 4, 0)
    a.addi(4, 4, 1)
    a.sfeqi(3, 0)
    a.bf('named')
    a.addi(3, 3, -ord('0'))
    a.sfgeui(3, 10)
    a.bf('digit')
    a.slli(3, 3, 2)
    a.addi(3, 3, ord(' '))
    a.add(3, 3, 22)
    a.sb(5, 0, 3)
    a.addi(3, 3, 1)
    a.sb(5, 1, 3)
    a.addi(5, 5, 2)
    a.sfeq(5, 7)
    a.bnf('digit')
    a.label('named')
    a.sb(5, 0, 0)
    a.sfeqi(22, 0)
    a.bnf('half')


ROUTINES = (find, other, timer)

# ---- Where the camera's own code and tables are changed

LIVE_TIME = 0x0200E8F0  # while recording, the camera draws the time without its window system
WORDS, WINDOW = 0x0201D334, 0x0201A254
WHOLE, MIDDLE = (0, 0, 320, 240), (0, 60, 320, 120)
AWAY = (152, 192, 4, 3)
EMPTY = 0x7FFFFFFF
CLEAR = 249
# Layout rows, on the 320x240 grid: address: (kind, old box, old fill, new box, new fill, colour of its text)
ROWS = {
    0x02083EF4: (WINDOW, (30, 50, 260, 140), 250, MIDDLE, NO_BOX, None),  # message
    0x02083F24: (WORDS, (0, 0, 260, 140), 255, (0, 0, 320, 120), NO_BOX, DARK),
    0x02083DC8: (WINDOW, (70, 50, 180, 140), 250, MIDDLE, NO_BOX, None),  # 'Prompt' and a message
    0x02083DF8: (WORDS, (0, 0, 180, 45), 255, AWAY, NO_BOX, DARK),
    0x02083E28: (WORDS, (0, 45, 180, 95), 255, (0, 0, 320, 120), NO_BOX, DARK),
    0x02083CCC: (WINDOW, WHOLE, 241, WHOLE, BLACK, None),  # playback without files
    0x02083CFC: (WORDS, WHOLE, 255, WHOLE, NO_BOX, DARK),
    0x02083FD4: (WINDOW, (40, 30, 240, 180), 250, WHOLE, BLACK, None),  # version
    0x02084004: (WORDS, (0, 40, 240, 40), 255, (0, 60, 320, 60), NO_BOX, WHITE),
    0x02084034: (WORDS, (0, 90, 240, 40), 255, (0, 120, 320, 60), NO_BOX, WHITE),
}
NO_TITLE = 0x02083DF8  # the word 'Prompt' says nothing


def hooks(at):
    """{address: (old instruction, new instruction)}"""
    return {
        LIVE_TIME: (call(LIVE_TIME, OLD_TEXT), call(LIVE_TIME, at['label'])),
        0x0200E8C4: (0x9C400000 | CLEAR, 0x9C400000 | BLACK),
        0x0200E8A4: (0x9CE00000 | AT_LEFT, 0x9CE00000 | AT_RIGHT),
    }


def set_layout(d, rows=None):
    """Move and colour the windows and texts. Checks the old ones first."""
    out = bytearray(d)
    for address, (kind, old, fill, new, new_fill, colour) in (rows or ROWS).items():
        at = address - BASE
        found = struct.unpack_from('<I', d, at)[0], struct.unpack_from('<4h', d, at + 6), d[at + 16]
        assert found == (kind, old, fill), f'unexpected layout at {address:#x}: {found}'
        struct.pack_into('<4h', out, at + 6, *new)
        out[at + 16] = new_fill
        if colour is not None:
            out[at + 33] = colour
    if rows is None:
        struct.pack_into('<I', out, NO_TITLE - BASE + 28, EMPTY)
    return bytes(out)
