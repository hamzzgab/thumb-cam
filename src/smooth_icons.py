"""The battery with its percentage in smooth letters.

The pictures are made here and only stored on the camera. They get wider, 24 dots instead of 16, so that
'100%' can be read. They no longer fit in their old places, so two go after the letters.
"""

import struct

from PIL import Image

import icons
from draw_letters import MORE_LETTERS, read_letters
from firmware import BASE, original, slot
from labels import PHOTO, PLAYBACK, VIDEO, layout_rows
from smooth_letters import ROOM, layout, ramps, shades

BATTERIES = {13: (1, '5%', 'red'), 14: (3, '25%', 'white'), 15: (6, '50%', 'white')}
BATTERIES |= {16: (8, '75%', 'white'), 17: (11, '100%', 'white')}  # icon: (filled part, percentage, colour)
WIDE, HIGH = 24, 16
OLD_SIZE = 256  # bytes of each picture's old place, which follow one another
# What the camera's program knows about each icon; its width and height are at SIZE_AT
RECORDS, RECORD, SIZE_AT = 0x020842B8, 24, 12
SEE_THROUGH = {'white': 'glass', 'red': 'red glass'}
# The battery's box, and the ones next to it moved to the left: old left, new left, new width, new height.
# The battery's box is one dot wider and taller than its picture: the camera rounds up and to the left when it
# puts a picture in the middle, and would cut off the first row and column.
BATTERY = (282, 266, 50, 51)
CARD = (246, 230, 32, 48)
FLASH = (210, 196, 32, 48)
MOVES = {PHOTO: {10: BATTERY, 8: CARD, 7: FLASH}, VIDEO: {10: BATTERY, 8: CARD, 6: FLASH}}
MOVES[PLAYBACK] = {9: BATTERY, 7: CARD}


def smooth(shapes, wide=WIDE, high=HIGH):
    """Rows of shades for these shapes."""
    big = Image.new('L', (wide * icons.S, high * icons.S))
    for shape in shapes:
        shape(icons.Pen(big))
    return shades(big.resize((wide, high), Image.BOX))


def body(filled):
    """The battery itself, at the right."""
    left = WIDE - 16
    yield lambda p: p.frame(left, 0, left + 14, 7, 1.5, 1)
    yield lambda p: p.box(left + 14, 2, left + 15.4, 5)
    if filled:
        yield lambda p: p.box(left + 1.7, 1.7, left + 1.7 + filled * 10.6 / 11, 5.3)


def write(px, text, x, y, kind='battery'):
    """Letters on top of a picture, ending at x."""
    letters = read_letters(MORE_LETTERS)
    x -= sum(letters[kind, ch][2] for ch in text)
    for ch in text:
        rows, top, advance = letters[kind, ch]
        for r, row in enumerate(rows):
            for c, shade in enumerate(row):
                if shade and 0 <= x + c < len(px[0]) and y + top + r < len(px):
                    px[y + top + r][x + c] = max(shade, px[y + top + r][x + c])
        x += advance
    return px


def stored(px, ramp):
    """As the camera keeps an icon: one colour number for each dot."""
    places = (icons.CLEAR, *ramps()[1][ramp])
    return bytes(places[v] for row in px for v in row)


def battery(filled, text, colour):
    return stored(write(smooth(body(filled)), text, WIDE, 8), SEE_THROUGH[colour])


def pictures():
    """{icon: its new picture}, all WIDE by HIGH."""
    return {n: battery(*how) for n, how in BATTERIES.items()}


def places(d):
    """Where the pictures go: the old places, then the end of the letters' room."""
    at, table, _ = icons.load(d)
    olds = [table[n] for n in BATTERIES]
    first = olds[0][2]
    together = all(o == (16, 16, first + OLD_SIZE * i) for i, o in enumerate(olds))
    assert together, 'the battery pictures are not where expected'
    inside = OLD_SIZE * len(olds) // (WIDE * HIGH)
    after = -(-layout().store.at[-1] // 4) * 4
    numbers = list(BATTERIES)
    out = {n: at + first + WIDE * HIGH * i for i, n in enumerate(numbers[:inside])}
    rest = numbers[inside:]
    assert after + WIDE * HIGH * len(rest) <= ROOM[-1][1], 'the battery pictures do not fit'
    return out | {n: after + WIDE * HIGH * i for i, n in enumerate(rest)}


def make_room(d, out):
    """Widen the battery's box and move its neighbours."""
    for screen, items in MOVES.items():
        rows = layout_rows(d, screen)
        for number, (old, left, wide, high) in items.items():
            at = rows[number] + 6
            box = struct.unpack_from('<4h', d, at)
            assert box == (old, box[1], 32, 48), f'item {number} is not where expected'
            struct.pack_into('<4h', out, at, left, box[1], wide, high)


def patch(d):
    out, resource, stock = bytearray(d), slot(d, 5)[0], original()
    pixels = pictures()
    for n, at in places(d).items():
        end = at + len(pixels[n])
        if at >= ROOM[-1][0]:
            assert d[at:end] == stock[at:end], 'the place after the letters is in use'
        out[at:end] = pixels[n]
        struct.pack_into('<3I', out, resource + 12 * n, WIDE, HIGH, at - resource)
        record = RECORDS + RECORD * n + SIZE_AT - BASE
        assert struct.unpack_from('<2H', d, record) == (16, 16), f'icon {n} is not as expected'
        struct.pack_into('<2H', out, record, WIDE, HIGH)
    make_room(d, out)
    return bytes(out)
