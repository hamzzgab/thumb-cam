"""The new look of the settings list and the choice lists.

The camera's own list code still keeps the chosen row, reacts to the buttons and saves choices. Only the
drawing is replaced: lists get one row per page and no row items, so only our routine draws: three rows.
"""

from drawing import AT_LEFT, AT_RIGHT, FILL
from menu_texts import DATE_ON_PHOTOS, LONGEST, WORDS
from smooth_letters import DOT, FIRST, LOW, STAMP_ICON, layout

# The camera's own routines
OLD_TEXT, SETTING_WORD, LIST_MESSAGES, CHANGED = 0x0204D32C, 0x02002CF4, 0x0201BD88, 0x0201F078
MENU, CHOICES = 0x0208A330, 0x0208A338  # what the settings list and the choice list are showing
ENGLISH, LANGUAGE = 0x81000000, 7  # its first word; the setting that says which language is on
MESSAGES, NUMBER, COUNT, CHOSEN = 32, 48, 352, 356  # places inside a list
DRAW_YOURSELF = 6
FORMAT = 33  # this setting and the next, Reset, have no value to show
ROW = 20  # bytes of a settings row: setting, picture, words, number of choices, choices
BLACK = 1
FOOT, TOP, PITCH, ICON_X, DOT_X, NAME_X, VALUE_X, END_X = (
    69,
    3,
    22,
    8,
    13,
    27,
    90,
    151,
)  # places on the screen


# ---- Words


def fetch(a):
    """fetch(word, to): get our text for one of the camera's words. Returns 0 if there is none or
    the menus are not in English; the camera's own word is drawn then."""
    a.begin(4, 2, 14)
    a.take(2, 14)
    a.addi(3, 0, LANGUAGE)
    a.jal(SETTING_WORD)
    a.const(4, ENGLISH)
    a.sfeq(11, 4)
    a.bnf('none')
    a.sub(2, 2, 4)
    a.sfgeui(2, WORDS)
    a.bf('none')
    a.const(3, LOW + layout().words)
    a.add(3, 3, 2)
    a.add(3, 3, 2)
    a.addi(4, 1, 0)
    a.addi(5, 0, 2)
    a.our('read')
    a.lhz(11, 1, 0)
    a.sfeqi(11, 0)
    a.bf('done')
    a.const(3, LOW)
    a.add(3, 3, 11)
    a.move(4, 14)
    a.addi(5, 0, LONGEST)
    a.our('read')
    a.addi(11, 0, 1)
    a.j('done')
    a.label('none')
    a.addi(11, 0, 0)
    a.label('done')
    a.end()


def word(a):
    """word(x, y, word, letters, ramp, side)"""
    a.begin(56, 2, 14, 18, 20, 22, 24)
    a.take(2, 14, 18, 20, 22, 24)
    a.srli(4, 18, 24)
    a.sfeqi(4, ENGLISH >> 24)
    a.bnf('done')
    a.move(3, 18)
    a.addi(4, 1, 8)
    a.our('fetch')
    a.sfeqi(11, 0)
    a.bf('camera')
    a.move(3, 2)
    a.move(4, 14)
    a.addi(5, 1, 8)
    a.move(6, 20)
    a.move(7, 22)
    a.move(8, 24)
    a.our('text')
    a.j('done')
    a.label('camera')
    camera_word(a)
    a.label('done')
    a.end()


def camera_word(a):
    """The camera's own letters, 16 dots tall."""
    a.addi(3, 0, VALUE_X)
    a.sfeqi(24, AT_RIGHT)
    a.bf('value')
    a.move(3, 2)
    a.addi(24, 0, AT_LEFT)
    a.label('value')
    a.sh(1, 8, 3)
    a.addi(3, 0, END_X)
    a.sh(1, 10, 3)
    a.sh(1, 12, 14)
    a.addi(3, 14, 15)
    a.sh(1, 14, 3)
    a.addi(3, 0, 255)  # no box
    a.sw(1, 0, 3)
    a.sw(1, 4, 3)
    a.addi(3, 1, 8)
    a.move(4, 3)
    a.move(5, 18)
    a.addi(6, 0, 0)
    a.move(7, 24)
    a.lbz(8, 22, 2)
    a.jal(OLD_TEXT)


def number(a):
    """number(to, value): write 1..99 as text; returns the place after it."""
    a.move(11, 3)
    a.sfgeui(4, 10)
    a.bnf('ones')
    a.addi(5, 0, 10)
    a.divu(6, 4, 5)
    a.mul(5, 6, 5)
    a.sub(4, 4, 5)
    a.addi(6, 6, ord('0'))
    a.sb(11, 0, 6)
    a.addi(11, 11, 1)
    a.label('ones')
    a.addi(4, 4, ord('0'))
    a.sb(11, 0, 4)
    a.addi(11, 11, 1)
    a.jr(9)


# ---- draw: r2 list, r14 first settings row or the row being changed, r18 0 for the settings list,
# r20 how many rows, r22 0 to 2 for the row on the screen, r24 its number, r26 its y, r28 ramp for the name,
# r30 ramp for the value


