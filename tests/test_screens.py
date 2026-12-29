"""Press buttons on the simulated camera and check what its screens show."""

import pytest
from PIL import Image

import readme_pictures
from simulator import MENU, NEXT, OK, PREVIOUS, TICK, Camera

FILTER_NOW, PHOTO_SIZE_NOW = 0x0208D11C + 102, 0x02085E00 + 26 * 4
DATE, SPACE = 12, 3


def shown(camera, *numbers):
    return all((item := camera.item(n)) and item['shown'] for n in numbers)


def test_photo_shows_date_and_free_space(new):
    camera = Camera(new).start('photo')
    assert (camera.words(DATE), camera.words(SPACE)) == ('2026/12/28 18:30:05', '58.0GB')
    assert shown(camera, DATE, SPACE)


def test_the_clock_moves_on(new):
    camera = Camera(new).start('photo')
    camera.clock(2027, 1, 2, 3, 4, 5)
    camera.event(TICK)
    assert camera.words(DATE) == '2027/01/02 03:04:05'


def test_photo_without_a_card(new):
    assert Camera(new, card=False).start('photo').words(SPACE) == 'NO CARD'


def test_video_shows_recording_time_and_date(new):
    camera = Camera(new).start('video')
    assert camera.words(2)
    assert shown(camera, 2, 13)


def test_playback_shows_file_name_and_photo_size(new):
    camera = Camera(new).start('playback')
    assert (camera.words(11), camera.words(2)) == ('PHO00012.JPG', '8M')


def test_next_goes_through_all_settings_and_back_to_the_top(new):
    camera = Camera(new).start('photo').press(MENU)
    first = camera.pixels()
    seen = {first}
    while (now := camera.press(NEXT).pixels()) not in seen:
        seen.add(now)
        assert len(seen) < 30
    assert now == first
    assert len(seen) > 5


def test_choosing_another_photo_size_is_remembered(new):
    camera = Camera(new).start('photo')
    before = camera.get(PHOTO_SIZE_NOW, 4)
    camera.press(MENU).press(NEXT).press(OK).press(NEXT).press(OK)
    assert camera.get(PHOTO_SIZE_NOW, 4) != before


@pytest.mark.parametrize('screen', ['photo', 'video'])
def test_next_and_previous_both_wrap_around_the_filters(new, screen):
    camera = Camera(new).start(screen)
    count = 0
    while count == 0 or camera.get(FILTER_NOW, 1) != 0:
        camera.sensor.clear()
        camera.press(NEXT)
        count += 1
        assert camera.sensor
        assert count < 30
    camera.press(PREVIOUS)
    assert camera.get(FILTER_NOW, 1) == count - 1


def test_readme_pictures_show_what_is_on_the_camera(written):
    """If this fails after a new version was written, run src/readme_pictures.py."""
    for name, im in readme_pictures.tour(written[-1]).items():
        saved = Image.open(readme_pictures.DOCS / f'{name}.png').convert('RGB')
        assert saved.tobytes() == im.tobytes(), f'{name}.png is out of date'


def test_readme_pictures_can_be_redrawn(tmp_path):
    readme_pictures.redraw(tmp_path / 'screens')
    redrawn = {p.name for p in (tmp_path / 'screens').iterdir()}
    assert redrawn == {p.name for p in readme_pictures.DOCS.glob('*.png')}
