"""Eight filters with their names on screen, and one style for the video, playback and menu screens.

The camera's own filter routine (0x020499c8, 4.4 KB for many lens chips) is replaced by a small one for this
camera's chip, followed by the filter numbers, their names, the button code and two longer layout tables.
Other code only ever calls its first instruction, which stays in the same place.
"""

import hashlib
import struct

from assembler import Asm
from firmware import BASE, rgb565, slot

START, END, DATA = 0x020499C8, 0x0204AB50, 0x020499C8 + 0x2C0
OLD_SHA = '83daa11214a4083c42a033837407c8fc9085bbb86d7ed66a8b728ce0b670facc'
NAMES = ('NORMAL', 'CINEMA', 'FADE', 'INSTANT', 'DISPOSABLE', 'SEPIA', 'NOIR', 'POP', 'VAPOR')
NAME = 16  # bytes for each, a power of two
# Lens chip settings each filter fills in, after a page choice (0xfd, page). Page 1 is left chosen, as before.
TONE = (0x47, 0x48, 0x49, *range(0x6E, 0x84), *range(0xB3, 0xBB))  # page 1
MIX = (*range(0xA0, 0xA9), *range(0xAC, 0xB5))  # page 2
PAGE = 0xFD
ORDER = bytes([PAGE, 1, *TONE, PAGE, 2, *MIX, PAGE, 1, 0])
# One line per name, in ORDER's order. Worked out by filter_design.values().
VALUES = (
    '0000000003070d17293d4f5f798c9da9b3bec7d0d6dee4e9eeb0907055b09070559be401f28fff01dba48021dff2a0eeead9bd',
    '00000006080a0e1524374a5b798ea2afbac5ced6dce3e7ebefcaa68162caa68162c2cdf1f47219f61476a316c7f1800fe71684',
    '0000003436393d44505e6a7587949fa7aeb6bcc2c6cbd0d3d6614f3e2f614f3e2f92e601f28fff01d7b4781fe1f2a0eee8d5d0',
    '0000000a0b0c0e131f3144577890a6b4c0cbd4dce1e7ebeef0b9977659b9977659aee101f28fff01e2838f25dbf2a0eeeee197',
    '0000001a1a1a1b1e28394c60839eb5c4d0dce5edf1f6fafcfdeec29773eec297739deff4e9abebfb0283832eceedbdd6e90394',
    '10986410121519202f4052627c90a1adb7c2cad2d7dee3e7eab0907055b09070559be401f28fff01dba48021dff2a0eeead9bd',
    '208080000000000004162e477496b3c7d5e4eef7fbffffffffb0907055b09070559be401f28fff01dba48021dff2a0eeead9bd',
    '00000000000000000000464646a5a5a5a5a5ffffffffffffffffd1a27bffd1a27b9be401f28fff01dba48021dff2a0eeead9bd',
    '0000002224262a313f5161708a9daeb9c3cdd5dde2e8edf0f4eec29773eec29773bdbc1af65b2817e3ac9902f8f16623fbecc0',
)
MODE = 0x0208D11C + 102  # which filter is on
CHIP = 0x0208BFA0  # points at facts about the lens chip; its type is at +64
SEND, PAUSE, ITEM, TEXT, SHOW = 0x02048F70, 0x0202AADC, 0x02019FE0, 0x0201E874, 0x0201E7B4
LABEL = 22  # a number no other item uses
PHOTO, VIDEO = 0x84FEC, 0x855EC  # screens; their layout table's address is at +4
TABLES = {PHOTO: (0x8507C, 12), VIDEO: (0x85694, 9)}
# button table places: (old code, new code)
EVENTS = {
    0x85000: (0x02008D88, 'photo open'),
    0x85030: (0x02009070, 'next'),
    0x85020: (0x020090D0, 'previous'),
    0x85600: (0x0200E0A4, 'video open'),
    0x85630: (0x0200E3BC, 'next'),
    0x85620: (0x0200E41C, 'previous'),
}

