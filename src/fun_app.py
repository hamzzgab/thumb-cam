#!/usr/bin/env python3
"""Builds FUN.BIN, the file for the card's top folder that holds the Fun mode. Never talks to the camera."""

import struct
from pathlib import Path

import fun_entry
import fun_letters
from filters import NAMES
from firmware import VERSIONS
from fun_compiler import Program

SOURCES = ('screen', 'camera', 'clip', 'gif', 'main')
ITEMS = [  # name, help line; the order of the list
    ('Photo Booth', '4 timed shots'),
    ('GIF', 'Saves a moving GIF'),
    ('Boomerang', 'Plays forward and back'),
    ('Time-lapse', 'Saves a sped-up video'),
    ('Hyper-lapse', 'Walk while it shoots'),
    ('Surprise Filter', 'A new look for every shot'),
    ('Live Photo', 'A photo and 3 s of video'),
]
GIF, HYPER_LAPSE, LIVE = 1, 4, 6
SOFT = bytes(
    (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
)  # order in which dots of a 4x4 square light up
SUMS = 1_000_000


def texts(words):
    """A list of places, then the words."""
    at, out = 2 * len(words), b''
    places = []
    for w in words:
        places.append(at + len(out))
        out += w.encode() + b'\0'
    return struct.pack(f'<{len(places)}H', *places) + out


def numbers(test, count, swap, size, clip):
    """Numbers the program is built with."""
    return {
        'EDGE': fun_letters.EDGE,
        'BATTERY_ICON': fun_letters.BATTERY,
        'ITEMS': count,
        'FILTERS': len(NAMES),
        'FIRST_VIEW': 0 if test else 1,
        'SWAP': int(swap),
        'SUMS': SUMS,
        'GIF_W': size[0],
        'GIF_H': size[1],
        'GIF_CLIP_FRAMES': clip,
    }


def data(order):
    return {
        'codes': bytes(order),
        'soft': SOFT,
        'names': texts([n for n, _ in ITEMS]),
        'helps': texts([h for _, h in ITEMS]),
        'filters': texts([n.capitalize() for n in NAMES]),
        **fun_letters.colour_ramps(),
        **fun_letters.sets(),
    }


def source():
    return '\n'.join((Path(__file__).parent / 'fun' / f'{n}.fun').read_text() for n in SOURCES)


def make(test=False, hidden=(GIF, HYPER_LAPSE, LIVE), swap=False, size=(320, 180), clip=45):
    """The whole file, and where each routine starts in the program. `test` opens with the test page.

    GIF, Hyper-lapse and Live Photo are built and tested, but the owner does not want them in the list."""
    order = [i for i in range(len(ITEMS)) if i not in hidden]
    body, at = Program(source(), data(order), numbers(test, len(order), swap, size, clip)).build('start')
    return fun_entry.pack(body), at


if __name__ == '__main__':
    for name, test in (('FUN.BIN', False), ('FUN-test.BIN', True)):
        file, _ = make(test=test)
        (VERSIONS / name).write_bytes(file)
        print(name, len(file), 'bytes')
