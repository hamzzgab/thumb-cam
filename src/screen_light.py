"""Settings: a 'Screen Light' row after Date on Photos, to dim the screen at night.

The light hangs on one pin: low is on, high is off. For the dim levels an interrupt of the chip's fourth
timer, which nothing else uses, switches that pin 250 times a second. (The timer cannot reach the pin by
itself.) On 'Full' the timer never runs and the pin is simply low, as it always was.

Every interrupt either lights the screen or darkens it, and says when the next one comes. It starts lit, so if
no interrupt comes, the light is full. While a computer uses the card the light stays on, because the computer
may then restart the camera, which ends all interrupts.
"""

import struct
from functools import cache

import icons
import new_look
import smooth_icons
import smooth_letters as letters
from assembler import call
from date_setting import MENU, ROW, SPARE
from date_setting import PLACE as DATE_PLACE
from draw_letters import LIGHT_LETTERS, read_letters
from filters import PHOTO, TABLES
from filters import ROW as LAYOUT_ROW
from firmware import BASE, original
from menu_texts import LIGHT_TEXTS, SCREEN_LIGHT
from routine_code import Routine

# The camera's own routines
SET_PIN, START_TIMER, STOP_TIMER, CLOCK = 0x0202DEE8, 0x02021C84, 0x02021D80, 0x020202F8
SETTING_WORD, SAVE, APPLY_ALL = 0x02002CF4, 0x02002A58, 0x02005874
PORT, PIN, PIN_ON = 0, 1 << 9, 0  # the light
PINS = 0x8000  # special register with the pins of port 0
TIMER, TIMER_CLOCK, SPEED = 3, 13, 250  # the fourth timer, the number of its clock, turns a second
STATE, COUNTER, LENGTH, RUNNING = (
    0x9830,
    0x9834,
    0x9838,
    8,
)  # its special registers; RUNNING is a bit of STATE
TICKS = 144_000_000 // 128 // SPEED  # of the timer, in one turn
LIGHT_ON = 0x020840C8  # where the camera notes whether the light is on
MODE_NOW, COMPUTER = 0x0208A1C4, 10  # the camera's mode, and the one in which a computer uses the card

SETTING = 29  # saved with the others, never read by the camera; its default word is FULL
FULL, MEDIUM, DIM, NIGHT = (
    0x8100002D + n for n in range(4)
)  # '0', '-1', '-2', '-3' in the camera's own words
PERCENT = {MEDIUM: 50, DIM: 15, NIGHT: 8}  # how much of the time the light is on
LEVELS = (FULL, *PERCENT)
PICTURE = 7  # a number the settings list did not use
PLACE = DATE_PLACE + 1
SPARE_END = SPARE + LAYOUT_ROW * (TABLES[PHOTO][1] + 1)

HOOKS = {  # address: (the routine it called, ours)
    0x02014D24: (SET_PIN, 'light'),  # the screen's driver, on
    0x02014D3C: (SET_PIN, 'light'),  # the same, off
    0x020110E8: (SAVE, 'chosen'),  # a choice was made in the settings
    0x02011094: (APPLY_ALL, 'reset'),  # back to default settings
}


def light(a):
    """light(port, pin, high): what the screen's driver asks for, at the chosen level."""
    a.begin(0, 2, 14)
    a.andi(2, 5, 255)
    a.sfeqi(2, PIN_ON)
    a.bnf('steady')
    a.addi(3, 0, SETTING)
    a.jal(SETTING_WORD)
    for word, percent in PERCENT.items():
        lit = TICKS * percent // 100
        a.const(4, word)
        a.const(14, lit << 16 | TICKS - lit)
        a.sfeq(11, 4)
        a.bf('dim')
    a.label('steady')
    a.addi(3, 0, TIMER)
    a.jal(STOP_TIMER)
    set_pin(a, 2)
    a.j('done')
    a.label('dim')
    a.const(4, a.address('times'))
    a.sw(4, 0, 14)
    a.mfspr(4, 0, STATE)
    a.andi(4, 4, RUNNING)
    a.sfeqi(4, 0)
    a.bnf('done')  # it goes on with the new times
    set_pin(a, 2)
    a.addi(3, 0, TIMER_CLOCK)
    a.addi(4, 0, 1)
    a.jal(CLOCK)
    a.addi(3, 0, TIMER)
    a.addi(4, 0, SPEED)
    a.const(5, a.address('switch'))
    a.jal(START_TIMER)
    a.label('done')
    a.end()


def set_pin(a, high):
    a.addi(3, 0, PORT)
    a.addi(4, 0, PIN)
    a.move(5, high)
    a.jal(SET_PIN)


def switch(a):
    """Called at every interrupt of the timer: lit becomes dark and dark becomes lit.

    The counter is set back first. So an interrupt that comes late only makes this turn longer, and can never
    miss the end of the next one."""
    a.const(8, a.address('times'))
    a.mfspr(5, 0, PINS)
    a.andi(4, 5, PIN)
    a.sfeqi(4, 0)
    a.bnf('light it')
    a.const(4, MODE_NOW)
    a.lwz(4, 4, 0)
    a.sfeqi(4, COMPUTER)
    a.bf('light it')
    a.ori(5, 5, PIN)
    a.lhz(6, 8, 0)  # little-endian: the time dark comes first
    a.j('set')
    a.label('light it')
    a.addi(4, 0, ~PIN)
    a.and_(5, 5, 4)
    a.lhz(6, 8, 2)
    a.label('set')
    a.addi(6, 6, -1)
    a.mtspr(0, 5, PINS)
    a.mtspr(0, 0, COUNTER)
    a.mtspr(0, 6, LENGTH)
    a.jr(9)


