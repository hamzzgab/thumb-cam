#!/usr/bin/env python3
"""Flat replacement menu icons, same sizes and slots as the camera's own. Mac only."""

import math
import struct

from PIL import Image, ImageDraw

from firmware import VERSIONS, changed_blocks, colours, rgb565, slot

S = 8  # draw large, then reduce to crisp pixels
FILLED = 118  # of 255: how much of a dot must be covered to light it
CLEAR, BLACK, WHITE, RED = 0, 1, 3, 5  # colours the camera already has
ACCENT, DARK, GREEN, GREY = 30, 31, 32, 33  # added in unused places of the colour list
NEW_COLOURS = {ACCENT: (255, 176, 32), DARK: (32, 36, 44), GREEN: (64, 208, 112), GREY: (176, 180, 188)}
COUNT = 54
FONT = {
    '0': '01110 10001 10001 10001 10001 10001 01110',
    '1': '00100 01100 00100 00100 00100 00100 01110',
    '2': '01110 10001 00001 00110 01000 10000 11111',
    '3': '11110 00001 00001 01110 00001 00001 11110',
    '4': '00010 00110 01010 10010 11111 00010 00010',
    '5': '11111 10000 11110 00001 00001 10001 01110',
    '6': '01110 10000 11110 10001 10001 10001 01110',
    '7': '11111 00001 00010 00100 00100 01000 01000',
    '8': '01110 10001 10001 01110 10001 10001 01110',
    'P': '11110 10001 10001 11110 10000 10000 10000',
    'V': '10001 10001 10001 10001 01010 01010 00100',
    'G': '01110 10001 10000 10111 10001 10001 01110',
    'A': '01110 10001 10001 11111 10001 10001 10001',
    'O': '01110 10001 10001 10001 10001 10001 01110',
    'K': '10001 10010 10100 11000 10100 10010 10001',
    'H': '101 101 111 101 101',
    'D': '110 101 101 101 110',
    'S': '01111 10000 10000 01110 00001 00001 11110',
    'a': '010 101 111 101 101',
    'x': '101 101 010 101 101',
}
TINY = {
    '0': '111 101 101 101 111',
    '1': '010 110 010 010 111',
    '2': '111 001 111 100 111',
    '5': '111 100 111 001 111',
    '7': '111 001 010 010 010',
    '%': '101 001 010 100 101',
}


class Icon:
    """One icon as a list of colour numbers."""

    def __init__(self, w, h):
        self.w, self.h, self.px = w, h, [CLEAR] * (w * h)

    def shape(self, colour, *parts):
        """Colour what the parts draw together. Each part is a function that gets a Pen."""
        im = Image.new('L', (self.w * S, self.h * S))
        for part in parts:
            part(Pen(im))
        for i, covered in enumerate(im.resize((self.w, self.h), Image.BOX).tobytes()):
            if covered >= FILLED:
                self.px[i] = colour
        return self

    def text(self, s, x, y, colour, font=FONT):
        for ch in s:
            rows = font[ch].split()
            for r, row in enumerate(rows):
                for c, bit in enumerate(row):
                    if bit == '1':
                        self.px[(y + r) * self.w + x + c] = colour
            x += len(rows[0]) + 1
        return self

    def neighbours(self, i):
        x, y = i % self.w, i // self.w
        for b in range(max(0, y - 1), min(self.h, y + 2)):
            for a in range(max(0, x - 1), min(self.w, x + 2)):
                yield b * self.w + a

    def outline(self):
        """Keep white icons readable over a bright picture."""
        old = self.px[:]
        for i, colour in enumerate(old):
            if colour == CLEAR and any(old[k] not in (CLEAR, BLACK) for k in self.neighbours(i)):
                self.px[i] = BLACK
        return self


class Pen:
    """Draws in icon dots on a picture S times larger."""

    def __init__(self, im):
        self.d = ImageDraw.Draw(im)

    def disc(self, x, y, r, f=255):
        self.d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S - 1, (y + r) * S - 1], fill=f)

    def ring(self, x, y, r, w=1.5):
        self.disc(x, y, r)
        self.disc(x, y, r - w, 0)

    def box(self, x0, y0, x1, y1, r=0, f=255):
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S - 1, y1 * S - 1], r * S, fill=f)

    def frame(self, x0, y0, x1, y1, r=2, w=1):
        self.box(x0, y0, x1, y1, r)
        self.box(x0 + w, y0 + w, x1 - w, y1 - w, max(0, r - w), 0)

    def poly(self, *p, f=255):
        self.d.polygon([(x * S, y * S) for x, y in p], fill=f)

    def line(self, *p, w=1.6, f=255):
        self.d.line([(x * S, y * S) for x, y in p], fill=f, width=round(w * S), joint='curve')
        for x, y in (p[0], p[-1]):
            self.disc(x, y, w / 2, f)

    def arc(self, x, y, r, a, b, w=1.6):
        box = [(x - r) * S, (y - r) * S, (x + r) * S - 1, (y + r) * S - 1]
        self.d.arc(box, a, b, fill=255, width=round(w * S))


