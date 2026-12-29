"""The 'Screen Light' row, and how much of the time each level lights the screen."""

import random
import struct

import pytest

import build
import firmware
import fun_app
import new_look
import screen_light as S
from firmware import BASE
from fun_camera import FunCamera
from lit import OURS, STATE_WHEN_ON, WANTED, Lit, Ticking
from screen_light import DIM, FULL, MEDIUM, NIGHT, PLACE
from simulator import MENU, MODE, NEXT, OK, PREVIOUS, SETTINGS

LEVELS = [(FULL, 100), (MEDIUM, 50), (DIM, 15), (NIGHT, 8)]
USUAL = 0x02380000  # start of the stack
VIDEO_TIME_LEFT = 0x0200CA84


def camera_at(image, word=FULL, screen='photo', **options):
    camera = Lit(image, **options).start(screen).choose(word)
    camera.switch(1)
    return camera


def in_settings(image, word=FULL, **options):
    camera = camera_at(image, word, **options).open('settings', SETTINGS)
    return camera.press_all(*[NEXT] * PLACE)


# ---- The light


@pytest.mark.parametrize(('word', 'percent'), LEVELS)
@pytest.mark.parametrize('screen', ['photo', 'video', 'playback'])
def test_each_level_with_screen_off_and_wake(new, word, percent, screen):
    camera = Lit(new).start(screen).choose(word)
    for _ in range(3):
        assert camera.switch(1) == pytest.approx(percent, abs=0.1)
        assert camera.switch(0) == 0
        assert not camera.ticking
        assert camera.dark


@pytest.mark.parametrize('word', [MEDIUM, DIM, NIGHT])
def test_250_turns_a_second(new, word):
    phases = camera_at(new, word).watch(50)
    assert [lit for lit, _ in phases] == [True, False] * 50
    for (_, lit), (_, dark) in zip(phases[2::2], phases[3::2], strict=True):  # the first one is not cut yet
        assert 144_000_000 / 128 / (lit + dark) == pytest.approx(250)


def test_full_never_starts_the_timer(new):
    camera = Lit(new).start('photo')
    started = []
    camera.stubs[S.START_TIMER] = lambda c, r: started.append(1)
    camera.switch(1), camera.switch(0), camera.switch(1)
    assert not started
    assert not camera.ticking


@pytest.mark.parametrize('word', [0, 0x81000014, 0x8100002C, 0x81000031, 0x810000FF])
def test_a_missing_or_strange_saved_level_is_full(new, word):
    assert camera_at(new, word).brightness() == 100


def test_what_the_trial_version_saved_is_bright_enough(new):
    """Its Dim (30%) and Night (8%) become Medium and Dim here, which the owner could read."""
    for old, percent in ((0x8100002E, 50), (0x8100002F, 15)):
        assert camera_at(new, old).brightness() == pytest.approx(percent, abs=0.1)


@pytest.mark.parametrize('most', [30, 60, 600])
@pytest.mark.parametrize(('word', 'percent'), LEVELS[1:])
def test_late_interrupts_only_make_a_turn_longer(new, word, percent, most):
    """30 ticks are 0.027 ms; the owner saw no flicker with switches up to about 0.05 ms late."""
    camera = camera_at(new, word)
    camera.watch(1)
    phases = camera.watch(100, late=lambda: random.randrange(most))
    for lit, ticks in phases:
        wanted = S.TICKS * (percent if lit else 100 - percent) // 100
        assert 0 <= ticks - wanted < most + 1
    lit = [t for on, t in phases if on]
    assert abs(sum(lit) / len(lit) - S.TICKS * percent / 100) <= most / 2 + most / 5


def test_no_interrupt_at_all_leaves_the_light_on(new):
    camera = camera_at(new)
    camera.choose(NIGHT)
    camera.call(S.placed()[0]['again'])
    assert not camera.dark


def test_the_light_stays_on_while_a_computer_uses_the_card(new):
    camera = camera_at(new, NIGHT)
    camera.watch(1)
    camera.interrupt()
    assert camera.dark
    camera.put(S.MODE_NOW, S.COMPUTER, 4)
    for _ in range(5):
        camera.interrupt()
        assert not camera.dark
    camera.put(S.MODE_NOW, 4, 4)
    camera.interrupt()
    assert camera.brightness() == pytest.approx(8, abs=0.1)


