"""Check the new lists by pressing their buttons in the simulator."""

import pytest

import build
import fun_entry
import menu_lists
import new_look
import smooth_letters
from firmware import BASE
from menu_texts import LIGHT_TEXTS, SCREEN_LIGHT, TEXTS
from simulator import MENU, NEXT, OK, PREVIOUS, H, W
from watched import Watched, settings

ROWS = (0x46, 0x7E, 0x4E, 0x69, SCREEN_LIGHT, 0x4F, 0x4A, 0x49, 0x4D, 0x52, 0x53)
NAMES = [(TEXTS | LIGHT_TEXTS)[word][0] for word in ROWS]
DATE, FORMAT, RESET, VERSION = 7, 8, 9, 10  # rows
SAVED = [(1, 26), (2, 9), (3, 16), (4, 29), (5, 10), (6, 30)]  # row and the number of its setting
SAVE_SETTING, SETTING_WORD, LANGUAGE = 0x02002CB8, 0x02002CF4, 7
TURNED, CARD_READY = 0x0202F5FC, 0x02032A28
TURNS = {  # way the screen is turned: where the dot at x, y is in memory
    3: lambda x, y: (H - 1 - y) * W + W - 1 - x,
    4: lambda x, y: (W - 1 - x) * H + y,
    5: lambda x, y: x * H + H - 1 - y,
}


def go_round(camera, button, presses):
    """The screens and rows seen while pressing."""
    seen, rows = [camera.pixels()], [camera.row()]
    for _ in range(presses):
        camera.press(button)
        seen.append(camera.pixels())
        rows.append(camera.row())
    return seen, rows


def test_every_row_and_wrapping_both_ways(new):
    camera, count = settings(new), len(NAMES)
    assert camera.rows() == count
    down, rows = go_round(camera, NEXT, count)
    assert rows == [*range(count), 0]
    assert down[0] == down[-1]
    assert len(set(down)) == count
    up, rows = go_round(camera, PREVIOUS, count)
    assert rows == [0, *reversed(range(count))]
    assert up == down[::-1]


def test_holding_a_button_scrolls_the_settings(new):
    camera, one = settings(new), settings(new, row=1)
    camera.event(NEXT, 1)
    assert camera.row() == 1
    assert camera.pixels() == one.pixels()
    camera.event(NEXT, 2)  # letting go does nothing
    assert camera.row() == 1
    camera.event(PREVIOUS, 1)
    camera.event(PREVIOUS, 1)
    assert camera.row() == len(NAMES) - 1


def test_holding_a_button_scrolls_the_choices(new):
    camera = settings(new, row=1).press(OK)
    first = camera.row()
    camera.event(NEXT, 1)
    assert camera.row() == (first + 1) % camera.rows()
    camera.event(PREVIOUS, 1)
    assert camera.row() == first


@pytest.mark.parametrize('row', [0, 1, 2, 3, 4, 5, 6, FORMAT, RESET], ids=lambda row: NAMES[row])
def test_every_choice_can_be_reached_and_leaving_restores_the_list(new, row):
    camera = settings(new, row)
    before = camera.pixels()
    camera.press(OK)
    count, start = camera.rows(), camera.row()
    seen, rows = go_round(camera, NEXT, count)
    assert rows == [(start + i) % count for i in range(count + 1)]
    assert seen[0] == seen[-1]
    assert len(set(seen)) == count
    assert go_round(camera, PREVIOUS, count)[0][-1] == seen[0]
    assert camera.press(MENU).pixels() == before


@pytest.mark.parametrize(('row', 'setting'), SAVED, ids=[NAMES[row] for row, _ in SAVED])
def test_a_choice_is_saved_and_shown_on_return(new, row, setting):
    camera = settings(new)
    old = camera.call(SETTING_WORD, setting)
    camera.press_all(*[NEXT] * row, OK, NEXT, OK)
    assert (camera.row(), camera.rows()) == (row, len(NAMES))
    now = camera.call(SETTING_WORD, setting)
    assert now != old
    camera.press(OK)  # opens on the saved one
    choices = camera.get(camera.get(menu_lists.CHOICES, 4) + 16, 4)
    assert camera.get(choices + 8 * camera.row() + 4, 4) == now