# ---- Parts: each returns a function for Icon.shape


def bolt(x, y, k):
    points = ((6, 0), (0, 8), (4, 8), (2, 14), (9, 5), (5, 5), (7, 0))
    return lambda p: p.poly(*[(x + a * k, y + b * k) for a, b in points])


def boxes(*several):
    def draw_boxes(p):
        for box in several:
            p.box(*box)

    return draw_boxes


def ring(x, y, r, w=1.5):
    return lambda p: p.ring(x, y, r, w)


def disc(x, y, r):
    return lambda p: p.disc(x, y, r)


def poly(*points):
    return lambda p: p.poly(*points)


def line(*points, w=1.6):
    return lambda p: p.line(*points, w=w)


# ---- Icons: each gets an empty Icon of the right size


def nothing(i):
    pass


def flash_big(i):
    i.shape(WHITE, bolt(1, 2, 1.55)).outline()


def sun(i):
    def rays(p):
        for k in range(8):
            across, down = math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)
            p.line((8 + 5.4 * across, 8 + 5.4 * down), (8 + 6.6 * across, 8 + 6.6 * down), w=1.4)

    i.shape(WHITE, disc(8, 8, 3), rays)


def clock(i):
    i.shape(WHITE, ring(8, 8, 7), line((8, 4.5), (8, 8.5), (11, 8.5), w=1.3))


def reset(i):
    i.shape(WHITE, lambda p: p.arc(8.5, 8.5, 6.5, -140, 150, 1.5), poly((1, 1), (1, 7), (7, 7)))


def card(i):
    i.shape(WHITE, poly((6, 1), (13, 1), (13, 15), (3, 15), (3, 4)))
    i.shape(CLEAR, boxes(*[(x, 3, x + 1, 6) for x in (6, 8, 10)]))


def card_problem(i):
    card(i)
    i.shape(CLEAR, disc(12, 12, 4))
    i.shape(RED, line((10, 10), (14, 14)), line((14, 10), (10, 14)))


def photo(i):
    hills = poly((3, 12), (7, 8), (9, 10), (11, 7), (13, 10), (13, 12))
    i.shape(WHITE, lambda p: p.frame(1, 2, 15, 14, 2), disc(5, 6, 1.2), hills)


def globe(i):
    def middle(p):
        p.d.ellipse([4.5 * S, S, 11.5 * S, 15 * S], outline=255, width=S)

    i.shape(WHITE, ring(8, 8, 7, 1.2), boxes((1.5, 7.5, 14.5, 8.5)), middle)


def pause(i):
    i.shape(WHITE, boxes((6, 4, 10, 20, 1.5), (14, 4, 18, 20, 1.5))).outline()


def play(i):
    i.shape(WHITE, poly((6, 3), (6, 21), (20, 12))).outline()


def play_small(i):
    i.shape(WHITE, poly((4, 3), (4, 13), (13, 8))).outline()


def play_disc(i):
    i.shape(WHITE, disc(12, 12, 11), lambda p: p.poly((9, 6.5), (9, 17.5), (18, 12), f=0))


def power(i):
    i.shape(WHITE, lambda p: p.arc(8, 8.5, 6.5, -55, 235), boxes((7, 1, 9, 8, 1)))


def video_size(i):
    i.shape(WHITE, lambda p: p.frame(0, 3, 16, 13, 2)).text('HD', 4, 6, WHITE)


def screen_off(i):
    half = [3 * S, 3 * S, 13 * S, 13 * S]
    i.shape(WHITE, ring(8, 8, 7), lambda p: p.d.pieslice(half, 90, 270, fill=255))


def about(i):
    i.shape(WHITE, ring(8, 8, 7), boxes((7, 7, 9, 12), (7, 4, 9, 6)))