def test_other_pins_timers_and_interrupts_are_left_alone(new):
    camera = Lit(new).start('photo').choose(NIGHT)
    camera.special |= {S.PINS: 0xFFFFFDFF, 0x8840: 0x2400, 0x9800: 9, 0x9810: 9, WANTED: 0xFFFFFFF7}
    camera.switch(1)
    assert camera.special[WANTED] == 0xFFFFFFFF
    assert camera.special[0x8840] == 0x400
    camera.switch(0)
    assert camera.special[S.PINS] == 0xFFFFFFFF
    assert camera.special[WANTED] == 0xFFFFFFF7
    assert (camera.special[0x9800], camera.special[0x9810]) == (9, 9)


CHANGES = [(a, on, b, to) for a, on in ((NIGHT, 1), (FULL, 1), (NIGHT, 0)) for b, to in LEVELS[::3]]


@pytest.mark.parametrize(
    ('before', 'on', 'after', 'percent'), [*CHANGES, (NIGHT, 1, DIM, 15), (NIGHT, 1, None, 0)]
)
def test_an_interrupt_at_any_moment_of_a_change_does_no_harm(new, before, on, after, percent):
    """Stop the camera's code after every single instruction and let the timer interrupt it there."""
    camera = camera_at(new, before)
    camera.switch(on)
    camera.choose(before if after is None else after)
    back, at = camera.remember(), 0
    while True:
        back()
        camera.inject = at
        camera.call(0x02014CDC, 0, 0x20000004, int(after is not None))
        done, camera.inject = camera.inject is not None, None
        assert camera.brightness() == pytest.approx(percent, abs=0.2), at
        assert camera.ticking == (percent not in (0, 100))
        if done:
            break
        at += 1
    assert at > 50


# ---- What an interrupt may touch


def test_the_interrupt_uses_only_registers_that_the_entry_saves(stock):
    """The entry is at 0x3cc in the start-up code, which nobody changes."""
    saved = set()
    for at in range(0x3CC, 0x428, 4):
        word = struct.unpack_from('<I', stock, at)[0]
        if word >> 26 == 0x35:
            saved.add(word >> 11 & 31)
    used = set()
    for (word,) in struct.iter_unpack('<I', S.assemble(S.placed()[0])['switch']):
        if word >> 26 in (0x06, 0x21, 0x25, 0x27, 0x29, 0x2A, 0x2D, 0x38):  # these change a register
            used.add(word >> 21 & 31)
    assert used == {4, 5, 6, 8}
    assert used <= saved
    assert struct.unpack_from('<4I', stock, 0x420)[:3] == (
        0xB5200020,
        0xD4014850,
        0xB5200040,
    )  # address and flags


def test_stack(new):
    camera = Lit(new).start('photo').choose(NIGHT)
    camera.low = USUAL
    camera.switch(1)
    assert camera.stack_used < 200
    camera.low = USUAL
    camera.interrupt()
    assert camera.stack_used < 64


# ---- The settings


def test_choosing_each_level_going_round_shows_and_saves_it(new):
    camera, seen, saves = in_settings(new), [], []
    save = camera.stubs[S.SAVE]
    camera.stubs[S.SAVE] = lambda c, r: saves.append(1) or save(c, r)
    for _ in range(5):
        camera.press_all(OK, NEXT, OK)
        seen.append((camera.saved(), round(camera.brightness())))
        assert camera.row() == PLACE
    assert seen == [*LEVELS[1:], *LEVELS[:2]]
    assert len(saves) == 5


def test_choices_wrap_backwards(new):
    camera = in_settings(new).press_all(OK, PREVIOUS, OK)
    assert (camera.saved(), round(camera.brightness())) == LEVELS[-1]


@pytest.mark.parametrize('button', [MENU, MODE])
def test_leaving_without_ok_changes_nothing(new, button):
    camera = in_settings(new, DIM).press_all(OK, NEXT, button)
    assert (camera.saved(), round(camera.brightness())) == (DIM, 15)


def test_the_list_opens_again_at_the_saved_level(new):
    assert in_settings(new, NIGHT).press(OK).row() == 3


def test_another_choice_keeps_the_level(new):
    camera = in_settings(new, DIM).press_all(PREVIOUS, OK, NEXT, OK)
    assert round(camera.brightness()) == 15


def test_a_choice_never_wakes_a_dark_screen(new):
    camera = camera_at(new, DIM)
    camera.switch(0)
    camera.call(S.placed()[0]['again'])
    assert camera.brightness() == 0


