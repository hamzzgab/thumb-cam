"""The date setting and playback's delete menu in the new look, and longer button tables for held buttons.

As with the lists, the camera's own code keeps the chosen field, changes the values and saves them. Only the
drawing is ours.
"""

import struct

from assembler import call
from drawing import FILL
from firmware import BASE
from menu_lists import BLACK, CHANGED, CHOICES, CHOSEN, DRAW_YOURSELF, LIST_MESSAGES, MESSAGES, high, low
from messages import NO_BOX, WHOLE, WINDOW

LIST = 0x0201A5F8  # a layout row's kind
VALUES = (
    0x0208A2E8  # the six values being set, as text, 10 bytes each: year, month, day, hour, minute, second
)
FIELDS = ((25, 14, 42), (75, 14, 28), (111, 14, 28), (26, 40, 28), (66, 40, 28), (106, 40, 28))  # x, y, wide
COLONS = (59, 99)
DATE_AND_TIME = 0x81000049
ITEM, SET_ROWS, ROW_HEIGHT = 0x02019FE0, 0x0201AF9C, 0x0201A66C


def delete_rows(at):
    """In the form of a setting with three choices: setting, picture, words, number of choices, choices."""
    address = at.get('delete_menu', 0)
    rows = (0, 0x81000076, 0, 0x8100006F, 0, 0x81000017)  # this one, all, cancel
    return struct.pack('<5I6I', 0, 0, 0x81000060, 3, address + 20, *rows)


def tables(at):
    """Data the routines need: {name: bytes}."""
    fields = b''.join(bytes((*field, 0)) for field in FIELDS)
    return {'delete_menu': delete_rows(at), 'fields': fields}


def date_list(a):
    """date_list(list): six fields, one to a page, drawn by us."""
    a.begin(0, 2)
    a.move(2, 3)
    a.addi(4, 0, 240)
    a.jal(ROW_HEIGHT)
    a.move(3, 2)
    a.const(4, a.address('no_row'))
    a.const(5, a.address('moved'))
    a.addi(6, 0, len(FIELDS))
    a.jal(SET_ROWS)
    a.const(4, a.address('date_proc'))
    a.sw(2, MESSAGES, 4)
    a.end()


def date_proc(a):
    """Takes the list's messages. We only answer 'draw yourself'."""
    a.lwz(4, 3, 0)
    a.sfeqi(4, DRAW_YOURSELF)
    a.bf('draw')
    a.go(LIST_MESSAGES)
    a.label('draw')
    a.lwz(3, 3, 4)
    a.go_on_in('date_draw')


# ---- date_draw: r2 list, r14 what we know about the field, r18 its number, r20 ramp for its value,
# r22 its text


def date_draw(a):
    """date_draw(list): the whole date screen."""
    a.begin(48, 2, 14, 18, 20, 22)
    a.move(2, 3)
    a.addi(4, 0, BLACK)
    a.jal(FILL)
    a.const(14, a.address('fields'))
    a.addi(18, 0, 0)
    a.label('field')
    draw_box(a)
    pick_text(a)
    draw_value(a)
    a.addi(14, 14, 4)
    a.addi(18, 18, 1)
    a.sfeqi(18, len(FIELDS))
    a.bnf('field')
    draw_colons(a)
    draw_title(a)
    a.our('flush')
    a.end()


def draw_box(a):
    a.ramp(7, 'field')
    a.ramp(20, 'white')
    a.lwz(5, 2, CHOSEN)
    a.sfeq(5, 18)
    a.bnf('not chosen')
    a.ramp(7, 'yellow')
    a.ramp(20, 'dark')
    a.label('not chosen')
    a.lbz(3, 14, 0)
    a.lbz(4, 14, 1)
    a.lbz(5, 14, 2)
    a.addi(6, 0, 16)
    a.corners(8, 'row')
    a.our('pill')


def pick_text(a):
    """r22 = the value as text, with a zero in front of a single digit."""
    a.addi(5, 0, 10)
    a.mul(5, 5, 18)
    a.const(22, VALUES)
    a.add(22, 22, 5)
    a.lbz(5, 22, 1)
    a.sfeqi(5, 0)
    a.bnf('long enough')
    a.lbz(5, 22, 0)
    a.addi(6, 0, ord('0'))
    a.sb(1, 0, 6)
    a.sb(1, 1, 5)
    a.sb(1, 2, 0)
    a.move(22, 1)
    a.label('long enough')


def draw_value(a):
    """In the middle of its box."""
    a.move(5, 22)
    a.letters(6, 'big')
    a.addi(7, 0, 0)
    a.addi(8, 0, 0)
    a.our('text')
    a.lbz(3, 14, 0)
    a.lbz(5, 14, 2)
    a.sub(5, 5, 11)
    a.srli(5, 5, 1)
    a.add(3, 3, 5)
    a.lbz(4, 14, 1)
    a.move(5, 22)
    a.letters(6, 'big')
    a.move(7, 20)
    a.addi(8, 0, 0)
    a.our('text')


def draw_colons(a):
    a.addi(5, 0, ord(':'))
    a.sh(1, 0, 5)
    for x in COLONS:
        a.addi(3, 0, x)
        a.addi(4, 0, FIELDS[-1][1])
        a.move(5, 1)
        a.letters(6, 'big')
        a.ramp(7, 'white')
        a.addi(8, 0, 0)
        a.our('text')


def draw_title(a):
    a.const(3, DATE_AND_TIME)
    a.move(4, 1)
    a.our('fetch')
    a.sfeqi(11, 0)
    a.bf('no title')
    a.addi(3, 0, 8)
    a.move(5, 1)
    a.addi(8, 0, 0)
    a.our('foot')
    a.label('no title')


