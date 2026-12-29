"""The font for pictures on the README and other pages. Never used for what goes on the camera."""

from pathlib import Path

from PIL import ImageFont

HELVETICA = '/System/Library/Fonts/Helvetica.ttc'


def page_font(size, bold=True):
    if Path(HELVETICA).exists():
        return ImageFont.truetype(HELVETICA, size, index=1 if bold else 0)
    return ImageFont.load_default(size)
