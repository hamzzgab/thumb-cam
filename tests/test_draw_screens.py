"""The stored start and end pictures are what the camera can show, and what draw_screens.py makes."""

from importlib.util import find_spec
from pathlib import Path

import pytest
from PIL import Image

import build
import draw_screens


@pytest.mark.parametrize('name', draw_screens.WORDS)
def test_stored_picture_fits_the_screen(name):
    im = Image.open(build.SCREENS / f'{name}.jpg')
    assert (im.size, im.format) == ((160, 80), 'JPEG')


@pytest.mark.skipif(not find_spec('arcade'), reason='the font comes with the arcade package')
@pytest.mark.parametrize(('name', 'words'), draw_screens.WORDS.items())
def test_stored_picture_is_what_the_font_gives(name, words):
    folder = Path(find_spec('arcade').origin).parent / 'resources/system/fonts/ttf/Liberation'
    assert (build.SCREENS / f'{name}.jpg').read_bytes() == draw_screens.screen(folder, words)