def test_reset_makes_the_screen_full_again(new):
    camera = in_settings(new, NIGHT)
    camera.stubs[VIDEO_TIME_LEFT] = lambda c, r: 0  # divides by the size of a real clip
    camera.press_all(*[NEXT] * 5, OK)
    camera.press(OK)
    if camera.saved() != FULL:
        camera.press_all(OK, NEXT, OK)
    assert (camera.saved(), camera.brightness()) == (FULL, 100)


def test_works_without_a_card(new):
    camera = in_settings(new, card=False).press_all(OK, NEXT, OK)
    assert round(camera.brightness()) == 50


def test_the_row_is_drawn_like_the_others(new):
    """Name, value, help line and icon, all in the smooth letters: compare with the row before it."""
    camera = in_settings(new, NIGHT)
    px = camera.pixels()
    dark = [y for y in range(25, 41) if any(px[160 * y + x] == 1 for x in range(27, 105))]
    value = [x for x in range(105, 152) if any(px[160 * y + x] == 1 for y in range(25, 41))]
    assert len(dark) >= 9
    assert value
    assert max(value) >= 148
    assert any(px[160 * y + x] not in (0, 1) for y in range(70, 80) for x in range(8, 90)), 'no help line'
    assert any(px[160 * y + x] == 1 for y in range(26, 40) for x in range(9, 23)), 'no icon'


# ---- Fun


@pytest.mark.parametrize(('word', 'percent'), LEVELS)
def test_opening_and_leaving_fun_keeps_the_level(new, word, percent):
    class LitFun(Ticking, FunCamera):
        pass

    file = fun_app.make(size=(32, 16), clip=9)[0]
    camera = LitFun(new, files={'FUN.BIN': bytearray(file)}).begin(2)
    camera.choose(word)
    assert round(camera.switch(1)) == percent
    for button in (MODE, NEXT, OK, MENU, MODE):
        camera.push(button)
        assert round(camera.brightness()) == percent
    assert camera.switch(0) == 0
    assert round(camera.switch(1)) == percent


# ---- The firmware


def test_nothing_else_moved(new):
    """The same firmware as without the light, but for our row, words, code and four calls."""
    plain = build.without(S)
    start, end, _ = new_look.MORE_OWNED[1]
    ours = {*range(start - BASE, end - BASE), *range(S.SPARE, S.SPARE_END), *range(S.MENU, S.MENU + 4)}
    ours |= {a - BASE + i for a in S.HOOKS for i in range(4)}
    changed = {i for i in range(len(new)) if new[i] != plain[i]}
    inside = {i for i in changed - ours if 0xB1B00 <= i < 0xB47CE}
    assert changed <= ours | inside
    assert all(plain[i] == 0 for i in inside if i < 0xB45B0), 'only empty places of the tables are filled in'


def test_the_camera_never_uses_this_setting_or_timer_itself(stock):
    """No code asks for setting 29 by number, and only unused wrappers name the fourth timer's routines."""
    asked, started = [], []
    for at in range(0x2400, 0x6D400, 4):
        word, *near = struct.unpack_from('<5I', stock, at)
        targets = [
            at + BASE + 4 + 4 * k + 4 * ((w & 0x3FFFFFF) - (w >> 25 & 1) * (1 << 26))
            for k, w in enumerate(near)
            if w >> 26 == 1
        ]
        if word == 0x9C600000 | S.SETTING:
            asked += [t for t in targets if t in (0x0200534C, 0x02002CF4, 0x02002CB8)]
        if word == 0x9C600000 | OURS:
            started += [t for t in targets if t == 0x02032BA4]
    assert asked == started == []


def test_old_bytes_are_checked(new, stock):
    with pytest.raises(AssertionError):
        S.patch(new)  # twice
    with pytest.raises(AssertionError):
        S.patch(stock)
    plain = bytearray(build.without(S))
    plain[0x02014D24 - BASE] ^= 1
    with pytest.raises(AssertionError, match='unexpected instruction'):
        S.patch(bytes(plain))


def test_undo_light_is_full_for_good(new):
    """What undo-light leaves: every level is full, and the row still opens."""
    plain, image = build.without(S), bytearray(new)
    for at in (0x17000, 0x13000):
        image[at : at + firmware.BLOCK] = plain[at : at + firmware.BLOCK]
        camera = Lit(bytes(image)).start('photo').choose(NIGHT)
        assert camera.switch(1) == 100
        assert camera.switch(0) == 0
        assert not camera.ticking
    camera = in_settings(bytes(image), NIGHT).press_all(OK, NEXT, OK)
    assert camera.brightness() == 100
    assert STATE_WHEN_ON not in camera.special.values()