ICON, WORDS = 0x0201A4F8, 0x0201D334
BLACK, ORANGE, GREY, LEFT, CENTRE = 1, 30, 33, 1, 2
# place: (kind, id, old x y w h, new x y w h, (alignment, colour) of its text)
LAYOUT = {
    0x856C4: (ICON, 0, (2, 0, 32, 48), (6, 9, 32, 48), None),  # video mode
    0x856F4: (ICON, 8, (250, 0, 32, 48), (246, 9, 32, 48), None),  # card
    0x85724: (ICON, 6, (210, 2, 32, 48), (210, 9, 32, 48), None),  # flash
    0x85784: (ICON, 10, (288, 2, 32, 48), (282, 9, 32, 48), None),  # battery
    0x857B4: (WORDS, 13, (10, 200, 250, 30), (0, 198, 234, 42), (CENTRE, GREY)),  # date
    0x85754: (WORDS, 2, (40, 10, 100, 30), (234, 198, 86, 42), (CENTRE, ORANGE)),  # recording time
    0x853C8: (ICON, 0, (0, 2, 33, 48), (6, 9, 33, 48), None),  # playback mode
    0x853F8: (ICON, 7, (34, 0, 32, 48), (246, 9, 32, 48), None),  # card
    0x85488: (ICON, 9, (288, 2, 32, 48), (282, 9, 32, 48), None),  # battery
    # file name; runs under the next two
    0x85428: (WORDS, 11, (5, 46, 160, 30), (0, 198, 212, 42), (LEFT, GREY)),
    0x85458: (WORDS, 2, (168, 6, 60, 48), (144, 198, 68, 42), (CENTRE, ORANGE)),  # photo size
    0x854E8: (WORDS, 14, (64, 10, 100, 30), (144, 198, 68, 42), (CENTRE, ORANGE)),  # playing time, same place
    0x854B8: (WORDS, 12, (190, 46, 120, 30), (212, 198, 108, 42), (CENTRE, GREY)),  # 0011/0012
}
# memory address: (old instruction, new). Small font, centred and orange for times that code styles itself.
CODE = {
    0x0200D604: (0x9C800001, 0x9C800000),  # recording time: font
    0x0200D610: (0x9CC000FB, 0x9CC0001E),  # recording time: colour
    0x0200D624: (0xA8820000, 0x9C820001),  # 0:00:00 fits the bar; was 00:00:00
    0x0200E548: (0x9C800001, 0x9C800000),  # recording starts: stays red
    0x02009CBC: (0x9CC000FB, 0x9CC0001E),  # playing time
    0x0200EE6C: (0x9C8000F7, 0x9C8000F5),  # date setting: same colours as the menus
    0x0200EE84: (0x9C8000F5, 0x9C8000F6),
}
COLOURS = {
    245: ((0, 128, 224), (200, 92, 0)),  # chosen menu row: blue to a deep orange white text can be read on
    246: ((112, 116, 112), (32, 36, 44)),
    241: ((80, 80, 80), (32, 36, 44)),
    242: ((48, 48, 48), (20, 22, 28)),
}


FRAME = 28  # bytes of stack each routine takes
ROW = 48  # bytes in one row of a layout table
STYLE = slice(17, ROW)  # the part of a row after its background: font, alignment, colour and more
BAR_LABELS = {PHOTO: 0x851CC, VIDEO: 0x857B4}  # whose style the name's label copies


