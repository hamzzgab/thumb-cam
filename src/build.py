#!/usr/bin/env python3
"""Build the newest firmware from this camera's own backup. Never talks to the camera."""

from functools import reduce
from pathlib import Path

import date_setting
import date_stamp
import filters
import free_space
import fun_entry
import icons
import menu_words
import new_look
import photo_layout
import screen_light
import sensor_speed
import smooth_icons
import smooth_letters
from firmware import VERSIONS, changed_blocks, original, slot

SCREENS = Path(__file__).with_name('screens')  # 160x80 pictures, made by draw_screens.py
PLACES = {8: 'end', 9: 'start'}  # the resource shown at power-off, and at power-on
CHANGES = (  # applied in this order
    icons,
    free_space,
    photo_layout,
    menu_words,
    sensor_speed,
    filters,
    date_setting,
    date_stamp,
    smooth_letters,
    new_look,
    smooth_icons,
    fun_entry,
    screen_light,
)


def replace_screens(d):
    """Overwrite only the start of each picture's place. Its recorded size stays the same, so the resource
    list needs no edit; the camera stops reading at the new picture's end mark."""
    out = bytearray(d)
    for i, name in PLACES.items():
        at, size = slot(d, i)
        jpg = (SCREENS / f'{name}.jpg').read_bytes()
        assert d[at : at + 2] == b'\xff\xd8' and len(jpg) <= size
        out[at : at + len(jpg)] = jpg
    return bytes(out)


def changed(stock, changes=CHANGES):
    """The original with our two screens and these changes."""
    return reduce(lambda d, change: change.patch(d), changes, replace_screens(stock))


def without(change):
    """The newest firmware as it would be without one of the changes."""
    return changed(original(), [c for c in CHANGES if c is not change])


def build():
    """Return the original and the newest firmware."""
    stock = original()
    return stock, changed(stock)


def main():
    stock, new = build()
    (VERSIONS / 'modified.bin').write_bytes(new)
    print('changed blocks:', [hex(s) for s in changed_blocks(stock, new)])
    start, end = fun_entry.room_left()
    print(f'free for new code: {end - start} bytes at {start:#x}')
    print('bytes changed:', sum(a != b for a, b in zip(stock, new, strict=True)), 'of', len(stock))


if __name__ == '__main__':
    main()
