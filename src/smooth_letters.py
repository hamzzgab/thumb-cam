"""Smooth letters, icons and rounded corners with four shades, plus the menu's English texts.

They live in the unused end of the start and end pictures. Those are JPEGs: the camera stops reading at
their end mark, long before the places used here. The letters come from letters.txt.
"""

import struct
from functools import cache
from typing import NamedTuple

from PIL import Image, ImageDraw

import icons
from draw_letters import MORE_LETTERS, read_letters, shades, trim
from firmware import original, rgb565, slot
from menu_texts import ALL, TEXTS, WORDS, code, stored

FIRST = 32  # first character in a letter table
LEFT, RIGHT, LABEL_LEFT, LABEL_RIGHT, DOT = (
    '{',
    '}',
    '[',
    ']',
    '*',
)  # corners and the dot, among the small letters
ICON_LIST = (2, 3, 4, 5, 6, 9, 11, 12, 0x35)  # the camera's icons used in the settings list
STAMP_ICON = 1  # ours, for the date row: the camera gives that row the clock's icon
# kind of letter: last character in its table
LAST = {'big': 'z', 'small': '~', 'help': 'z', 'icons': chr(FIRST + ICON_LIST[-1])}
MORE_LAST = {'timer': chr(FIRST + 39)}  # tables that came after version 9

ROOM = ((0xB1B00, 0xB2B0C), (0xB3800, 0xB47CE))  # (start, end) of the unused parts of pictures 8 and 9
LOW = ROOM[0][0]  # everything is found by its distance from here
PALETTE = 34  # first of the colour places used
YELLOW, WHITE, GREY, RED = (255, 212, 0), (255, 255, 255), (176, 180, 188), (255, 48, 40)
INK = (16, 18, 22)
FIELD = (44, 48, 58)  # the boxes of the date setting
SOLID = 31


# ---- Pictures


def corner(tall, flip, radius=4):
    im = Image.new('L', (16 * 8, tall * 8))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, 16 * 8 - 1, tall * 8 - 1], radius * 8, fill=255)
    px = [r[:4] for r in shades(im.resize((16, tall), Image.BOX))]
    return [r[::-1] if flip else r for r in px], 0, 4


def dot():
    im = Image.new('L', (6 * 8, 6 * 8))
    ImageDraw.Draw(im).ellipse([0, 0, 47, 47], fill=255)
    return shades(im.resize((6, 6), Image.BOX)), 5, 6


class SmoothIcon(icons.Icon):
    """Draws the camera's menu icons as shades instead of solid dots."""

    def __init__(self):
        super().__init__(16, 16)
        self.grey = Image.new('L', (self.w, self.h))

    def shape(self, colour, *parts):
        big = Image.new('L', (self.w * icons.S, self.h * icons.S))
        for part in parts:
            part(icons.Pen(big))
        light = 0 if colour in (icons.CLEAR, icons.BLACK) else 255
        self.grey.paste(light, (0, 0), big.resize((self.w, self.h), Image.BOX))
        return self

    def letter(self):
        return trim(shades(self.grey), 1, 0, 15)


def icon(n):
    im = SmoothIcon()
    icons.DRAWINGS[n](im)
    return im.letter()


def stamp_icon():
    im = SmoothIcon()
    im.shape(icons.WHITE, lambda p: p.frame(1, 3, 15, 13, 2, 1.4), lambda p: p.box(7, 8.5, 12.5, 11))
    return im.letter()


def pictures():
    """Every drawing, by (kind, character)."""
    out = read_letters()
    for ch, tall, flip in ((LEFT, 16, 0), (RIGHT, 16, 1), (LABEL_LEFT, 13, 0), (LABEL_RIGHT, 13, 1)):
        out['small', ch] = corner(tall, flip)
    out['small', DOT] = dot()
    out |= {('icons', chr(FIRST + n)): icon(n) for n in ICON_LIST}
    out['icons', chr(FIRST + STAMP_ICON)] = stamp_icon()
    return out


def more_pictures():
    """The same for what came after version 9."""
    drawn = read_letters(MORE_LETTERS)
    return {(kind, code(ch)): picture for (kind, ch), picture in drawn.items() if kind in LAST | MORE_LAST}


# ---- Storage


def packed(px):
    """Four dots in every byte, the first in the lowest bits."""
    flat = [v for r in px for v in r]
    flat += [0] * (-len(flat) % 4)
    return bytes(sum(v << 2 * k for k, v in enumerate(flat[i : i + 4])) for i in range(0, len(flat), 4))


