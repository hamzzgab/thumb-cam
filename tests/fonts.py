"""How many dots of a text the camera's own letters light up."""

import struct

from firmware import BASE

SMALL, MENU, HUGE = 0, 1, 3
TABLES = {SMALL: 0x02085B10, MENU: 0x02085998, HUGE: 0x02085820}


def dots(d, at, width, height):
    """Dots lit in one letter picture: rows of whole bytes, leftmost dot in the highest bit."""
    row = (width + 7) // 8
    return sum(d[at + r * row + x // 8] >> 7 - x % 8 & 1 for r in range(height) for x in range(width))


def text_dots(d, text, font=SMALL):
    total = 0
    for ch in text:
        place = 0 if ch in ' !' else ord(ch) - ord('!')
        (address,) = struct.unpack_from('<I', d, TABLES[font] + 4 * place - BASE)
        at = address - BASE
        total += dots(d, at + 2, d[at], d[at + 1])
    return total
