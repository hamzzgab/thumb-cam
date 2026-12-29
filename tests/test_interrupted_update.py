"""If the update from the version before, or its undo, is cut off, every screen must still open and answer its
buttons, and the screen must be lit."""

import pytest

import firmware
import fun_app
import write as W
from fun_camera import FunCamera
from lit import Lit
from simulator import MENU, MODE, NEXT, OK, PREVIOUS, SETTINGS, TICK, Camera

BEFORE = 10  # the version this update is written over
HELD_NEXT = 0x21  # opens the delete menu in playback
STEPS = 19
NIGHT = 0x81000030


@pytest.fixture(scope='module')
def fun_file():
    return fun_app.make(size=(32, 16), clip=9)[0]


@pytest.fixture(scope='module')
def states(built):
    """The storage after each block of the update."""
    return steps(built, firmware.version(BEFORE), built[1], 'update')


@pytest.fixture(scope='module')
def undone(built):
    """The storage after each block of the undo."""
    return steps(built, built[1], firmware.version(BEFORE), 'undo-update')


def steps(built, old, wanted, choice):
    blocks = W.wanted_blocks(*built, [firmware.version(BEFORE)], choice)
    image, out = bytearray(old), []
    for at, data in blocks.items():
        if image[at : at + firmware.BLOCK] != data:
            image[at : at + firmware.BLOCK] = data
            out.append(bytes(image))
    assert out[-1] == wanted
    return out


def test_number_of_steps(states, undone):
    assert len(states) == len(undone) == STEPS


@pytest.mark.parametrize('step', range(STEPS))
@pytest.mark.parametrize('way', ['states', 'undone'])
def test_every_screen_works_after_each_step(request, fun_file, way, step):
    image = request.getfixturevalue(way)[step]

    def camera(screen='photo'):
        return Camera(image).start(screen)

    for screen in ('photo', 'video', 'playback'):
        assert camera(screen).press(NEXT).press(TICK).pixels()
    assert camera().press(MENU).press(NEXT).press(OK).press(NEXT).pixels()
    assert camera('playback').press(HELD_NEXT).press(NEXT).press(PREVIOUS).pixels()
    assert camera().open('date').press(NEXT).press(OK).pixels()
    for window, words in (('message', 0x8100005A), ('prompt', 0x810000A8)):
        assert camera().open(window, words, 3).pixels()
    fun = FunCamera(image, {'FUN.BIN': bytearray(fun_file)}).begin(2).push(MODE)
    assert fun.push(NEXT).push(OK).pixels()

    lit = Lit(image).start('photo').choose(NIGHT)
    assert round(lit.switch(1)) in (8, 100)
    assert lit.switch(0) == 0
    lit.switch(1)
    assert lit.open('settings', SETTINGS).press_all(*[NEXT] * 4, OK, NEXT, OK).brightness() > 0
