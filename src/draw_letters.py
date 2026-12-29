#!/usr/bin/env python3
"""Draw letters.txt and more_letters.txt again from the font files. Only needed for a new character.

  more_letters.txt holds what came after version 9, and light_letters.txt what came after that, so that
  everything from before stays where it was.

  draw_letters.py FOLDER_WITH_THE_FONT

The font is Liberation Sans 2.1.5 (see LICENSE-font). The project only holds dot pictures made from it.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from menu_texts import characters, light_characters, more_characters

LETTERS, MORE_LETTERS, LIGHT_LETTERS = (
    Path(__file__).with_name(f'{name}.txt') for name in ('letters', 'more_letters', 'light_letters')
)
BOLD, REGULAR = 'Liberation_Sans_Bold.ttf', 'Liberation_Sans_Regular.ttf'
FONTS = {  # file, size, base line
    'big': (BOLD, 13, 13),
    'small': (BOLD, 10, 11),
    'help': (REGULAR, 9, 8),
    'battery': (BOLD, 8, 7),
}
TIMER_SIZE, TIMER_BASE, TILE_WIDE, TILE_HIGH = 38, 28, 11, 14  # big digits are stored as four tiles each
HEAD = """\
# Letters for the menus and labels, made by draw_letters.py from Liberation Sans 2.1.5 (see LICENSE-font).
# kind, character number, empty rows above, steps to the next letter, then rows of shades from 0 to 3
"""


def shades(im):
    """A grey picture as rows of 0..3."""
    w = im.width
    v = [round(p / 85) for p in im.convert('L').tobytes()]
    return [v[i : i + w] for i in range(0, len(v), w)]


def trim(px, left, top, advance):
    """Cut empty rows and columns. A faint shade left of the pen is dropped."""
    px = [r[left:] for r in px]
    rows = [y for y, r in enumerate(px) if any(r)]
    if not rows:
        return [], 0, advance
    wide = max(x for r in px for x, v in enumerate(r) if v) + 1
    return [r[:wide] for r in px[rows[0] : rows[-1] + 1]], rows[0] - top, advance


def letter(folder, kind, ch):
    name, size, base = FONTS[kind]
    font = ImageFont.truetype(str(folder / name), size)
    im = Image.new('L', (32, 32))
    ImageDraw.Draw(im).text((8, base + 4), ch, font=font, fill=255, anchor='ls')
    return trim(shades(im), 8, 4, round(font.getlength(ch)))


def tiles(folder, digit):
    """A digit of the self-timer in four parts, as (character, picture): two on top, two below."""
    font = ImageFont.truetype(str(folder / BOLD), TIMER_SIZE)
    im = Image.new('L', (2 * TILE_WIDE, 2 * TILE_HIGH))
    ImageDraw.Draw(im).text((0, TIMER_BASE), digit, font=font, fill=255, anchor='ls')
    right = round(font.getlength(digit)) - TILE_WIDE
    for part in range(4):
        x, y = part % 2 * TILE_WIDE, part // 2 * TILE_HIGH
        px = shades(im.crop((x, y, x + TILE_WIDE, y + TILE_HIGH)))
        yield chr(ord(' ') + 4 * int(digit) + part), trim(px, 0, 0, right if part % 2 else TILE_WIDE)


def letters(folder, kind, needed):
    for ch in sorted(needed):
        if kind == 'timer':
            yield from tiles(folder, ch)
        else:
            yield ch, letter(folder, kind, ch)


def drawn(folder, wanted):
    """The contents of a file with these characters."""
    lines = []
    for kind, needed in wanted.items():
        for ch, (px, top, advance) in letters(folder, kind, needed):
            rows = '/'.join(''.join(map(str, row)) for row in px) or '-'
            lines.append(f'{kind} {ord(ch)} {top} {advance} {rows}\n')
    return HEAD + ''.join(lines)


def read_letters(path=LETTERS):
    """{(kind, character): (rows of shades, empty rows above, steps to the next letter)}, in file order."""
    out = {}
    for line in path.read_text().splitlines():
        if line.startswith('#'):
            continue
        kind, number, top, advance, rows = line.split()
        px = [] if rows == '-' else [list(map(int, row)) for row in rows.split('/')]
        out[kind, chr(int(number))] = px, int(top), int(advance)
    return out


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    files = {LETTERS: characters(), MORE_LETTERS: more_characters(), LIGHT_LETTERS: light_characters()}
    for path, wanted in files.items():
        path.write_text(drawn(Path(sys.argv[1]), wanted))
        print('Drawn:', path)
