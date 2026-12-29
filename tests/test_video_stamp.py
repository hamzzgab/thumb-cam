"""The date on videos and small previews: the same digits as on photos, in the same corner."""

import pytest

import video_stamp as V
from test_date_stamp import EVENING, REDRAW, STAMP_PHOTO, camera, dots, expected, layer, stamp

STAMP_PREVIEW = 0x02045E84
TEXT = '29.12.26 18:30'
LARGE = [(1920, 1080), (1280, 720), (3840, 2160)]
SMALL = [(320, 240, STAMP_PHOTO), (160, 80, STAMP_PREVIEW)]
MINUTES = [(0, 0), (12, 34), (17, 58), (23, 59)]


def large(text):
    """The dots of this text in the large digits."""
    out, x = [], 0
    for ch in text:
        number = '0123456789. :'.index(ch)
        wide = 2 if number < 10 else 1
        start = 40 * number if number < 10 else 400 + 20 * (number - 10)
        for y in range(V.ROWS):
            row = int.from_bytes(V.FONT[start + wide * y :][:wide], 'big')
            out += [(x + k, y) for k in range(8 * wide) if row >> (8 * wide - 1 - k) & 1]
        x += 8 * wide
    return sorted(out)


def in_the_corner(s, wide, high, share):
    """Bottom right, clear of the edges."""
    across = [s.x + x for x, _ in dots(s.bits)]
    down = [s.y + y for _, y in dots(s.bits)]
    assert 0 < wide - max(across) <= share * wide
    assert 0 < high - max(down) <= share * high
    assert min(across) > 0


@pytest.mark.parametrize(('wide', 'high'), LARGE)
@pytest.mark.parametrize(('hour', 'minute'), MINUTES)
def test_a_video_gets_large_digits(new, wide, high, hour, minute):
    time = (2026, 12, 29, hour, minute, 7)
    s = stamp(camera(new, time), wide, high, time=time)
    assert dots(s.bits) == sorted(large(f'29.12.26 {hour:02}:{minute:02}'), key=lambda p: (p[1], p[0]))
    in_the_corner(s, wide, high, 0.05)


@pytest.mark.parametrize(('wide', 'high', 'entry'), SMALL)
def test_a_small_picture_gets_the_photo_digits(new, wide, high, entry):
    s = stamp(camera(new), wide, high, entry)
    assert sorted((x + 512, y) for x, y in dots(s.bits)) == expected(TEXT)
    in_the_corner(s, wide, high, 0.13)


@pytest.mark.parametrize(
    'order', [((1280, 720), (640, 480)), ((160, 80), (640, 480)), ((640, 480), (1280, 720))]
)
def test_one_size_leaves_nothing_behind_for_the_next(new, order):
    used = camera(new)
    first = stamp(used, *order[0])
    assert stamp(used, *order[1]) == stamp(camera(new), *order[1])
    assert stamp(used, *order[0]) == first


def test_photos_are_stamped_exactly_as_before(new, before):
    was = stamp(camera(before), 640, 480)
    assert stamp(camera(new), 640, 480) == was
    assert was.colour == stamp(camera(new), 1280, 720).colour


def test_the_time_in_a_video_moves_on(new):
    c = camera(new)
    stamp(c, 1280, 720, time=EVENING)
    c.clock(2026, 12, 29, 18, 31, 1)
    c.call(REDRAW)
    assert sorted(dots(layer(c))) == large('29.12.26 18:31')


@pytest.mark.parametrize(('wide', 'high'), [*LARGE, (640, 480)])
def test_switched_off_shows_nothing(new, wide, high):
    assert stamp(camera(new), wide, high, on=0).on == 0