class Store:
    """Hands out places in the two free stretches."""

    def __init__(self):
        self.at = [a for a, _ in ROOM]
        self.parts = {}
        self.seen = {b'': 0}

    def add(self, data, align=1):
        for i, (_, end) in enumerate(ROOM):
            at = -(-self.at[i] // align) * align
            if at + len(data) <= end:
                self.at[i], self.parts[at] = at + len(data), data
                return at - LOW
        raise AssertionError('letters do not fit')

    def add_picture(self, px):
        """Equal pictures share one place."""
        data = packed(px)
        if data not in self.seen:
            self.seen[data] = self.add(data)
        return self.seen[data]

    def fill(self, place, data):
        self.parts[place + LOW] = bytes(data)


def record(store, px, top, advance):
    """What a letter table says about one letter: where its dots are, then its measures, 4 bits each."""
    w, h = (len(px[0]), len(px)) if px else (0, 1)
    assert w < 16 and h <= 16 and 0 <= top < 16 and advance < 16, (w, h, top, advance)
    return store.add_picture(px), w | h - 1 << 4 | top << 8 | advance << 12


class Layout(NamedTuple):
    store: Store
    tables: dict  # kind of letter: distance of its table from LOW
    words: int  # distance of the list that says where each word's texts are


@cache
def layout():
    """Give everything its place. Version 9's part comes first and stays exactly where it was: while an update
    is being written, old code still finds its letters. Only empty places in its tables are filled in."""
    store = Store()
    records = {kind: bytearray(4 * (ord(last) - FIRST + 1)) for kind, last in LAST.items()}
    tables = {kind: store.add(bytes(r), 4) for kind, r in records.items()}
    index = bytearray(2 * (max(TEXTS) + 1))
    old_words = store.add(bytes(index), 2)
    for (kind, ch), picture in pictures().items():
        struct.pack_into('<HH', records[kind], 4 * (ord(ch) - FIRST), *record(store, *picture))
    for word in TEXTS:
        struct.pack_into('<H', index, 2 * word, store.add(stored(word)))
    store.fill(old_words, index)
    words = add_more(store, records, tables, index)
    for kind, place in tables.items():
        store.fill(place, records[kind])
    return Layout(store, tables, words)


def add_more(store, records, tables, old_index):
    """What came after version 9. Returns where the longer list of words is."""
    for kind, last in MORE_LAST.items():
        records[kind] = bytearray(4 * (ord(last) - FIRST + 1))
        tables[kind] = store.add(bytes(records[kind]), 4)
    for (kind, ch), picture in more_pictures().items():
        at = 4 * (ord(ch) - FIRST)
        assert not any(records[kind][at : at + 4]), f'{ch!r} already has a letter'
        struct.pack_into('<HH', records[kind], at, *record(store, *picture))
    index = old_index + bytes(2 * WORDS - len(old_index))
    for word in ALL.keys() - TEXTS.keys():
        struct.pack_into('<H', index, 2 * word, store.add(stored(word)))
    return store.add(bytes(index), 2)


# ---- Colours


def shade(colour, k):
    return tuple(round(v * k / 3) for v in colour)


@cache
def ramps():
    """Colours to add, and for each ramp the places of its light, middle and full shade."""
    added = []

    def add(colour, opacity=SOLID):
        value = opacity << 16 | rgb565(colour)
        if value not in added:
            added.append(value)
        return PALETTE + added.index(value)

    def on_black(colour, full):
        return add(shade(colour, 1)), add(shade(colour, 2)), full

    y1, y2, y3 = on_black(YELLOW, add(YELLOW))
    return added, {
        'white': on_black(WHITE, icons.WHITE),
        'grey': on_black(GREY, icons.GREY),
        'yellow': (y1, y2, y3),
        'dark': (y2, y1, icons.BLACK),
        'red': on_black(RED, add(RED)),
        'ink': (add(INK, 10), add(INK, 21), add(INK)),  # corners are partly see-through over the live picture
        # After version 9. New colours go behind the old ones, because Fun's file on the card uses those.
        'glass': (add(WHITE, 10), add(WHITE, 21), icons.WHITE),  # see-through edges, over the live picture
        'gold': (add(YELLOW, 10), add(YELLOW, 21), y3),  # the same for a message
        'field': on_black(FIELD, add(FIELD)),
        'red glass': (add(RED, 10), add(RED, 21), add(RED)),
    }


def patch(d):
    """Store letters, texts and colours."""
    out, stock = bytearray(d), original()
    for number, (a, b) in zip((8, 9), ROOM, strict=True):
        at, size = slot(d, number)
        assert d.index(b'\xff\xd9', at) + 2 <= a < b <= at + size, 'start or end picture is too long'
        assert d[a:b] == stock[a:b], 'the unused end of a picture is not the original'
    for at, data in layout().store.parts.items():
        out[at : at + len(data)] = data
    for i, value in enumerate(ramps()[0]):
        at = slot(d, 6)[0] + 4 * (PALETTE + i)
        assert d[at : at + 4] == bytes(4), f'colour place {PALETTE + i} is in use'
        struct.pack_into('<I', out, at, value)
    return bytes(out)
