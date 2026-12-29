"""Run the new filter code and check every setting it sends, the names, and the matching screens.

Tests with `old_look` check the build just before the new lists and labels; test_labels.py checks those.
"""

import struct
from itertools import combinations

import pytest

import filters as F
import fonts
import sensor_speed
from simulator import LENS_CHIP, LENS_FACTS, NEXT, PREVIOUS, Camera, W

PAGE = 0xFD
SENT = {(1, r) for r in F.TONE} | {(2, r) for r in F.MIX}
VALUES = [bytes.fromhex(v) for v in F.VALUES]
BAR_ROWS = range(66, 80)
BAR_TEXTS = {'photo': (12, 3), 'video': (13, 2), 'playback': (11, 2, 12)}
ICONS = {'photo': (0, 8, 15, 7, 10), 'video': (0, 8, 6, 10), 'playback': (0, 7, 9)}
SAME_PLACE = {
    'video': ((8, 8), (10, 10)),
    'playback': ((7, 8), (9, 10)),
}  # card and battery: (here, on photo)
SHOW_RECORDING_TIME = 0x0200D4FC
RECORDING_TIME, PHOTO_COUNT = 2, 12

every_camera_screen = pytest.mark.parametrize('screen', ['photo', 'video'])
every_screen = pytest.mark.parametrize('screen', list(BAR_TEXTS))


def start(image, screen, presses=0):
    camera = Camera(image).start(screen)
    for _ in range(presses):
        camera.press(NEXT)
    return camera


def registers(sent):
    """What the lens chip holds after these settings, and the page left chosen."""
    page, out = None, {}
    for register, value in sent:
        if register == PAGE:
            page = value
        else:
            out[page, register] = value
    return out, page


def sent_values(camera):
    return bytes(v for r, v in camera.sensor if r != PAGE)


def name_shown(camera):
    return camera.words(F.LABEL) if camera.item(F.LABEL)['shown'] else 'NORMAL'


def lit(camera, number, colour):
    """Dots lit in an item's box, and how many its complete text has."""
    left, right, top, bottom = camera.item(number)['box']
    px = camera.pixels()
    here = sum(px[y * W + x] == colour for y in range(top, bottom + 1) for x in range(left, right + 1))
    return here, fonts.text_dots(camera.image, camera.words(number))


def test_the_lens_chip_is_the_type_the_code_is_for(stock):
    entry = struct.unpack_from('<I', stock, sensor_speed.LIST)[0] + sensor_speed.LIST
    assert stock[entry + 64] == LENS_CHIP


def test_eight_filters_and_normal_with_51_numbers_each():
    assert [len(v) for v in VALUES] == [51] * 9
    assert len(F.NAMES) == 9


@every_camera_screen
def test_starts_on_normal_with_no_name(new, screen):
    assert not start(new, screen).item(F.LABEL)['shown']


@every_camera_screen
def test_next_sends_the_right_numbers_and_shows_the_name(new, screen):
    camera = start(new, screen)
    at_start = {(page, reg): v for _, page, reg, v in sensor_speed.settings(new)}
    lens = dict(at_start)
    for i in (*range(1, 9), 0):
        camera.sensor.clear()
        camera.press(NEXT)
        changed, page = registers(camera.sensor)
        assert set(changed) == SENT and page == 1, 'sent something unexpected'
        assert sent_values(camera) == VALUES[i]
        assert name_shown(camera) == F.NAMES[i]
        lens |= changed
    assert all(lens[k] == at_start.get(k, 0) for k in lens), 'Normal does not undo every filter'


@every_camera_screen
def test_previous_from_normal_goes_to_the_last_one(new, screen):
    assert start(new, screen).press(PREVIOUS).words(F.LABEL) == F.NAMES[-1]


@every_camera_screen
def test_holding_a_button_changes_nothing_more(new, screen):
    camera = start(new, screen, presses=1)
    old = camera.pixels()
    camera.sensor.clear()
    camera.event(NEXT, 1)
    assert not camera.sensor
    assert camera.pixels() == old


def test_an_impossible_filter_number_gives_normal(new):
    camera = start(new, 'photo')
    camera.sensor.clear()
    camera.call(F.START, 200)
    assert sent_values(camera) == VALUES[0]


@pytest.mark.parametrize('saved', [9, 10, 255])
@pytest.mark.parametrize(('button', 'chosen'), [(NEXT, 1), (PREVIOUS, 8)])
def test_a_number_saved_by_version_8_that_no_longer_exists_counts_as_normal(new, saved, button, chosen):
    camera = Camera(new)
    camera.put(F.MODE, saved, 1)
    camera.start('photo')
    assert not camera.item(F.LABEL)['shown']
    camera.press(button)
    assert camera.get(F.MODE, 1) == chosen


def test_another_lens_chip_is_sent_nothing(new):
    camera = start(new, 'photo')
    camera.put(camera.get(LENS_FACTS, 4) + 64, 0x36, 1)
    camera.sensor.clear()
    camera.call(F.START, 1)
    assert not camera.sensor


@every_screen
def test_black_bar_has_no_holes_and_all_its_texts(old_look, screen):
    camera = start(old_look, screen)
    px = camera.pixels()
    assert {px[y * W + x] for y in BAR_ROWS for x in range(W)} <= {F.BLACK, F.GREY, F.ORANGE}
    assert all(camera.item(i)['shown'] and camera.words(i) for i in BAR_TEXTS[screen])


@every_screen
def test_icons_and_filter_name_do_not_overlap(old_look, screen):
    camera = start(old_look, screen)
    items = ICONS[screen] if screen == 'playback' else (*ICONS[screen], F.LABEL)
    boxes = [camera.item(i)['box'] for i in items]
    for p, q in combinations(boxes, 2):
        assert p[1] < q[0] or q[1] < p[0] or p[3] < q[2] or q[3] < p[2]


@pytest.mark.parametrize('screen', list(SAME_PLACE))
def test_card_and_battery_sit_where_the_photo_screen_has_them(old_look, screen):
    camera, photo = start(old_look, screen), start(old_look, 'photo')
    for here, there in SAME_PLACE[screen]:
        assert camera.item(here)['box'] == photo.item(there)['box']


@pytest.mark.parametrize(('seconds', 'text'), [(0, '0:00:00'), (75, '0:01:15'), (35999, '9:59:59')])
def test_recording_time_is_complete(old_look, seconds, text):
    camera = start(old_look, 'video')
    camera.call(SHOW_RECORDING_TIME, camera.window, seconds)
    camera.paint()
    assert camera.words(RECORDING_TIME) == text
    drawn, complete = lit(camera, RECORDING_TIME, F.ORANGE)
    assert drawn == complete


def test_photo_count_is_not_cut_off_in_playback(old_look):
    drawn, complete = lit(start(old_look, 'playback'), PHOTO_COUNT, F.GREY)
    assert drawn == complete


@pytest.mark.parametrize('number', range(1, 9), ids=F.NAMES[1:])
def test_filter_name_is_not_cut_off(old_look, number):
    drawn, complete = lit(start(old_look, 'photo', presses=number), F.LABEL, F.ORANGE)
    assert drawn == complete


def test_photo_screen_without_a_filter_looks_exactly_as_before(old_look, version8):
    assert start(old_look, 'photo').pixels() == start(version8, 'photo').pixels()