def chosen(a):
    """Save the settings, then show the new level."""
    a.begin(0)
    a.jal(SAVE)
    a.our('again')
    a.end()


def reset(a):
    """Apply all settings, then show the default level."""
    a.begin(0)
    a.jal(APPLY_ALL)
    a.our('again')
    a.end()


def again(a):
    """Set the light again, unless it is off."""
    a.const(4, LIGHT_ON)
    a.lwz(5, 4, 0)
    a.sfeqi(5, 0)
    a.bf('off')
    a.addi(3, 0, PORT)
    a.addi(4, 0, PIN)
    a.addi(5, 0, PIN_ON)
    a.go_on_in('light')
    a.label('off')
    a.jr(9)


ROUTINES = (light, switch, chosen, reset, again)


def assemble(at):
    """{name: code}, and the times lit and dark, which `light` fills in."""
    out = {}
    for write in ROUTINES:
        a = Routine(write.__name__, at)
        write(a)
        out[write.__name__] = a.finish()
    return out | {'times': bytes(4)}


@cache
def placed():
    """Where each part goes, and the room left: the code of a window that nothing opens (see new_look.py)."""
    start, end, _ = new_look.MORE_OWNED[1]
    assert not any(start <= at < end for at in new_look.addresses().values()), 'this room is in use'
    at, ends = new_look.place(assemble({}), [(start, end)])
    return at, (ends[0], end)


# ---- The settings list


def new_rows(d):
    """The settings list with our row, and where it is."""
    count, address = struct.unpack_from('<II', d, MENU)
    start, size = address - BASE, ROW * count
    assert start > SPARE and start + size <= SPARE_END, 'the settings list is not where the date row put it'
    assert not any(d[start + size : SPARE_END]), 'the place after the settings list is in use'
    rows = [d[start + ROW * i : start + ROW * (i + 1)] for i in range(count)]
    levels = address + size + ROW  # after the longer list
    row = SETTING, 0x80000000 | PICTURE, 0x81000000 | SCREEN_LIGHT, len(LEVELS), levels
    rows.insert(PLACE, struct.pack('<5I', *row))
    return start, rows


# ---- Its words and icon. Everything the lists draw with stays where it is; ours goes behind the batteries.


def sun_icon():
    im = letters.SmoothIcon()
    ways = [(0, 1), (0, -1), (1, 0), (-1, 0), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)]
    rays = [((8 + 4.8 * x, 8 + 4.8 * y), (8 + 6.8 * x, 8 + 6.8 * y)) for x, y in ways]
    im.shape(icons.WHITE, lambda p: p.disc(8, 8, 3), *[lambda p, r=r: p.line(*r, w=1.4) for r in rays])
    return im.letter()


def add_words(d, out):
    """Fill in the empty places for our words and letters in the lists' tables."""
    store = letters.Store()
    resource, table, _ = icons.load(d)
    last = max(resource + table[n][2] for n in smooth_icons.BATTERIES)
    start, end = last + smooth_icons.WIDE * smooth_icons.HIGH, letters.ROOM[-1][1]
    store.at = [letters.ROOM[0][1], start]  # only the room behind the batteries
    tables = letters.layout().tables
    pictures = read_letters(LIGHT_LETTERS) | {('icons', chr(letters.FIRST + PICTURE)): sun_icon()}
    places = {
        letters.LOW + tables[kind] + 4 * (ord(ch) - letters.FIRST): struct.pack(
            '<HH', *letters.record(store, *picture)
        )
        for (kind, ch), picture in pictures.items()
    }
    for word, texts in LIGHT_TEXTS.items():
        data = b''.join(text.encode('ascii') + b'\0' for text in texts)
        places[letters.LOW + letters.layout().words + 2 * word] = struct.pack('<H', store.add(data))
    for at, data in places.items():
        assert not any(d[at : at + len(data)]), f'the place at {at:#x} is in use'
        out[at : at + len(data)] = data
    assert d[start:end] == original()[start:end], 'the place behind the batteries is in use'
    for at, data in store.parts.items():
        assert start <= at and at + len(data) <= end
        out[at : at + len(data)] = data


def patch(d):
    out = bytearray(d)
    start, rows = new_rows(d)
    data = b''.join(rows) + b''.join(struct.pack('<II', 0, word) for word in LEVELS)
    assert start + len(data) <= SPARE_END, f'{len(data)} bytes do not fit'
    out[start : start + len(data)] = data
    struct.pack_into('<I', out, MENU, len(rows))
    add_words(d, out)
    at = placed()[0]
    for name, data in assemble(at).items():
        out[at[name] - BASE : at[name] - BASE + len(data)] = data
    for address, (old, new) in HOOKS.items():
        found = struct.unpack_from('<I', d, address - BASE)[0]
        assert found == call(address, old), f'unexpected instruction at {address:#x}: {found:08x}'
        struct.pack_into('<I', out, address - BASE, call(address, at[new]))
    return bytes(out)
