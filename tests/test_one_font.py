"""Every text a person can reach is in the smooth letters, and messages look right."""

import struct
from itertools import pairwise

import pytest

import messages
import screens as S
import smooth_icons
from labels import OLD_TEXT, PHOTO, PLAYBACK, VIDEO
from menu_texts import MESSAGES
from openrisc import Stuck
from simulator import MENU, NEXT, OK, PREVIOUS, TICK, H, W
from smooth_letters import ramps
from watched import Watched

SHOW, SET_TEXT = 0x0201E7B4, 0x0201E874
TIMER_ITEM = 17
MAIN_LOOP_TIME, SECONDS, LONGEST_CLIP = 0x0200E6D8, 0x0208D11C + 32, 0x0208D11C + 40
RECORDING, LAPSE, RECORDED, REACHES_SCREEN = 0x0200C84C, 0x02047208, 0x020467B0, 0x0204B7D4
SAVE_SETTING, LANGUAGE, KOREAN = 0x02002CB8, 7, 0x81000008
NO_MEMORY = 0x0206BB38  # 'memory malloc failed'
OTHER_SCRIPTS = (0x01, 0x02, 0x03, 0x08, 0x09, 0x0A)  # Chinese, Japanese, Korean, Thai, Hebrew
BUSY, STOP_PLAYING = 0x020441A0, 0x0200BAC8
FILES = 12
LOCKED = 0x02001104
AFTER_DELETING = (0x02020AE4, 0x02001310, 0x0200BC5C)
YELLOW = ramps()[1]['gold'][2]


class Smooth(Watched):
    """Stops when the camera's own letters are asked for."""

    def __init__(self, image, allowed=(), **options):
        super().__init__(image, **options)
        self.allowed = allowed
        self.stubs[OLD_TEXT] = self.old_letters

    def old_letters(self, c, r):
        if r[5] - 0x81000000 in self.allowed:
            return
        raise Stuck(f'old letters for {r[5]:#x}')

    def show(self, number, text):
        """Give an item a text and make it visible."""
        at = self.item(number)['at']
        self.call(SET_TEXT, at, self.string(text))
        self.call(SHOW, at, 1)
        self.paint()
        return self


def message(new, words, **options):
    return Smooth(new, **options).start('photo').open('message', words, 3)


