"""Run the camera's own date routines, old and new, with only the picture chip's registers pretended."""

from typing import NamedTuple

import pytest

import date_stamp as S
import new_look
from firmware import BASE
from simulator import MEMORY, Camera

SET_UP, CHOOSE_LAYER, WHICH_LAYER = 0x020333B0, 0x02033460, 0x02033578
STAMP_PHOTO, REDRAW = 0x02045F1C, 0x02045B58
LAYER, LETTER_SET = 0x0208562C, 0x0208FB9E  # the layer: on, wide, high, x, y, then its memory
COLOURS = (0x0208B8C4, 0x0208B8C0, 0x0208B8BC)
BUFFER, WIDE, SIZE, AROUND = 0x02390000, 800, 6400, 256
READ_SWITCH, SAVE_SETTING, DATE_SWITCH = 0x0200534C, 0x02002CB8, 16
EVENING = (2026, 12, 29, 18, 30, 52)


class Stamp(NamedTuple):
    on: int
    x: int
    y: int
    bits: bytes
    colour: tuple
    letters: int


def camera(image, time=EVENING):
    out = Camera(image, time=time)
    out.call(SET_UP)
    out.put(LAYER + 12, BUFFER, 4)
    return out


def layer(c):
    at = BUFFER - MEMORY
    return bytes(c.m[at : at + SIZE])


def stamp(c, wide, high, entry=STAMP_PHOTO, on=1, time=EVENING):
    """Stamp a picture of this size over old dots, and check nothing is written around the layer."""
    c.clock(*time)
    c.call(CHOOSE_LAYER, 0)
    assert c.call(WHICH_LAYER) == 0
    c.put(0x0208FB9D, 0, 1)
    start, old = BUFFER - MEMORY, b'\xee'
    c.m[start - AROUND : start + SIZE + AROUND] = old * (SIZE + 2 * AROUND)
    c.call(entry, wide, high, on)
    assert c.m[start - AROUND : start] == c.m[start + SIZE : start + SIZE + AROUND] == old * AROUND
    colour = tuple(c.get(a, 4) for a in COLOURS)
    x, y = c.get(LAYER + 6, 2), c.get(LAYER + 8, 2)
    return Stamp(c.get(LAYER, 1), x, y, layer(c), colour, c.get(LETTER_SET, 1))


def dots(bits):
    return [(i % WIDE, i // WIDE) for i in range(8 * len(bits)) if bits[i >> 3] >> (7 - i % 8) & 1]


def expected(text):
    """The dots of this text in our letters, where the date belongs."""
    out, x = [], 512
    for ch in text:
        number = '0123456789. :'.index(ch)
        wide = 8 if number < 10 else 4
        rows = S.FONT[number * S.ROWS :][: S.ROWS]
        out += [(x + k, y) for y, row in enumerate(rows) for k in range(wide) if row >> (wide - 1 - k) & 1]
        x += wide
    return sorted(out)


@pytest.mark.parametrize('high', [480, 360])
@pytest.mark.parametrize(
    ('time', 'text'),
    [
        (EVENING, '29.12.26 18:30'),
        ((2027, 1, 1, 0, 0, 0), '01.01.27 00:00'),
        ((2026, 12, 31, 23, 59, 59), '31.12.26 23:59'),
        ((2099, 12, 31, 23, 59, 59), '31.12.99 23:59'),
        ((2000, 2, 29, 9, 5, 7), '29.02.00 09:05'),
    ],
)
def test_date_is_right_and_inside_the_photo(new, time, text, high):
    s = stamp(camera(new, time), 640, high, time=time)
    lit = sorted(dots(s.bits))
    assert lit == expected(text)
    assert (s.x, s.y, s.on) == (16, high - 20, 1)
    assert s.x + max(x for x, _ in lit) < 640
    assert s.y + S.ROWS <= high


def test_redrawing_as_the_clock_ticks_leaves_nothing_behind(new):
    time = (2026, 12, 29, 18, 38, 0)
    c = camera(new, time)
    stamp(c, 640, 480, time=time)
    c.clock(2026, 12, 29, 18, 41, 1)
    c.call(REDRAW)
    assert sorted(dots(layer(c))) == expected('29.12.26 18:41')


@pytest.mark.parametrize(('word', 'on'), [(0x81000015, 1), (0x81000014, 0)], ids=['on', 'off'])
def test_the_setting_decides_whether_the_date_is_printed(new, word, on):
    c = camera(new)
    c.call(SAVE_SETTING, DATE_SWITCH, word)
    setting = c.call(READ_SWITCH, DATE_SWITCH)
    assert setting == on
    assert stamp(c, 640, 480, on=setting).on == on


def test_changed_firmware_and_used_room_are_refused(new, old_look):
    start, end = new_look.free_room()
    emptied = new[: start - BASE] + bytes(end - start) + new[end - BASE :]
    with pytest.raises(AssertionError, match='unexpected call'):
        S.patch(emptied, start)
    with pytest.raises(AssertionError, match='in use'):
        S.patch(old_look, REDRAW)