def draw(a):
    """draw(list): the whole list screen."""
    a.begin(56, 2, 14, 18, 20, 22, 24, 26, 28, 30)
    a.move(2, 3)
    a.addi(4, 0, BLACK)
    a.jal(FILL)
    find_rows(a)
    a.addi(22, 0, 0)
    a.label('row')
    pick_row(a)
    pick_colours(a)
    a.sfeqi(18, 0)
    a.bnf('choice')
    settings_row(a)
    a.j('skip')
    a.label('choice')
    choice_row(a)
    a.label('skip')
    a.addi(22, 22, 1)
    a.sfeqi(22, 3)
    a.bnf('row')
    position(a)
    help_line(a)
    a.label('done')
    a.our('flush')
    a.end()


def find_rows(a):
    a.const(4, MENU)
    a.lwz(14, 4, 0)  # settings: the page record
    a.lwz(20, 2, COUNT)
    a.lhz(18, 2, NUMBER)
    a.sfeqi(18, 0)
    a.bnf('choice list')
    a.lwz(5, 14, 0)
    a.lwz(14, 14, 8)
    a.addi(6, 0, 20)  # bytes of a page
    a.mul(5, 5, 6)
    a.add(14, 14, 5)
    a.lwz(14, 14, 16)  # its first row
    a.j('rows')
    a.label('choice list')
    a.lwz(14, 4, CHOICES - MENU)
    a.label('rows')


def pick_row(a):
    """The row above the chosen one, the chosen one and the row below, going round at the ends."""
    a.lwz(24, 2, CHOSEN)
    a.add(24, 24, 22)
    a.addi(24, 24, -1)
    a.sfgesi(24, 0)
    a.bf('not above')
    a.add(24, 24, 20)
    a.label('not above')
    a.sfgeu(24, 20)
    a.bnf('inside')
    a.sub(24, 24, 20)
    a.label('inside')
    a.sfgeui(20, 3)  # a list of two does not show a row twice
    a.bf('show')
    a.lwz(5, 2, CHOSEN)
    a.add(5, 5, 22)
    a.addi(5, 5, -1)
    a.sfeq(5, 24)
    a.bnf('skip')
    a.label('show')


def pick_colours(a):
    """The chosen row, in the middle, is dark on a yellow box."""
    a.addi(26, 0, PITCH)
    a.mul(26, 26, 22)
    a.addi(26, 26, TOP)
    a.ramp(28, 'white')
    a.ramp(30, 'grey')
    a.sfeqi(22, 1)
    a.bnf('plain')
    a.ramp(7, 'yellow')
    a.ramp(28, 'dark')
    a.move(30, 28)
    a.addi(3, 0, 4)
    a.move(4, 26)
    a.addi(5, 0, 152)
    a.addi(6, 0, 16)
    a.corners(8, 'row')
    a.our('pill')
    a.label('plain')


def settings_row(a):
    """Picture, name and value."""
    a.addi(5, 0, ROW)
    a.mul(24, 24, 5)
    a.add(24, 24, 14)
    a.lbz(4, 24, 4)
    a.lbz(5, 24, 8)
    a.sfeqi(5, DATE_ON_PHOTOS)
    a.bnf('own picture')
    a.addi(4, 0, STAMP_ICON)
    a.label('own picture')
    a.addi(4, 4, FIRST)
    a.addi(5, 1, 0)
    a.sh(1, 0, 4)  # the character and its end mark
    a.addi(3, 0, ICON_X)
    a.move(4, 26)
    a.letters(6, 'icons')
    a.move(7, 28)
    a.addi(8, 0, 0)
    a.our('text')
    a.lwz(5, 24, 8)
    a.our('name')
    value(a)


def value(a):
    a.lwz(3, 24, 0)
    a.sfeqi(3, 0)
    a.bf('skip')
    a.addi(4, 3, -FORMAT)
    a.sfgeui(4, 2)
    a.bnf('skip')
    a.jal(SETTING_WORD)
    a.move(5, 11)
    a.addi(3, 0, END_X)
    a.addi(4, 26, 2)  # stands on the same line as the name
    a.letters(6, 'small')
    a.move(7, 30)
    a.addi(8, 0, AT_RIGHT)
    a.our('word')


def choice_row(a):
    """The name, and a dot for the saved one."""
    a.lwz(5, 14, 16)
    a.slli(24, 24, 3)
    a.add(24, 24, 5)
    a.lwz(5, 24, 4)
    a.our('name')
    a.lwz(3, 14, 0)
    a.jal(SETTING_WORD)
    a.lwz(5, 24, 4)
    a.sfeq(5, 11)
    a.bnf('skip')
    a.addi(5, 0, ord(DOT))
    a.sh(1, 0, 5)
    a.addi(5, 1, 0)
    a.addi(3, 0, DOT_X)
    a.move(4, 26)
    a.letters(6, 'small')
    a.move(7, 28)
    a.addi(8, 0, 0)
    a.our('text')


