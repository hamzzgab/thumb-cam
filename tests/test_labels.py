"""Check the rounded labels of the photo, video and playback screens."""

import pytest

import filters as F
from labels import CLEAR
from simulator import NEXT, PREVIOUS, TICK, H, W
from watched import Watched

SHOW_RECORDING_TIME = 0x0200D4FC
OTHER = {'photo': 3, 'video': 2}  # the label at the other side
VISIBLE = 60  # of 255


def ink(camera, number, wider=0):
    """Lit dots in an item's box, after making it wider on the side its text could run out of."""
    item = camera.item(number)
    left, right, top, bottom = item['box']
    if wider and left < W // 2:
        camera.put(item['at'] + 2, min(right + wider, W - 1), 2)
    elif wider:
        camera.put(item['at'], max(left - wider, 0), 2)
    camera.paint()
    screen = camera.overlay().convert('RGB')
    columns = range(max(0, left - wider), min(W, right + wider + 1))
    return sum(max(screen.getpixel((x, y))) > VISIBLE for y in range(top, bottom + 1) for x in columns)


def is_whole(make, number):
    """A wider box must not show more ink. `make` starts a new camera."""
    return ink(make(), number) == ink(make(), number, wider=12)


@pytest.mark.parametrize('screen', list(OTHER))
@pytest.mark.parametrize('number', range(1, 9), ids=F.NAMES[1:])
def test_filter_name_is_whole_and_clear_of_the_other_label(new, screen, number):
    def make():
        return Watched(new).start(screen).press_all(*[NEXT] * number)

    camera = make()
    assert camera.words(F.LABEL) == F.NAMES[number]
    assert is_whole(make, F.LABEL)
    other = camera.item(OTHER[screen])
    assert other['shown']
    assert camera.item(F.LABEL)['box'][1] < other['box'][0]


@pytest.mark.parametrize('seconds', [0, 75, 35999])
def test_recording_time_is_whole(new, seconds):
    def make():
        camera = Watched(new).start('video')
        camera.call(SHOW_RECORDING_TIME, camera.window, seconds)
        return camera

    assert is_whole(make, 2)


@pytest.mark.parametrize('number', [11, 12])
def test_playback_name_and_count_are_whole(new, number):
    assert is_whole(lambda: Watched(new).start('playback'), number)


@pytest.mark.parametrize(('card', 'gb'), [(True, 58.0), (True, 0.0), (True, 999.0), (False, 0)])
def test_photo_labels_leave_the_middle_clear_and_no_trace(new, card, gb):
    camera = Watched(new, card=card, gb=gb).start('photo')
    px = camera.pixels()
    assert set(px[20 * W : 64 * W]) == {CLEAR}, 'something covers the middle'
    assert any(px[y * W + x] != CLEAR for y in range(65, 78) for x in range(108, 158))
    assert set(px[78 * W : H * W]) == {CLEAR}
    for _ in F.NAMES:
        camera.press(NEXT)
        camera.event(TICK)
    assert camera.pixels() == px, 'going through all filters leaves a trace'


def test_video_and_playback_draw_nowhere_else(new):
    """Watched stops on a write to an unexpected place."""
    Watched(new).start('video').press_all(NEXT, PREVIOUS)
    Watched(new).start('playback')