def battery(fill, label, colour=WHITE):
    def drawing(i):
        i.shape(colour, lambda p: p.frame(0, 0, 15, 8, 1), boxes((15, 2, 16, 6), (2, 2, 2 + fill, 6)))
        i.text(label, (16 - 4 * len(label) + 1) // 2, 10, colour, TINY)

    return drawing


def charging(i):
    i.shape(GREEN, boxes((1, 4, 14, 12, 2), (14, 6, 15, 10)))
    i.shape(BLACK, poly((8.5, 4.5), (4.5, 8.7), (7.3, 8.7), (6.5, 11.5), (10.7, 7.3), (7.9, 7.3)))


def flash_auto(i):
    i.shape(DARK, disc(8, 8, 7.5)).shape(ACCENT, bolt(2, 2.5, 0.8)).text('a', 10, 8, WHITE)


def flash_on(i):
    i.shape(DARK, disc(8, 8, 7.5)).shape(ACCENT, bolt(4, 2.5, 0.8))


def chevron(*points):
    return lambda i: i.shape(WHITE, line(*points, w=3.4)).outline()


def ok_and_play(i):
    i.shape(DARK, boxes((2, 4, 54, 24, 4))).text('OK', 9, 11, WHITE)
    i.shape(ACCENT, poly((27, 9), (27, 19), (35, 14)), boxes((39, 9, 42, 19), (44, 9, 47, 19)))


def badge(i, label):
    """A number on an accent tab, bottom right."""
    wide = len(label) * 6 + 3
    i.shape(ACCENT, boxes((i.w - wide - 1, i.h - 12, i.w - 1, i.h - 1, 2)))
    i.text(label, i.w - wide + 1, i.h - 10, BLACK)


def burst(label=''):
    """A stack of three frames."""

    def stack(p):
        x, y = 3, 5
        p.frame(x + 6, y + 6, x + 24, y + 19, 2, 2)
        p.box(x + 2, y + 2, x + 21, y + 16, 2, 0)
        p.frame(x + 3, y + 3, x + 21, y + 16, 2, 2)
        p.box(x - 1, y - 1, x + 18, y + 13, 2, 0)
        p.frame(x, y, x + 18, y + 13, 2, 2)

    def drawing(i):
        i.shape(WHITE, stack).outline()
        if label:
            badge(i, label)

    return drawing


def focus(colour, length=14):
    """Four corner marks, two dots thick."""

    def corner(i, x, y, dx, dy):
        for k in range(length):
            for t in (0, 1):
                if k + t:
                    i.px[(y + dy * t) * i.w + x + dx * k] = colour
                    i.px[(y + dy * k) * i.w + x + dx * t] = colour

    def drawing(i):
        for x, dx in ((0, 1), (i.w - 1, -1)):
            for y, dy in ((0, 1), (i.h - 1, -1)):
                corner(i, x, y, dx, dy)

    return drawing


def timer(label):
    def drawing(i):
        c = i.w / 2 - 1
        r = c - 2
        hand, knob = line((c, c + 1), (c, c - r + 5)), boxes((c - 2, c - r - 1.5, c + 2, c - r + 0.5))
        i.shape(WHITE, ring(c, c + 1, r, 2), hand, knob).outline()
        badge(i, label)

    return drawing


def bin_(i):
    def slots(p):
        p.box(9, 11, 10.5, 19, f=0)
        p.box(13.5, 11, 15, 19, f=0)

    i.shape(WHITE, boxes((3, 6, 21, 8, 1), (9, 3, 15, 6, 1), (5, 9, 19, 21, 2)), slots)


def video(i):
    i.shape(WHITE, boxes((0, 3, 10, 13, 2)), poly((11, 7), (15, 4), (15, 12), (11, 9)))


def pill(label, x0, y0, x1, y1):
    def drawing(i):
        i.shape(DARK, boxes((x0, y0, x1, y1, 4)))
        i.text(label, x0 + (x1 - x0 - 6 * len(label) + 1) // 2, y0 + (y1 - y0 - 7) // 2, WHITE)

    return drawing


def record(i):
    i.shape(RED, disc(16, 16, 7))
    i.shape(WHITE, ring(16, 16, 10, 1.6))


def microphone(i):
    def cup(p):
        p.arc(8, 7, 5, 0, 180, 1.3)

    i.shape(WHITE, boxes((6, 1, 10, 9, 2)), cup, boxes((7.3, 12, 8.7, 14), (5, 14, 11, 15)))


# Icon number: how to draw it. 20 (flash off) and 45 (card fine) say nothing worth showing.
DRAWINGS = {
    0: flash_big,
    1: sun,
    2: clock,
    3: reset,
    4: card,
    5: photo,
    6: globe,
    7: pause,
    8: play,
    9: power,
    10: video_size,
    11: screen_off,
    12: about,
    13: battery(1, '5%', RED),
    14: battery(3, '25%'),
    15: battery(6, '50%'),
    16: battery(8, '75%'),
    17: battery(11, '100%'),
    18: charging,
    19: flash_auto,
    20: nothing,
    21: flash_on,
    22: chevron((19, 7), (11, 16), (19, 25)),
    23: nothing,
    24: ok_and_play,
    25: photo,
    26: burst(),
    27: burst('5'),
    28: focus(WHITE),
    29: focus(ACCENT),
    30: timer('10'),
    31: timer('3'),
    32: timer('5'),
    33: burst('5S'),
    34: play_disc,
    35: play_small,
    36: bin_,
    37: video,
    38: pill('1080P', 1, 4, 39, 20),
    39: pill('1440P', 1, 4, 39, 20),
    40: pill('2160P', 1, 4, 39, 20),
    41: pill('720P', 1, 4, 39, 20),
    42: record,
    43: pill('VGA', 1, 4, 39, 20),
    44: chevron((13, 7), (21, 16), (13, 25)),
    45: nothing,
    46: pill('16G', 4, 8, 28, 24),
    47: pill('32G', 4, 8, 28, 24),
    48: pill('4G', 4, 8, 28, 24),
    49: pill('8G', 4, 8, 28, 24),
    50: card_problem,
    51: chevron((7, 20), (16, 12), (25, 20)),
    52: chevron((7, 12), (16, 20), (25, 12)),
    53: microphone,
}


def draw(n, w, h):
    icon = Icon(w, h)
    DRAWINGS[n](icon)
    return bytes(icon.px)


def load(d):
    """Place of the icons, [(width, height, offset)] and place of the colour list."""
    at = slot(d, 5)[0]
    return at, [struct.unpack_from('<3I', d, at + 12 * n) for n in range(COUNT)], slot(d, 6)[0]


def patch(d):
    """Return a copy with the new icon pixels and four added colours; sizes and positions unchanged."""
    out = bytearray(d)
    at, table, palette = load(d)
    for n, colour in NEW_COLOURS.items():
        place = palette + 4 * n
        assert d[place : place + 4] == bytes(4), 'colour place is in use'
        struct.pack_into('<I', out, place, 0x1F0000 | rgb565(colour))
    for n, (w, h, off) in enumerate(table):
        out[at + off : at + off + w * h] = draw(n, w, h)
    return bytes(out)


def picture(d, n):
    """One icon of a firmware file as an image."""
    at, table, _ = load(d)
    w, h, off = table[n]
    palette, im = colours(d), Image.new('RGBA', (w, h))
    im.frombytes(b''.join(bytes(palette[v]) for v in d[at + off : at + off + w * h]))
    return im


def zoomed(d, n):
    im = picture(d, n)
    scale = 1 if im.width > 100 else 2 if im.width > 24 else 3
    return im.resize((im.width * scale, im.height * scale), 0)


def sheet(sides):
    """Every icon of each (title, firmware), side by side."""
    names = [n for n in range(COUNT) if n not in (23, 28, 29)]
    out = Image.new('RGB', (750 * len(sides), 1330), (24, 27, 33))
    draw_on = ImageDraw.Draw(out)
    for side, (title, d) in enumerate(sides):
        left = 10 + side * 750
        draw_on.text((left, 8), title, fill='white', font_size=22)
        draw_on.rectangle([left, 40, left + 730, 1320], fill=(70, 84, 104))
        for k, n in enumerate(names):
            im = zoomed(d, n)
            x = left + 5 + k % 6 * 121 + (112 - min(112, im.width)) // 2
            out.paste(im, (x, 46 + k // 6 * 138 + (110 - min(110, im.height)) // 2), im)
    return out


def main():
    from build import build  # not at the top: build.py uses this file
    from firmware import written

    new, before = build()[1], written()[-1]
    sheet((('NOW', before), ('NEW', new))).save(VERSIONS / 'icons-preview.png')
    print('changed blocks:', [hex(s) for s in changed_blocks(before, new)])


if __name__ == '__main__':
    main()
