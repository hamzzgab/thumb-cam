#!/usr/bin/env python3
"""Letters, digits and icons for the Fun screens, stored in FUN.BIN. The same letters as the menus use.

  fun_letters.py FOLDER_WITH_THE_FONT     draw fun_letters.txt again: the characters letters.txt does not have

The colours are the menus' own (smooth_letters.ramps), so Fun changes nothing in the screen's colour table.
"""

import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import icons
from draw_letters import BOLD, letter, read_letters, shades, trim
from routine_code import RAMPS
from smooth_letters import LEFT, RIGHT, corner, packed, ramps

EXTRA = Path(__file__).with_name('fun_letters.txt')
HEAD = '# Letters only Fun uses, made by fun_letters.py from Liberation Sans 2.1.5 (see LICENSE-font).\n'
FIRST = 32  # first character of every set
PLAIN = [chr(n) for n in range(FIRST, 123) if chr(n) not in '[\\]^_`']
KINDS = {'BIG': 'big', 'SMALL': 'small', 'HELP': 'help'}
ENDS = {'BIG': 16, 'SMALL': 13}  # how tall the rounded ends of a box are
COUNT_SIZE, COUNT_BASE = 40, 30  # the digits of the countdown
EDGE, BATTERY = 8, 16  # the dark edges of the icons, and five battery pictures


# ---- Icons, drawn on a 16x16 grid


def booth(p):
    for x in (1, 9):
        for y in (1, 9):
            p.box(x, y, x + 6, y + 6)


def gif(p):
    p.box(4, 1, 15, 11, r=2)
    p.box(5, 2, 14, 10, r=1, f=0)
    p.box(1, 4, 12, 15, r=2, f=0)
    p.box(1, 5, 12, 15, r=2)
    p.poly((5, 7), (5, 13), (10, 10), f=0)


def boomerang(p):
    p.poly((0, 8), (5, 3), (5, 13))
    p.poly((16, 8), (11, 3), (11, 13))
    p.box(4, 7, 12, 9)


def time_lapse(p):
    p.disc(8, 8, 7.8)
    p.line((8, 3.6), (8, 8.6), (11, 8.6), f=0)


def hyper_lapse(p):
    p.poly((1, 3), (1, 13), (8, 8))
    p.poly((8, 3), (8, 13), (15, 8))


def surprise(p):
    p.box(1, 1, 15, 15, r=3)
    for x, y in ((5, 5), (11, 5), (8, 8), (5, 11), (11, 11)):
        p.disc(x, y, 1.5, 0)


def live(p):
    p.ring(8, 8, 7.8)
    p.ring(8, 8, 5, 1.4)
    p.disc(8, 8, 2)


ICONS = (booth, gif, boomerang, time_lapse, hyper_lapse, surprise, live)  # in the order of the list


def canvas():
    return Image.new('L', (16 * icons.S, 16 * icons.S))


def art(draw):
    """An icon 14 dots wide, and the same shape one dot wider all round for a dark edge."""
    big, small = canvas(), canvas()
    draw(icons.Pen(big))
    small.paste(big.resize((14 * icons.S, 14 * icons.S), Image.BOX), (icons.S, icons.S))
    wide = small.filter(ImageFilter.MaxFilter(2 * icons.S + 1))
    return [(shades(im.resize((16, 16), Image.BOX)), 0, 16) for im in (small, wide)]


def battery(level):
    big = canvas()
    p = icons.Pen(big)
    p.box(0, 0, 15, 8, r=2)
    p.box(1, 1, 14, 7, f=0)
    p.box(15, 2, 16, 6)
    if level:
        p.box(2, 2, 2 + round(11 * level / 4), 6)
    return trim(shades(big.resize((16, 16), Image.BOX)), 0, 0, 16)


def icon_set():
    out = {}
    for i, draw in enumerate(ICONS):
        out[chr(FIRST + i)], out[chr(FIRST + EDGE + i)] = art(draw)
    return out | {chr(FIRST + BATTERY + n): battery(n) for n in range(5)}


# ---- Letters


def count_digit(folder, ch):
    font = ImageFont.truetype(str(folder / BOLD), COUNT_SIZE)
    im = Image.new('L', (80, 80))
    ImageDraw.Draw(im).text((8, COUNT_BASE + 8), ch, font=font, fill=255, anchor='ls')
    return trim(shades(im), 8, 8, round(font.getlength(ch)))


def line(kind, ch, picture):
    px, top, advance = picture
    rows = '/'.join(''.join(map(str, row)) for row in px) or '-'
    return f'{kind} {ord(ch)} {top} {advance} {rows}\n'


def drawn(folder):
    """The contents of fun_letters.txt."""
    have = read_letters()
    out = [HEAD]
    for kind in KINDS.values():
        out += [line(kind, ch, letter(folder, kind, ch)) for ch in PLAIN if (kind, ch) not in have]
    return ''.join(out + [line('count', ch, count_digit(folder, ch)) for ch in '0123456789'])


def letter_set(kind):
    """The menus' own letters come first; EXTRA only adds what they lack."""
    every = read_letters(EXTRA) | read_letters()
    return {ch: picture for (k, ch), picture in every.items() if k == kind}


def blob(glyphs):
    """Records of 6 bytes (place of the dots, width, height, top, step), then the dots."""
    last = max(map(ord, glyphs))
    head, dots, seen = bytearray(6 * (last - FIRST + 1)), bytearray(), {}
    for ch, (px, top, step) in glyphs.items():
        data = packed(px)
        if data not in seen:
            seen[data] = len(head) + len(dots)
            dots += data
        wide = len(px[0]) if px else 0
        struct.pack_into('<H4B', head, 6 * (ord(ch) - FIRST), seen[data], wide, len(px), max(top, 0), step)
    return bytes(head + dots)


def sets():
    """Every set, as data for the card program."""
    out = {'ICONS': blob(icon_set()), 'COUNT': blob(letter_set('count'))}
    for name, kind in KINDS.items():
        glyphs = letter_set(kind)
        if name in ENDS:
            glyphs |= {LEFT: corner(ENDS[name], 0), RIGHT: corner(ENDS[name], 1)}
        out[name] = blob(glyphs)
    return out


def colour_ramps():
    """The menus' colours: for each, the places of its light, middle and full shade."""
    return {name.upper(): bytes(ramps()[1][name]) for name in RAMPS}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    EXTRA.write_text(drawn(Path(sys.argv[1])))
    print('Drawn:', EXTRA)