def box(camera):
    """The yellow box: left, right, top, bottom."""
    px = camera.pixels()
    at = [(i % W, i // W) for i, v in enumerate(px) if v == YELLOW]
    xs, ys = [x for x, _ in at], [y for _, y in at]
    return min(xs), max(xs), min(ys), max(ys)


# ---- Everything


@pytest.mark.parametrize('card', [True, False])
@pytest.mark.parametrize('screen', ['photo', 'video', 'playback'])
def test_main_screens(new, screen, card):
    Smooth(new, card=card).start(screen).press_all(NEXT, NEXT, PREVIOUS, TICK)


def test_settings_and_all_choices(new):
    """Only the names of a few languages keep the camera's letters: the font has none for them."""
    camera = Smooth(new, allowed=OTHER_SCRIPTS).start('photo').press(MENU)
    for _ in range(camera.rows()):
        camera.press(OK)
        camera.press_all(*[NEXT] * (camera.rows() + 1), PREVIOUS, TICK, MENU, NEXT)


@pytest.mark.parametrize('window', ['date', 'delete', 'version', 'no files'])
def test_other_windows(new, window):
    Smooth(new).start('playback').open(window).press_all(NEXT, PREVIOUS, TICK)


# ---- Messages


@pytest.mark.parametrize('word', sorted(MESSAGES), ids=hex)
def test_a_message_is_whole_in_a_box_in_the_middle(new, word):
    camera = message(new, 0x81000000 | word)
    left, right, top, bottom = box(camera)
    assert (top, bottom) == (32, 47)
    assert left > 0 and right < W - 1
    assert abs(left - (W - 1 - right)) <= 1
    dark = set(ramps()[1]['dark'])
    inside = {camera.pixels()[y * W + x] for y in range(top + 1, bottom) for x in (left + 4, right - 4)}
    assert not inside & dark - {YELLOW}, 'the words touch the edge of their box'


@pytest.mark.parametrize('word', [0x5D, 0x5E, 0x5F])
def test_messages_about_formatting_hide_the_list(new, word):
    camera = Smooth(new).start('photo').press(MENU).open('message', 0x81000000 | word, 3)
    left, right, top, bottom = box(camera)
    px = camera.pixels()
    outside = {
        px[y * W + x] for y in range(H) for x in range(W) if not (top <= y <= bottom and left <= x <= right)
    }
    assert outside == {1}


def test_a_message_leaves_the_photo_screen_visible(new):
    plain, camera = Smooth(new).start('photo').pixels(), message(new, 0x8100005A)
    left, right, top, bottom = box(camera)
    changed = [i for i, (a, b) in enumerate(zip(plain, camera.pixels(), strict=True)) if a != b]
    assert all(left <= i % W <= right and top <= i // W <= bottom for i in changed)


def test_a_message_goes_away(new):
    camera = message(new, 0x8100005A)
    camera.press_all(*[TICK] * 5)
    assert camera.pixels() == Smooth(new).start('photo').pixels()


def test_a_text_from_memory_fits(new):
    left, right, _, _ = box(message(new, NO_MEMORY))
    assert 0 < left < right < W - 1


def test_the_longer_message_window(new):
    camera = Smooth(new).start('photo').open('prompt', 0x810000A8, 3)
    assert box(camera)[2:] == (32, 47)


@pytest.mark.parametrize('word', [0x5A, 0x5D, 0xA8])
def test_other_languages_keep_the_cameras_letters_on_the_yellow_box(new, word):
    camera, asked = Watched(new), []
    camera.call(SAVE_SETTING, LANGUAGE, KOREAN)
    camera.start('photo')
    first = camera.steps[OLD_TEXT]

    def noted(cpu, pc):
        asked.append(cpu.r[5])
        return first(cpu, pc)

    camera.steps[OLD_TEXT] = noted
    camera.open('message', 0x81000000 | word, 3)
    assert asked == [0x81000000 | word]
    left, right, top, bottom = box(camera)
    assert (left, right, top, bottom) == (5, 154, 32, 47)
    px = camera.pixels()
    assert any(
        px[y * W + x] == messages.DARK for y in range(top + 1, bottom) for x in range(left + 8, right - 8)
    )


# ---- Self-timer and the time while recording


@pytest.mark.parametrize('text', [str(n) for n in range(11)])
def test_self_timer_digits_are_whole(new, text):
    camera = Smooth(new).start('photo').show(TIMER_ITEM, text)
    left, right, top, bottom = camera.item(TIMER_ITEM)['box']
    plain, px = Smooth(new).start('photo').pixels(), camera.pixels()
    lit = [(i % W, i // W) for i in range(W * H) if px[i] != plain[i]]
    assert len(lit) > 100 * len(text)
    assert all(left <= x <= right and top <= y <= bottom for x, y in lit)


def test_the_next_digit_replaces_the_last(new):
    counting = Smooth(new).start('photo').show(TIMER_ITEM, '10').show(TIMER_ITEM, '9')
    assert counting.pixels() == Smooth(new).start('photo').show(TIMER_ITEM, '9').pixels()


@pytest.mark.parametrize(('seconds', 'text'), [(1, '0:01'), (75, '1:15'), (3599, '59:59')])
def test_the_time_while_recording_is_a_label(new, seconds, text):
    """The camera draws it past its window system, every second."""
    camera = Smooth(new).start('video')
    camera.stubs |= {RECORDING: lambda c, r: 1, LAPSE: lambda c, r: 0, REACHES_SCREEN: lambda c, r: 0}
    camera.stubs[RECORDED] = lambda c, r: seconds + 1
    camera.put(SECONDS, seconds, 4)
    camera.put(LONGEST_CLIP, 100000, 4)
    camera.call(MAIN_LOOP_TIME)
    left, right, top, bottom = camera.item(2)['box']
    px, red = camera.pixels(), ramps()[1]['red'][2]
    lit = [x for y in range(top, bottom + 1) for x in range(left, right + 1) if px[y * W + x] == red]
    assert lit and min(lit) > left and max(lit) < right
    ink = ramps()[1]['ink'][2]
    wide = sum(px[(top + 6) * W + x] != 249 for x in range(left, right + 1))
    assert wide == 8 + sum(3 if ch == ':' else 6 for ch in text)
    assert px[top * W + right - 5] == ink


# ---- Battery


@pytest.mark.parametrize('icon', smooth_icons.BATTERIES)
@pytest.mark.parametrize(('screen', 'item'), [('photo', 10), ('video', 10), ('playback', 9)])
def test_every_battery_picture_is_shown_whole(new, screen, item, icon):
    camera = Smooth(new).start(screen)
    at = camera.item(item)
    camera.call(SET_TEXT, at['at'], 0x80000000 | icon)
    camera.paint()
    left, right, top, _ = at['box']
    left = (left + right) // 2 - smooth_icons.WIDE // 2
    assert at['box'][0] <= left and left + smooth_icons.WIDE - 1 <= right
    right = left + smooth_icons.WIDE - 1
    px = camera.pixels()
    shown = b''.join(bytes(px[y * W + left : y * W + right + 1]) for y in range(top, top + smooth_icons.HIGH))
    assert shown == smooth_icons.pictures()[icon].replace(b'\0', b'\xf9')


@pytest.mark.parametrize('screen', [PHOTO, VIDEO, PLAYBACK])
def test_the_wider_battery_covers_no_other_icon(new, screen):
    rows = {
        n: struct.unpack_from('<4h', new, at + 6) for n, at in smooth_icons.layout_rows(new, screen).items()
    }
    moved = [rows[n] for n in smooth_icons.MOVES[screen]]
    others = [r for n, r in rows.items() if n in (0, 15)]
    spans = sorted((x, x + w) for x, _, w, _ in moved + others)
    assert all(a[1] <= b[0] for a, b in pairwise(spans))
    assert spans[-1][1] <= 320


# ---- Delete menu


def test_delete_menu_wraps_and_names_its_choices(new):
    camera = Smooth(new).start('playback').press(S.HELD_NEXT)
    seen = [camera.row()]
    for _ in range(3):
        seen.append(camera.press(NEXT).row())
    assert seen == [0, 1, 2, 0]
    assert camera.press(PREVIOUS).row() == 2


@pytest.mark.parametrize(('row', 'files'), [(0, [11]), (1, list(range(1, FILES + 1))), (2, [])])
def test_each_choice_still_does_what_it_says(new, row, files):
    """Asks whether a file is locked before deleting it: here every file is, so nothing goes further."""
    camera, asked = Smooth(new).start('playback').press(S.HELD_NEXT), []

    def locked(c, r):
        asked.append(r[4])
        return 1

    camera.stubs |= dict.fromkeys((STOP_PLAYING, BUSY, *AFTER_DELETING), lambda c, r: 0)
    camera.stubs[LOCKED] = locked
    camera.press_all(*[NEXT] * row, OK)
    assert asked == files