def test_date_screens_open(new):
    camera = settings(new, DATE)
    before = camera.pixels()
    assert camera.press(OK).pixels() != before
    camera.press_all(NEXT, PREVIOUS, OK, OK)


@pytest.mark.parametrize('card', [True, False])
@pytest.mark.parametrize('row', [FORMAT, RESET])
def test_format_and_reset_can_be_cancelled(new, card, row):
    camera = settings(new, row, card=card).press(OK)
    assert camera.rows() == 2
    assert camera.row() in (0, 1)
    if camera.row() == 1:
        camera.press(NEXT)
    camera.press(OK)


def test_version_opens(new):
    settings(new, VERSION).press(OK)


def test_format_without_a_card_shows_its_messages(new):
    camera = settings(new, card=False)
    camera.stubs[CARD_READY] = lambda c, r: 0
    assert camera.press_all(*[NEXT] * FORMAT, OK, NEXT, OK).pixels()


@pytest.mark.parametrize('number', range(16))
def test_every_language_shows_its_words(new, number):
    camera = settings(new).press_all(OK, *[NEXT] * number, OK)
    word = camera.call(SETTING_WORD, LANGUAGE)
    seen, _ = go_round(camera, NEXT, len(NAMES) - 1)
    assert len(set(seen)) == len(NAMES)
    px = camera.pixels()
    assert any(px[y * W + x] not in (0, 1) for y in range(25, 41) for x in range(27, 90)), 'no words'
    assert any(px[y * W + x] == 1 for y in range(28, 38) for x in range(30, 80)), 'no words'
    camera.press_all(*[PREVIOUS] * 5, OK, NEXT, MENU)
    for screen in ('photo', 'video', 'playback'):
        other = Watched(new)
        other.call(SAVE_SETTING, LANGUAGE, word)
        other.start(screen)


@pytest.mark.parametrize('way', TURNS)
def test_a_turned_screen_shows_the_same_picture(new, way):
    """The screen may be turned in the real camera. Compare with the plain picture, dot by dot."""
    flat, turned = Watched(new), Watched(new)
    turned.stubs[TURNED] = lambda c, r: way

    def same():
        a, b = flat.pixels(), turned.pixels()
        return all(a[y * W + x] == b[TURNS[way](x, y)] for y in range(H) for x in range(W))

    for step in (
        lambda c: c.start('photo').press(NEXT),
        lambda c: c.open('settings', 0x020827B4).press(NEXT),
        lambda c: c.press(OK),
    ):
        step(flat)
        step(turned)
        assert same()


def test_lists_need_little_more_stack_than_before(new, old_look):
    """Our code runs deeper than the camera's own, but by less than 1 KB."""
    depths = [settings(image).press_all(NEXT, OK, NEXT).stack_used for image in (new, old_look)]
    assert depths[0] - depths[1] < 1024, depths


# ---- The places in the camera's program that are changed


@pytest.fixture(scope='module')
def almost(stock):
    """Everything but the last change."""
    return build.changed(stock, build.CHANGES[: build.CHANGES.index(new_look)])


@pytest.mark.parametrize('address', [new_look.OWNED[0][0], 0x0201B2C0, *sorted(new_look.hooks())], ids=hex)
def test_a_changed_old_byte_is_noticed(almost, address):
    odd = bytearray(almost)
    odd[address - BASE] ^= 1
    with pytest.raises(AssertionError):
        new_look.patch(bytes(odd))


def test_used_room_is_noticed(almost):
    odd = bytearray(almost)
    odd[new_look.free_room()[0] - BASE] = 1
    with pytest.raises(AssertionError, match='in use'):
        new_look.patch(bytes(odd))


def test_room_for_a_later_addition(new):
    assert new_look.free_room() == (0x0204A8B8, 0x0204AB50)
    start, end = fun_entry.room_left()  # Fun uses 640 bytes of it
    assert end - start == 24
    assert not any(new[start - BASE : end - BASE])


def test_letters_do_not_touch_the_start_and_end_pictures(old_look):
    odd = bytearray(old_look)
    odd[smooth_letters.ROOM[0][0]] ^= 1
    with pytest.raises(AssertionError, match='not the original'):
        smooth_letters.patch(bytes(odd))
