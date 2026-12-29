"""Run the original and the replacement free-space routine, as built, on the simulated processor."""

import random

import pytest

import date_setting
import date_stamp
import filters
import free_space as S
import fun_entry
import new_look
import screen_light
import screens
from firmware import BASE
from openrisc import MASK
from routine import Routine

FIND_ITEM, SET_TEXT = 0x02019FE0, 0x0201E874
PHOTOS_LEFT = 0x0208A208
WINDOW, FOUND, STACK = 0xABCD, 0x1234, 0x02090000
GB = 1 << 20  # the camera counts in KB
EDGES = (
    *(0, 1, GB // 10, GB - 1, GB, 10 * GB - 1, 10 * GB, 58 * GB, 61035156),
    *(100 * GB - 1, 100 * GB, 119 * GB + 5, 999 * GB, 2000 * GB, MASK),
)

OUR_ROOMS = (*new_look.OWNED, *new_look.MORE_OWNED, new_look.EVENT_ROOM)


def shown(image, kb, photos=0, card=4):
    """The text this routine puts on the photo screen."""
    around_card = random.getrandbits(8) | card << 8 | random.getrandbits(16) << 16
    words = {S.FREE_KB: kb, S.CARD - 1: around_card, PHOTOS_LEFT: photos, S.TEXT: 0, S.TEXT + 4: 0}
    cpu, log = Routine(image, words), []

    def find(c, r):
        log.append((r[3], r[4]))
        return FOUND

    def show(c, r):
        assert (r[3], r[4]) == (FOUND, S.TEXT)
        log.append(c.text(S.TEXT))

    cpu.start(S.START, {1: STACK, 3: WINDOW}, {FIND_ITEM: find, SET_TEXT: show})
    assert log[0] == (WINDOW, 3) and len(log) == 2
    for a, n in cpu.writes:
        in_text, in_stack = S.TEXT <= a <= S.TEXT + 8 - n, STACK - 12 <= a < STACK
        assert in_text or in_stack, 'wrote outside its own memory'
    return log[1]


def expected(kb):
    gb = kb >> 20
    return f'{min(gb, 999)}GB' if gb >= 100 else f'{gb}.{(kb & 0xFFFFF) * 10 >> 20}GB'


@pytest.fixture
def sizes():
    return [*EDGES, *(random.randrange(130 * GB) for _ in range(3000))]


@pytest.mark.parametrize('photos', [0, 7, 82345, 1234567])
def test_original_routine_gives_its_known_result(stock, photos):
    assert shown(stock, 0, photos) == f'{photos:07d}'


def test_replacement_shows_the_right_text(new, sizes):
    for kb in sizes:
        assert shown(new, kb) == expected(kb), kb


@pytest.mark.parametrize('card', range(1, 5))
def test_size_appears_with_a_card(new, card):
    assert shown(new, 58 * GB, card=card) == '58.0GB'


def test_no_card_appears_without_one(new, sizes):
    for kb in sizes:
        assert shown(new, kb, card=0) == 'NO CARD'


def test_program_changed_only_in_the_expected_places(stock, new):
    ours = {
        *range(S.START - BASE, S.TAIL - BASE),
        *range(filters.START - BASE, filters.END - BASE),
        *(a - BASE + i for a in (*filters.CODE, *new_look.hooks(), *date_stamp.CALLS) for i in range(4)),
        *range(fun_entry.MODE[0] - BASE, fun_entry.MODE[1] - BASE),  # the Mode button
        *range(filters.PHOTO + 4, filters.PHOTO + 8),  # where the photo layout is
        *range(date_setting.MENU, date_setting.MENU + 8),  # where the settings list is
        *(a - BASE + i for a in screens.WINDOWS for i in range(4)),  # where each window's button table is
        *(screens.PLAYBACK_PREVIOUS_ONLY_PRESSED - BASE + i for i in range(4)),
        *(a - BASE + i for a in screen_light.HOOKS for i in range(4)),
        *(i for start, end, _ in OUR_ROOMS for i in range(start - BASE, end - BASE)),
    }
    changed = {i for i in range(0x83000) if stock[i] != new[i]}
    assert changed
    assert changed <= ours
