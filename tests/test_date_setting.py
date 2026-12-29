"""The 'Date on Photos' row in the settings, and the camera's own switch behind it."""

import struct

import pytest

import date_setting
import screen_light
from date_setting import MENU, PLACE, ROW
from firmware import BASE
from simulator import MENU as MENU_BUTTON
from simulator import NEXT, OK, PREVIOUS
from watched import settings

READ_SWITCH, DATE_SWITCH = 0x0200534C, 16


def switch(camera):
    return camera.call(READ_SWITCH, DATE_SWITCH)


def rows(d):
    count, address = struct.unpack_from('<II', d, MENU)
    return [d[address - BASE + ROW * i :][:ROW] for i in range(count)]


def test_eleven_rows_wrapping_both_ways(new):
    camera, seen = settings(new), []
    for _ in range(12):
        seen.append(camera.row())
        camera.press(NEXT)
    assert seen == [*range(11), 0]
    assert settings(new).press(PREVIOUS).row() == 10


def test_every_other_row_is_exactly_as_before(new, version8):
    changed = rows(new)
    del changed[screen_light.PLACE], changed[PLACE]
    assert changed == rows(version8)


def test_the_switch_goes_off_and_on_again(new):
    camera = settings(new, PLACE)
    values = [switch(camera)]
    for _ in range(2):
        camera.press_all(OK, NEXT, OK)
        values.append(switch(camera))
        assert camera.row() == PLACE
    assert values == [1, 0, 1]


def test_leaving_without_ok_changes_nothing(new):
    assert switch(settings(new, PLACE).press_all(OK, NEXT, MENU_BUTTON)) == 1


def test_an_unexpected_list_is_refused(new):
    with pytest.raises(AssertionError, match='not the expected one'):
        date_setting.patch(new)
