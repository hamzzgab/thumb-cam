"""Menu words (English only): 'Image Quality' becomes 'Photo Size', which is what the setting changes.

A word is a list of letter pictures. The new word reuses letters from the camera's other words and is
shorter than the old one, so only that one word and its length and width change.
"""

import struct

from firmware import slot

LETTERS, WORDS = 10, 11  # resources
ENGLISH = 0x200  # start of the English words inside the list
OLD = (0x7E, 'Image Quality')
NEW = 'Photo Size'
SOURCES = {0x42: 'Photo', 0x40: 'Settings', 0x41: 'Video', 0xD1: 'Puzzle', 0x4E: 'Auto Power Off'}


def entry(d, word):
    return slot(d, WORDS)[0] + ENGLISH + 8 + 8 * word


def letters(d, word):
    _, _, n, off = struct.unpack_from('<4H', d, entry(d, word))
    return list(struct.unpack_from(f'<{n}H', d, slot(d, WORDS)[0] + ENGLISH + off))


def glyph(d, letter):
    """Place, width and height of one letter's picture."""
    at = slot(d, LETTERS)[0]
    w, h, off = struct.unpack_from('<2HI', d, at + 8 + 8 * letter)
    return at + off, w, h


def width(d, ids):
    return sum(glyph(d, i)[1] for i in ids)


def known_letters(d):
    """Which letter picture each character is, learnt from words whose text we know."""
    known = {}
    for word, text in (*SOURCES.items(), OLD):
        ids = letters(d, word)
        assert len(ids) == len(text), f'unexpected word {word:#x}'
        for ch, i in zip(text, ids, strict=True):
            assert known.setdefault(ch, i) == i, f'letter {ch!r} is not consistent'
        stated = struct.unpack_from('<H', d, entry(d, word))[0]
        assert width(d, ids) == stated, 'letter widths do not add up'
    return known


def patch(d):
    known = known_letters(d)
    ids = [known[c] for c in NEW]
    assert len(ids) <= len(OLD[1])
    out = bytearray(d)
    at = entry(d, OLD[0])
    _, h, _, off = struct.unpack_from('<4H', d, at)
    struct.pack_into('<3H', out, at, width(d, ids), h, len(ids))
    struct.pack_into(f'<{len(ids)}H', out, slot(d, WORDS)[0] + ENGLISH + off, *ids)
    return bytes(out)