def position(a):
    """'3/10' bottom right."""
    a.lwz(24, 2, CHOSEN)
    a.move(3, 1)
    a.addi(4, 24, 1)
    a.our('number')
    a.addi(5, 0, ord('/'))
    a.sb(11, 0, 5)
    a.addi(3, 11, 1)
    a.move(4, 20)
    a.our('number')
    a.sb(11, 0, 0)
    a.addi(3, 0, END_X)
    a.move(5, 1)
    a.addi(8, 0, AT_RIGHT)
    a.our('foot')


def help_line(a):
    """Bottom left: the chosen setting's help line, or the name of the setting being changed."""
    a.sfeqi(18, 0)
    a.bnf('title')
    a.addi(5, 0, ROW)
    a.mul(24, 24, 5)
    a.add(14, 14, 24)
    a.label('title')
    a.lwz(3, 14, 8)
    a.move(4, 1)
    a.our('fetch')
    a.sfeqi(11, 0)
    a.bf('done')
    a.move(5, 1)
    a.sfeqi(18, 0)
    a.bnf('note')
    a.label('past the name')
    a.lbz(4, 5, 0)
    a.addi(5, 5, 1)
    a.sfeqi(4, 0)
    a.bnf('past the name')
    a.label('note')
    a.addi(3, 0, 8)
    a.addi(8, 0, 0)
    a.our('foot')


def name(a):
    """Part of draw: the row's name. Keeps nothing but the return place, so draw's registers pass through."""
    a.addi(3, 0, NAME_X)
    a.move(4, 26)
    a.letters(6, 'big')
    a.move(7, 28)
    a.addi(8, 0, 0)
    a.go_on_in('word')


def foot(a):
    """Part of draw: words in the thin line at the bottom."""
    a.addi(4, 0, FOOT)
    a.letters(6, 'help')
    a.ramp(7, 'grey')
    a.go_on_in('text')


# ---- Between the camera's list code and ours


def proc(a):
    """Takes the list's messages. We only answer 'draw yourself'; the rest go to the camera's own code."""
    a.lwz(4, 3, 0)
    a.sfeqi(4, DRAW_YOURSELF)
    a.bf('draw')
    a.go(LIST_MESSAGES)
    a.label('draw')
    a.lwz(3, 3, 4)
    a.go_on_in('draw')


def no_row(a):
    """In place of the routine that makes a row item, and of the settings tick: nothing to do."""
    a.addi(11, 0, 0)
    a.jr(9)


def moved(a):
    """The list asks for the new page's words after every move. We only need to redraw. The asking routine
    (ASKS in new_look.py) holds the list in r14."""
    a.move(3, 14)
    a.go(CHANGED)


ROUTINES = (fetch, word, number, draw, name, foot, proc, no_row, moved)

# ---- Where the camera's own code is changed

ONE_ROW = 0x9C800000 | 240  # the height of a row fills the list, so every move asks for a new page
ROW_HEIGHTS = {0x020104E0: 0x9C800050, 0x02010B48: 0x9C80003A}
# (first half of an address, second half, register): (old routine, ours)
POINTERS = {
    (0x02010518, 0x02010524, 4): (0x0201C168, 'no_row'),
    (0x02010538, 0x02010540, 4): (0x02010608, 'moved'),
    (0x02010B64, 0x02010B78, 4): (0x0201C9F8, 'no_row'),
    (0x02010B68, 0x02010B70, 5): (0x02010958, 'moved'),
}
TICK = 0x020839A4 + 11 * 8 + 4  # settings button table: the once-a-second entry
OLD_TICK = 0x02010730
# Both opening routines set the colours of row items here: (start, end), and the first four instructions
OPENINGS = {
    (0x02010554, 0x02010598): (0x9CA00001, 0x9CC000FB, 0xA86B0000, 0x9C800000),
    (0x02010B8C, 0x02010BD0): (0x9CA00002, 0x9CC000FB, 0xA86B0000, 0x9C800000),
}
STORE_MESSAGES = 0xD4000000 | 11 << 16 | 7 << 11 | MESSAGES  # in the list at r11, the routine at r7


def high(register, address):
    return 6 << 26 | register << 21 | address >> 16


def low(register, address):
    return 0x2A << 26 | register << 21 | register << 16 | address & 0xFFFF


def hooks(at):
    """{address: (old instruction, new instruction)}"""
    out = {address: (old, ONE_ROW) for address, old in ROW_HEIGHTS.items()}
    for (first, second, register), (old, new) in POINTERS.items():
        out[first] = high(register, old), high(register, at[new])
        out[second] = low(register, old), low(register, at[new])
    out[TICK] = OLD_TICK, at['no_row']
    for (start, end), olds in OPENINGS.items():
        skip = end - start - 12 >> 2  # a jump over the colours of row items
        news = high(7, at['proc']), low(7, at['proc']), STORE_MESSAGES, skip
        out |= {start + 4 * i: pair for i, pair in enumerate(zip(olds, news, strict=True))}
    return out
