#!/usr/bin/env python3
"""Draw the large digits of video_stamp.py from the font file. Only needed to change them.

draw_stamp.py FOLDER_WITH_THE_FONT
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from draw_letters import BOLD

SIZE, BASE, TALL = 27, 20, 20
MIDDLE = 128  # a dot is set when at least half of it is covered


def drawn(folder):
    """The font as bytes: ten digits 16 dots wide, then '.', ' ' and ':' 8 dots wide."""
    font, out = ImageFont.truetype(str(folder / BOLD), SIZE), b''
    for ch in '0123456789. :':
        wide = 16 if ch.isdigit() else 8
        im = Image.new('L', (wide, TALL))
        ImageDraw.Draw(im).text((wide / 2, BASE), ch, font=font, fill=255, anchor='ms')
        out += im.point(lambda v: 255 * (v >= MIDDLE)).convert('1').tobytes()
    return out


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(drawn(Path(sys.argv[1])).hex())
