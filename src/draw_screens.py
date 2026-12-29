#!/usr/bin/env python3
"""Redraw the stored start and end pictures. Only needed after changing their words.

  draw_screens.py FOLDER_WITH_THE_FONT

The font is Liberation Sans (see LICENSE-font), like everywhere on the camera.
"""

import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from build import SCREENS
from draw_letters import BOLD

WORDS = {'end': 'bye', 'start': 'hi lol :)'}
SIZE, SHARPER = 34, 4  # drawn this many times larger, then reduced, for even edges


def screen(folder, text):
    """A black picture with white text, as the camera stores its start and end screens."""
    im = Image.new('RGB', (160 * SHARPER, 80 * SHARPER), 'black')
    font = ImageFont.truetype(str(folder / BOLD), SIZE * SHARPER)
    ImageDraw.Draw(im).text((80 * SHARPER, 40 * SHARPER), text, font=font, fill='white', anchor='mm')
    out = io.BytesIO()
    im.resize((160, 80), Image.LANCZOS).save(
        out, 'JPEG', quality=90, subsampling=2
    )  # 4:2:0 like the originals
    return out.getvalue()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for name, words in WORDS.items():
        (SCREENS / f'{name}.jpg').write_bytes(screen(Path(sys.argv[1]), words))
