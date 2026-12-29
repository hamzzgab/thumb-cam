"""Held buttons keep scrolling, the date setting works, and the room for all this was really unused."""

import struct

import pytest

import new_look
import screens as S
from firmware import BASE
from messages import DARK
from simulator import MENU, NEXT, OK, PREVIOUS, W
from smooth_letters import ramps
from watched import CHOSEN, Watched, settings

VALUES, SET_CLOCK = 0x0208A2D0, 0x02031268
SAVE_SETTING, LANGUAGE, KOREAN = 0x02002CB8, 7, 0x81000008
FILE_NOW, FILES = 0x0208D11C + 52, 12
BUSY, STOP_PLAYING, PLAYING, SHOW_FILE = 0x020441A0, 0x0200BAC8, 0x02044E44, 0x02009C08
PRESS, HELD, LET_GO = 0, 1, 2
MOVHI, ORI, ADDI, RETURN, JUMPS = 0x06, 0x2A, 0x27, 0x11, (0, 1, 3, 4)


# ---- Held buttons


@pytest.mark.parametrize(
    ('button', 'step'), [(S.HELD_NEXT, 1), (S.HELD_PREVIOUS, -1), (NEXT, 1), (PREVIOUS, -1)]
)
def test_lists_scroll_while_a_button_is_held(new, button, step):
    for camera in (settings(new, row=1), settings(new, row=1).press(OK)):
        rows = camera.rows()
        row = camera.row()
        for how in (PRESS, HELD, HELD, HELD):
            row = (row + step) % rows
            assert camera.event(button, how).row() == row
        assert camera.event(button, LET_GO).row() == row


def playback(new):
    camera = Watched(new).start('playback')
    camera.stubs |= dict.fromkeys((BUSY, STOP_PLAYING, PLAYING, SHOW_FILE), lambda c, r: 0)
    return camera


def test_holding_previous_goes_back_through_the_files(new):
    camera, seen = playback(new), []
    for button, how in (
        (PREVIOUS, PRESS),
        (PREVIOUS, HELD),
        (S.HELD_PREVIOUS, PRESS),
        *[(S.HELD_PREVIOUS, HELD)] * 9,
    ):
        seen.append(camera.event(button, how).get(FILE_NOW, 4))
    assert seen == [10, 9, 8, 7, 6, 5, 4, 3, 2, 1, FILES, 11]


def test_holding_next_never_skips_a_file_before_the_delete_menu(new):
    camera = playback(new)
    camera.event(NEXT, PRESS)
    now = camera.get(FILE_NOW, 4)
    camera.event(NEXT, HELD)
    assert camera.get(FILE_NOW, 4) == now
    camera.event(S.HELD_NEXT, PRESS)
    assert camera.rows() == 3


@pytest.mark.parametrize('window', S.WINDOWS)
def test_longer_button_tables_keep_every_old_entry(new, before, window):
    def table(d):
        at, out = struct.unpack_from('<I', d, window - BASE)[0] - BASE, {}
        while (pair := struct.unpack_from('<II', d, at))[0] != S.END:
            out[pair[0]] = pair[1]
            at += 8
        return out

    old, longer = table(before), table(new)
    assert set(longer) - set(old) <= {S.HELD_PREVIOUS, S.HELD_NEXT}
    changed = {k for k in old if longer[k] != old[k]}
    assert changed <= {0x0B}, 'only the place of our own routine for the tick may differ'


# ---- Date setting


def date(new, time=(2026, 12, 9, 8, 5, 7)):
    return Watched(new, time=time).start('photo').open('date')


def values(camera):
    return [camera.get(VALUES + 4 * i, 4) for i in range(6)]


def chosen(camera):
    return camera.get(camera.item(0)['at'] + CHOSEN, 4)


def yellow(camera):
    """Which of the six boxes is yellow, by the dot at the middle of its left edge."""
    px, full = camera.pixels(), ramps()[1]['yellow'][2]
    return [i for i, (x, y, _) in enumerate(S.FIELDS) if px[(y + 8) * W + x] == full]


def test_ok_goes_through_the_fields_and_then_sets_the_clock(new):
    camera, sent = date(new), []
    camera.stubs[SET_CLOCK] = lambda c, r: sent.append(bytes(c.get(r[3] + i, 1) for i in range(7)))
    for field in range(6):
        assert (chosen(camera), yellow(camera)) == (field, [field])
        camera.press(NEXT if field % 2 else PREVIOUS)
        camera.press(OK)
    assert len(sent) == 1
    assert struct.unpack('<H5B', sent[0]) == tuple(values(camera))


