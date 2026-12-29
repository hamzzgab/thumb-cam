#!/usr/bin/env python3
"""Filter looks for the picture sensor (SP0A39), and a preview of them on ordinary photos. Mac only.

Each look uses only settings the sensor has, rounded to values it can store:
  colour mix    3x3, page 2 a0-a8 and ac-b4 (one per kind of light), 128 = 1.0
  tone curve    22 points, page 1 6e-83
  strength      page 1 b3-ba, less in dim light
  one colour    page 1 47-49: 20 = black and white, 10 = a fixed tint
  filter_design.py OUTPUT.png PHOTO...    plain looks if named filter-options.png, else the fun ones

The preview is an estimate: the photos have already been through the camera's normal settings.
"""

import sys
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageDraw

import sensor_speed
from firmware import original
from page_font import page_font

EYE = np.eye(3)
BLACK_AND_WHITE, TINT, NEGATIVE = 0x20, 0x10, 0x04  # one-colour modes
LIGHT = (0.299, 0.587, 0.114)  # how bright red, green and blue look
# Brightness each tone point stands for. The usual spacing of these points: a guess.
POINTS = (0, 4, 8, 12, 16, 24, 32, 40, 48, *range(64, 257, 16))
DIAGONAL = [0, 4, 8]


def gain(r, g, b):
    return np.diag([r, g, b]).astype(float)


def curve(lo=0, hi=255, s=0.0):
    """lo and hi: darkest and brightest output; s: extra contrast."""
    x = np.arange(256) / 255
    y = x + s * (x * x * (3 - 2 * x) - x)
    return lo + y * (hi - lo)


TEAL = np.array([[1.24, -0.14, -0.10], [0, 0.84, 0.16], [-0.04, 0.32, 0.72]])
FLASH = np.array([[1.02, 0.06, -0.08], [-0.04, 1.16, -0.12], [-0.02, 0.22, 0.80]])
# name: (colour mix on top of normal, tone curve, colour strength, one-colour setting (mode, V, U) or None)
LOOKS = {
    'NORMAL': (EYE, curve(), 1, None),
    'VIVID': (EYE, curve(0, 255, 0.45), 1.45, None),
    'GOLD': (gain(1.16, 1.0, 0.70), curve(14, 250, 0.25), 1.12, None),
    'FADE': (gain(0.94, 1.0, 1.10), curve(52, 226, 0), 0.55, None),  # pale and cool
    'CINEMA': (TEAL, curve(6, 250, 0.4), 1.15, None),
    'FROST': (gain(0.84, 1.0, 1.24), curve(10, 252, 0.2), 0.85, None),
    'ROSE': (gain(1.14, 0.90, 1.06), curve(28, 246, 0.1), 0.92, None),
    'Y2K': (gain(0.93, 1.05, 1.10), curve(0, 255, 0.8), 1.25, None),
    'SUNSET': (gain(1.32, 0.92, 0.60), curve(18, 248, 0.3), 1.1, None),
    'MONO': (EYE, curve(8, 250, 0.2), 1, (0x20, 0x80, 0x80)),
    'NOIR': (EYE, curve(0, 255, 1.6), 1, (0x20, 0x80, 0x80)),
    'SEPIA': (EYE, curve(16, 246, 0.3), 1, (0x10, 0x98, 0x64)),  # plain brown
    'INSTANT': (gain(1.12, 1.0, 0.80), curve(10, 246, 0.8), 1.05, None),  # warm, strong contrast
    'DISPOSABLE': (FLASH, curve(26, 255, 1.1), 1.35, None),
}


