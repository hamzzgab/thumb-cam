#!/usr/bin/env python3
"""Count the real pictures per second and the brightness of clips. Reads only.  check_video.py CLIP..."""

import io
import sys
from pathlib import Path

from PIL import Image, ImageStat

from fix_video import read

SAMPLES = 12  # pictures whose brightness is measured, spread over the clip


def brightness(picture):
    im = Image.open(io.BytesIO(picture))
    im.draft('L', (480, 270))
    return ImageStat.Stat(im.convert('L')).mean[0]


def report(path):
    clip = read(path)
    real, seconds = clip.real, clip.seconds
    light = [brightness(v) for v in real[:: max(1, len(real) // SAMPLES)]]
    rate, mean = len(real) / seconds, sum(light) / len(light)
    return f'{path.name}: {seconds:.1f} s, {rate:.1f} real pictures a second, brightness {mean:.0f} of 255'


def main():
    for name in sys.argv[1:]:
        print(report(Path(name)))


if __name__ == '__main__':
    main()