ROUTINES = (date_list, date_proc, date_draw)

# ---- Where the camera's own code and tables are changed

ROWS = {  # see messages.ROWS
    0x020834C4: (WINDOW, (20, 20, 280, 200), 242, WHOLE, BLACK, None),  # date setting
    0x020834F4: (LIST, (0, 0, 280, 200), 255, WHOLE, NO_BOX, None),
    0x02084200: (WINDOW, (30, 50, 260, 140), 250, WHOLE, BLACK, None),  # delete
    0x02084230: (LIST, (0, 5, 260, 130), 255, WHOLE, NO_BOX, None),
}
OLD_REFRESH = 0x0201B544
REFRESHES = (0x0200F134, 0x0200F348)  # after a field of the date was changed
DELETE_ROW_HEIGHT, DELETE_COLOURS = 0x0201587C, (0x020158BC, 0x02015900)
DELETE_OLD = (0x9CA00002, 0x9CC000FB, 0xA86B0000, 0xA88E0000, 0x04001834)
DELETE_OLD += (0xA8620000, 0x9C800001, 0x040011C2, 0x9C8000F5)
DATE_ROWS = 0x0200ED9C  # up to DATE_VALUES the opening routine only sets up rows and their colours
DATE_VALUES = 0x0200EE90
DATE_OLD = (0x9CA0002D, 0xA86B0000, 0x9C800002)


def hooks(at):
    """{address: (old instruction, new instruction)}"""
    out = {a: (call(a, OLD_REFRESH), call(a, CHANGED)) for a in REFRESHES}
    out[DELETE_ROW_HEIGHT] = 0x9C800024, 0x9C8000F0
    for (first, second, register), (old, new) in {
        (0x02015894, 0x020158A8, 4): (0x0201C9F8, 'no_row'),
        (0x02015898, 0x020158A0, 5): (0x02015934, 'moved'),
    }.items():
        out[first] = high(register, old), high(register, at[new])
        out[second] = low(register, old), low(register, at[new])
    return out | delete_drawing(at) | date_opening(at)


def delete_drawing(at):
    """In place of the row colours: hand the drawing of the list to our routine, and its three choices the way
    a setting's choices are handed over."""
    start, end = DELETE_COLOURS
    news = [high(7, at['proc']), low(7, at['proc']), 0xD4000000 | 11 << 16 | 7 << 11 | MESSAGES]
    news += [high(7, at['delete_menu']), low(7, at['delete_menu']), high(8, CHOICES), low(8, CHOICES)]
    news += [0xD4000000 | 8 << 16 | 7 << 11, end - start - 32 >> 2]
    olds = DELETE_OLD
    return {start + 4 * i: pair for i, pair in enumerate(zip(olds, news, strict=True))}


def date_opening(at):
    """In place of the rows and their colours: our routine, then on to reading the clock."""
    news = 0xA86B0000, call(DATE_ROWS + 4, at['date_list']), DATE_VALUES - DATE_ROWS - 8 >> 2
    return {DATE_ROWS + 4 * i: pair for i, pair in enumerate(zip(DATE_OLD, news, strict=True))}


# ---- Held buttons. The camera reports a button held for longer as another button: 0x1f for Previous
# and 0x21 for Next. The lists only know the first ones, so scrolling stopped after a row or two.

HELD_PREVIOUS, HELD_NEXT, PREVIOUS, NEXT, END = 0x1F, 0x21, 0x1E, 0x20, 0x2E
EVENTS = (0x02083554, 0x02083704)  # room for the longer tables, where tables of unused windows were
WINDOWS = {  # window: how many buttons and other events its table has
    0x02083994: 12,  # settings
    0x02083A9C: 10,  # a setting's choices
    0x02083474: 7,  # date setting
    0x02082F10: 14,  # playback
}
PLAYBACK = 0x02082F10
PLAYBACK_PREVIOUS_ONLY_PRESSED = 0x0200AB60  # 'only when pressed' becomes 'pressed or held'
ONLY_PRESSED, PRESSED_OR_HELD = 0xBC220000, 0xBC420001


def longer_table(d, window, count):
    """A window's button table with the held buttons doing what the short press does."""
    at = struct.unpack_from('<I', d, window - BASE)[0] - BASE
    pairs = [struct.unpack_from('<II', d, at + 8 * i) for i in range(count + 1)]
    assert pairs[-1][0] == END and END not in dict(pairs[:-1]), f'unexpected button table of {window:#x}'
    known = dict(pairs)
    assert HELD_PREVIOUS not in known
    pairs.insert(-1, (HELD_PREVIOUS, known[PREVIOUS]))
    if HELD_NEXT not in known:  # in playback it opens the delete menu
        pairs.insert(-1, (HELD_NEXT, known[NEXT]))
    return b''.join(struct.pack('<II', *pair) for pair in pairs)


def held_buttons(d, out):
    """Write the longer tables to `out`; `d` must already have every other change to the tables."""
    start, end = EVENTS
    for window, count in WINDOWS.items():
        data = longer_table(d, window, count)
        assert start + len(data) <= end, 'button tables do not fit'
        out[start - BASE : start - BASE + len(data)] = data
        struct.pack_into('<I', out, window - BASE, start)
        start += len(data)
    at = PLAYBACK_PREVIOUS_ONLY_PRESSED - BASE
    assert struct.unpack_from('<I', d, at)[0] == ONLY_PRESSED, 'unexpected instruction in playback'
    struct.pack_into('<I', out, at, PRESSED_OR_HELD)