@pytest.mark.parametrize('field', range(6))
@pytest.mark.parametrize('button', [S.HELD_NEXT, S.HELD_PREVIOUS])
def test_holding_keeps_changing_a_field(new, field, button):
    held, pressed = (date(new).press_all(*[OK] * field) for _ in range(2))
    for how in (PRESS, HELD, HELD):
        held.event(button, how)
    pressed.press_all(*[NEXT if button == S.HELD_NEXT else PREVIOUS] * 3)
    assert values(held) == values(pressed) != values(date(new))
    assert held.pixels() == pressed.pixels()


def test_a_changed_value_is_drawn_and_has_two_digits(new):
    camera = date(new).press_all(OK, OK)
    seen = {camera.pixels()}
    for _ in range(3):
        seen.add(camera.press(NEXT).pixels())
    assert len(seen) == 4
    assert date(new, (2026, 1, 1, 0, 0, 0)).pixels() != date(new, (2026, 10, 10, 10, 10, 10)).pixels()


@pytest.mark.parametrize('field', range(6))
def test_values_stay_in_their_boxes(new, field):
    x, y, wide = S.FIELDS[field]
    for time in ((2028, 12, 28, 20, 58, 58), (2044, 10, 30, 23, 44, 44)):
        px = date(new, time).press_all(*[OK] * field).pixels()
        letters = {a for b in range(y, y + 16) for a in range(x + 4, x + wide - 4) if px[b * W + a] == DARK}
        edges = {
            px[b * W + a] for b in range(y + 1, y + 15) for a in (x + 2, x + 3, x + wide - 4, x + wide - 3)
        }
        assert letters and DARK not in edges


def test_date_setting_in_another_language(new):
    camera = Watched(new)
    camera.call(SAVE_SETTING, LANGUAGE, KOREAN)
    camera.start('photo').open('date')
    assert yellow(camera) == [0]
    camera.press_all(OK, NEXT, PREVIOUS)


def test_leaving_the_date_setting_shows_the_photo_screen(new):
    camera = date(new)
    camera.stubs[SET_CLOCK] = lambda c, r: 0
    camera.press_all(*[OK] * 6)
    assert camera.pixels() == Watched(new, time=(2026, 12, 9, 8, 5, 7)).start('photo').pixels()


# ---- The room that was used


def targets(d):
    """(place, address it jumps to or makes) for every instruction of the original program."""
    high = {}
    for at in range(0x2400, 0x6D400, 4):
        word, here = struct.unpack_from('<I', d, at)[0], at + BASE
        kind = word >> 26
        if kind in JUMPS:
            far = word & 0x3FFFFFF
            yield here, here + 4 * (far - (far >> 25 << 26)) & 0xFFFFFFFF
        elif kind == MOVHI:
            high[word >> 21 & 31] = (word & 0xFFFF) << 16
        elif kind == RETURN:
            high.clear()
        elif kind in (ORI, ADDI) and word >> 16 & 31 in high:
            low = word & 0xFFFF
            yield here, high[word >> 16 & 31] + (low if kind == ORI else low - (low >> 15 << 16))
        if kind in (ORI, ADDI):
            high.pop(word >> 21 & 31, None)


def test_nothing_reaches_the_windows_whose_place_was_taken(stock):
    """Their code and tables only point to each other. The two small routines that would open one are never
    called themselves."""
    code, tables = [r[:2] for r in new_look.MORE_OWNED[:2]], (S.EVENTS[0], new_look.MORE_OWNED[-1][1])
    openers = [(0x020060CC, 0x020060F8), (0x020060F8, 0x02006124)]
    islands = [*code, tables, *openers, (0x02083B94, 0x02083C84)]

    def island(address):
        return any(start <= address < end for start, end in islands)

    assert [hex(a) for a, to in targets(stock) if island(to) and not island(a)] == []
    words = {at + BASE: struct.unpack_from('<I', stock, at)[0] for at in range(0x6D400, 0x8C200, 4)}
    by_chance = {0x02010000, 0x02010100, 0x02010101, 0x02010105, 0x02010200}  # tables of numbers from 0 to 5
    assert [hex(a) for a, to in words.items() if island(to) and not island(a) and to not in by_chance] == []
    calls = [to for _, to in targets(stock)]
    assert not any(start in calls or start in words.values() for start, _ in openers)


def test_menu_opens_the_settings_as_before(new):
    assert Watched(new).start('photo').press(MENU).rows() == 11