def steps(*levels):
    """Flat bands of brightness, like a poster."""
    return np.array([levels[min(len(levels) - 1, i * len(levels) // 256)] for i in range(256)], float)


FUN = {
    'POP': (EYE, steps(0, 70, 165, 255), 1.45, None),
    'GAMEBOY': (EYE, steps(28, 88, 142, 196), 1, (0x10, 0x70, 0x50)),
    'VAPOR': (
        np.array([[1.2, -0.2, 0.15], [0, 0.7, 0.25], [0.15, 0.1, 1.05]]),
        curve(34, 255, 0.3),
        1.35,
        None,
    ),
    'ALIEN': (np.array([[0, 0.1, 0.9], [0.1, 0.9, 0], [0.95, 0.05, 0]]), curve(0, 255, 0.2), 1.2, None),
    'TOXIC': (np.array([[0.1, 0, 0.9], [0.95, 0.05, 0], [0, 0.95, 0.05]]), curve(0, 255, 0.3), 1.3, None),
    'NEGATIVE': (EYE, curve(), 1, (0x04, 0x80, 0x80)),
    'XRAY': (EYE, curve(0, 255, 0.6)[::-1], 1, (0x10, 0x74, 0x92)),
    'SOLAR': (EYE, 255 * np.sin(np.arange(256) / 255 * np.pi * 1.5) ** 2, 1.3, None),
}
LOOKS.update(FUN)


class Settings(NamedTuple):
    mix: list  # two 3x3 colour mixes, one per kind of light
    tone: list
    power: list  # colour strength
    one: tuple | None = None  # one-colour setting


def stock():
    """What the camera's own settings are."""
    regs = {(page, reg): v for _, page, reg, v in sensor_speed.settings(original())}

    def mix(first):
        raw = [regs[2, first + i] for i in range(9)]  # the diagonal is always positive
        signed = [v if i in DIAGONAL or v <= 127 else v - 256 for i, v in enumerate(raw)]
        return np.array(signed).reshape(3, 3)

    tone = [regs[1, 0x6E + i] for i in range(22)]
    return Settings([mix(0xA0), mix(0xAC)], tone, [regs[1, 0xB3 + i] for i in range(8)])


def values(name):
    """The numbers that would go into the sensor."""
    normal = stock()
    colour, tone, strength, one = LOOKS[name]
    low, high = np.full(9, -128), np.full(9, 127)
    low[DIAGONAL], high[DIAGONAL] = 0, 255
    mix = [np.clip(np.rint(colour @ m).reshape(9), low, high).astype(int).reshape(3, 3) for m in normal.mix]
    return Settings(
        mix,
        [int(np.clip(round(tone[v]), 0, 255)) for v in normal.tone],
        [min(255, round(v * strength)) for v in normal.power],
        one,
    )


def change_tones(a, normal, new, keep_whites):
    """Undo the normal tone curve, mix the colours, then apply the new curve."""
    light = np.interp(a, normal.tone, POINTS)
    light = np.clip(light @ (new.mix[0] @ np.linalg.inv(normal.mix[0])).T, 0, 256)
    out = np.interp(light, POINTS, new.tone)
    if keep_whites:  # brighter than the last point: carry on in a straight line
        top = normal.tone[-1]
        out = out + np.maximum(a - top, 0) * (255 - new.tone[-1]) / (255 - top)
    return out


def change_colours(out, normal, new):
    y = out @ LIGHT
    if not new.one:
        return y[..., None] + (out - y[..., None]) * (new.power[0] / normal.power[0])
    mode, red, blue = new.one
    if mode == NEGATIVE:
        return 255 - out
    cr, cb = (red - 128, blue - 128) if mode == TINT else (0, 0)
    return np.stack([y + 1.402 * cr, y - 0.714 * cr - 0.344 * cb, y + 1.772 * cb], -1)


def apply(name, im):
    im = im.convert('RGB')
    if name == 'NORMAL':
        return im
    normal, new = stock(), values(name)
    keep_whites = LOOKS[name][1][-1] > 250
    out = change_tones(np.asarray(im).astype(float), normal, new, keep_whites)
    out = change_colours(out, normal, new)
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))


def small(path):
    im = Image.open(path)
    im.draft('RGB', (900, 700))
    return im.convert('RGB').resize((400, 284), Image.LANCZOS)


def draw_sheet(names, photos):
    """Every look on every photo, two looks to a row."""
    font = page_font(26)
    cw, ch, cols = 404 * len(photos) - 4, 284, 2
    rows = -(-len(names) // cols)
    out = Image.new('RGB', (cols * (cw + 20) + 20, rows * (ch + 56) + 16), (18, 20, 24))
    d = ImageDraw.Draw(out)
    for i, name in enumerate(names):
        x, y = 20 + i % cols * (cw + 20), 12 + i // cols * (ch + 56)
        d.text((x, y), f'{i}  {name}' if i else name, font=font, fill=(255, 176, 32))
        for k, photo in enumerate(photos):
            out.paste(apply(name, photo), (x + k * 404, y + 36))
    return out


def main():
    target = sys.argv[1]
    plain = [n for n in LOOKS if n not in FUN]
    names = plain if target.endswith('filter-options.png') else ['NORMAL', *FUN]
    draw_sheet(names, [small(p) for p in sys.argv[2:]]).save(target)
    for name in names:
        new = values(name)
        print(name, *new[1:], new.mix[0].reshape(9).tolist())


if __name__ == '__main__':
    main()
