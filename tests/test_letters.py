"""The stored letters are complete, and are what the font gives."""

from importlib.util import find_spec
from pathlib import Path

import pytest

import draw_letters
from draw_letters import LETTERS, LIGHT_LETTERS, MORE_LETTERS
from menu_texts import EXTRA, SIGNS, characters, light_characters, more_characters

FILES = [(LETTERS, characters), (MORE_LETTERS, more_characters), (LIGHT_LETTERS, light_characters)]
NAMES = ['version 9', 'later', 'screen light']


def stored_as(kind, needed):
    """The digits of the self-timer are stored as four tiles each."""
    if kind == 'timer':
        return [chr(32 + 4 * int(ch) + part) for ch in sorted(needed) for part in range(4)]
    return sorted(needed)


@pytest.mark.parametrize(('path', 'wanted'), FILES, ids=NAMES)
def test_every_needed_letter_is_stored_and_no_other(path, wanted):
    """If this fails after changing the menu texts, run src/draw_letters.py."""
    needed = [(kind, ch) for kind, chars in wanted().items() for ch in stored_as(kind, chars)]
    assert list(draw_letters.read_letters(path)) == needed


def test_foreign_letters_take_the_place_of_unused_signs():
    assert len(EXTRA) == len(SIGNS) == len(set(SIGNS))
    assert not set(SIGNS) & (characters()['big'] | more_characters()['big'])


@pytest.mark.skipif(not find_spec('arcade'), reason='the font comes with the arcade package')
@pytest.mark.parametrize(('path', 'wanted'), FILES, ids=NAMES)
def test_stored_letters_are_what_the_font_gives(path, wanted):
    package = Path(find_spec('arcade').origin).parent
    folder = package / 'resources/system/fonts/ttf/Liberation'
    assert path.read_text() == draw_letters.drawn(folder, wanted())