class FilterCode(Asm):
    """The routines that replace the camera's own. `at` holds where each one starts."""

    def __init__(self):
        super().__init__(START)
        self.at = {}
        self.values = DATA
        self.order = self.values + sum(len(v) // 2 for v in VALUES)
        self.names = self.order + len(ORDER)

    def begin(self, name, *keep):
        self.label(name)
        self.at[name] = self.labels[name]
        self.sw(1, -4, 9)
        self.sw(1, -8, 1)
        for i, register in enumerate(keep):
            self.sw(1, -12 - 4 * i, register)
        self.addi(1, 1, -FRAME)

    def end(self, *keep, result=None):
        self.addi(1, 1, FRAME)
        if result is not None:
            self.addi(11, 0, result)
        self.lwz(9, 1, -4)
        for i, register in enumerate(keep):
            self.lwz(register, 1, -12 - 4 * i)
        self.jr(9)

    def pause(self, on):
        self.addi(3, 0, on)
        self.jal(PAUSE)

    def set_filter(self):
        """set(filter): send all its numbers to the lens chip."""
        self.begin('set', 2, 14)
        self.andi(2, 3, 255)
        self.only_for_this_chip('set done')
        self.sfgeui(2, len(NAMES))
        self.bnf('known')
        self.addi(2, 0, 0)
        self.label('known')
        self.addi(4, 0, len(VALUES[0]) // 2)
        self.mul(2, 2, 4)
        self.const(4, self.values)
        self.add(2, 2, 4)
        self.const(14, self.order)
        self.pause(0)
        self.send_all()
        self.pause(1)
        self.label('set done')
        self.end(2, 14)

    def only_for_this_chip(self, otherwise):
        self.const(4, CHIP)
        self.lwz(4, 4, 0)
        self.lbz(4, 4, 64)
        self.sfeqi(4, 0x39)
        self.bnf(otherwise)

    def send_all(self):
        """r14 walks the settings, r2 their values. A page choice has its value right behind it."""
        self.label('more')
        self.lbz(4, 14, 0)
        self.sfeqi(4, 0)
        self.bf('sent')
        self.sb(1, 0, 4)
        self.addi(14, 14, 1)
        self.sfeqi(4, PAGE)
        self.bnf('value')
        self.lbz(4, 14, 0)
        self.addi(14, 14, 1)
        self.j('send')
        self.label('value')
        self.lbz(4, 2, 0)
        self.addi(2, 2, 1)
        self.label('send')
        self.sb(1, 1, 4)
        self.ori(3, 1, 0)
        self.jal(SEND)
        self.j('more')
        self.label('sent')

    def show_name(self):
        """label(window): show the filter's name, or nothing for Normal."""
        self.begin('label', 2)
        self.addi(4, 0, LABEL)
        self.jal(ITEM)
        self.sfeqi(11, 0)
        self.bf('label done')
        self.ori(2, 11, 0)
        self.const(4, MODE)
        self.lbz(4, 4, 0)
        self.sfeqi(4, 0)
        self.bf('hide')
        self.sfgeui(4, len(NAMES))
        self.bf('hide')
        self.slli(4, 4, 4)
        self.const(5, self.names)
        self.add(4, 4, 5)
        self.ori(3, 2, 0)
        self.jal(TEXT)
        self.show(1)
        self.j('label done')
        self.label('hide')
        self.show(0)
        self.label('label done')
        self.end(2)

    def show(self, on):
        self.ori(3, 2, 0)
        self.addi(4, 0, on)
        self.jal(SHOW)

    def button(self, name, change):
        """next / previous(window, count, values): only on a press, as the original."""
        self.begin(name, 2)
        self.ori(2, 3, 0)
        self.sfeqi(4, 1)
        self.bnf(name + ' done')
        self.lwz(4, 5, 0)
        self.sfeqi(4, 0)
        self.bnf(name + ' done')
        self.const(5, MODE)
        self.lbz(3, 5, 0)
        self.sfgeui(3, len(NAMES))  # a number saved by an older version counts as Normal
        self.bnf(name + ' valid')
        self.addi(3, 0, 0)
        self.label(name + ' valid')
        change()
        self.sb(5, 0, 3)
        self.jall('set')
        self.ori(3, 2, 0)
        self.jall('label')
        self.label(name + ' done')
        self.end(2, result=0)

    def one_up(self):
        self.addi(3, 3, 1)
        self.sfgeui(3, len(NAMES))
        self.bnf('next ok')
        self.addi(3, 0, 0)
        self.label('next ok')

    def one_down(self):
        self.sfeqi(3, 0)
        self.bnf('previous less')
        self.addi(3, 0, len(NAMES))
        self.label('previous less')
        self.addi(3, 3, -1)

    def opening(self, name, original):
        """Opening a screen: the original code, then the name."""
        self.begin(name, 2, 14)
        self.ori(2, 3, 0)
        self.jal(original)
        self.ori(14, 11, 0)
        self.ori(3, 2, 0)
        self.jall('label')
        self.ori(11, 14, 0)
        self.end(2, 14)


def code():
    """Return the instructions and where each routine starts."""
    a = FilterCode()
    a.set_filter()
    a.show_name()
    a.button('next', a.one_up)
    a.button('previous', a.one_down)
    a.opening('photo open', 0x02008D88)
    a.opening('video open', 0x0200E0A4)
    out = a.finish()
    assert a.at['set'] == START and len(out) <= DATA - START, len(out)
    return out.ljust(DATA - START, b'\0'), a.at


def data():
    names = b''.join(n.encode().ljust(NAME, b'\0') for n in NAMES)
    out = b''.join(map(bytes.fromhex, VALUES)) + ORDER + names
    return out + b'\0' * (-len(out) % 4)


def name_row(style):
    """The layout row for the filter's name, styled like a label in the bar."""
    row = bytearray(ROW)
    struct.pack_into('<Ih4h', row, 0, WORDS, LABEL, 4, 150, 132, 42)
    row[16] = BLACK
    row[STYLE] = style
    row[32:35] = bytes((CENTRE, ORANGE, 0))
    return row


def longer_table(d, out, screen):
    """A copy of a screen's layout table with one more row, for the filter's name."""
    table, rows = TABLES[screen]
    end = table + ROW * rows
    assert struct.unpack_from('<I', d, screen + 4)[0] == table + BASE, 'layout table is not where expected'
    assert d[end : end + 4] == bytes(4), 'layout table has more rows than expected'
    style = out[BAR_LABELS[screen] :][STYLE]
    return out[table:end] + name_row(style) + out[end : end + ROW]


def change_layout(d, out):
    for at, (kind, number, old, new, text) in LAYOUT.items():
        expected = struct.unpack_from('<Ih4h', d, at) == (kind, number, *old) and d[at + 16] == 255
        assert expected, f'unexpected layout at {at:#x}'
        struct.pack_into('<4h', out, at + 6, *new)
        if text:
            out[at + 16] = BLACK
            out[at + 32 : at + 35] = bytes((*text, 0))


def change_words(d, out, changes):
    """Replace whole 4-byte values, each only if the old one is as expected."""
    for at, (old, new) in changes.items():
        assert struct.unpack_from('<I', d, at)[0] == old, f'unexpected contents at {at:#x}'
        struct.pack_into('<I', out, at, new)


def change_colours(d, out):
    palette = slot(d, 6)[0]
    for n, (old, new) in COLOURS.items():
        at = palette + 4 * n
        assert struct.unpack_from('<I', d, at)[0] & 0xFFFF == rgb565(old), f'colour {n} is not as expected'
        struct.pack_into('<I', out, at, 0x1F0000 | rgb565(new))


def room():
    """Memory after the new code that the camera's old routine leaves free: (start, end)."""
    tables = sum(ROW * (rows + 2) for _, rows in TABLES.values())  # each with its new row and end row
    return DATA + len(data()) + tables, END


def patch(d):
    out, lo, hi = bytearray(d), START - BASE, END - BASE
    assert hashlib.sha256(d[lo:hi]).hexdigest() == OLD_SHA, 'filter routine is not the expected one'
    change_layout(d, out)
    change_words(d, out, {at - BASE: change for at, change in CODE.items()})
    change_colours(d, out)
    body, where = code()
    body += data()
    for screen in TABLES:
        struct.pack_into('<I', out, screen + 4, START + len(body))
        body += longer_table(d, out, screen)
    change_words(d, out, {at: (old, where[new]) for at, (old, new) in EVENTS.items()})
    for table, rows in TABLES.values():  # both have moved, so their old places are free
        out[table : table + ROW * (rows + 1)] = bytes(ROW * (rows + 1))
    assert START + len(body) == room()[0], 'the length is not as announced'
    out[lo:hi] = body.ljust(hi - lo, b'\0')
    return bytes(out)
