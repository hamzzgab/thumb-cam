"""Settings list: a 'Date on Photos' row, for the camera's own hidden switch, after Photo Size.

The rows, one more than before, move to where the photo screen's layout table was (see filters.py).
"""

import struct

from filters import PHOTO, TABLES
from filters import ROW as LAYOUT_ROW
from firmware import BASE

MENU = 0x84BCC  # the settings list: its row count, then its address
ROWS, ROW, OLD_LIST = 9, 20, 0x020827D4
PLACE = 3  # after Photo Size
STAMP_ROW = (16, 0x80000002, 0x81000069, 2)  # saved setting, icon, words, number of choices
ON_OFF = (0, 0x81000015, 0, 0x81000014)  # On, Off
SPARE, OLD_ROWS = TABLES[PHOTO]


def patch(d):
    out = bytearray(d)
    count, address = struct.unpack_from('<II', d, MENU)
    assert (count, address) == (ROWS, OLD_LIST), 'settings list is not the expected one'
    size = LAYOUT_ROW * (OLD_ROWS + 1)
    assert not any(d[SPARE : SPARE + size]), 'the place for the settings list is in use'
    choices = struct.pack('<4I', *ON_OFF)
    table = address - BASE
    rows = [d[table + ROW * i : table + ROW * (i + 1)] for i in range(ROWS)]
    rows.insert(PLACE, struct.pack('<5I', *STAMP_ROW, SPARE + BASE))
    data = choices + b''.join(rows)
    assert len(data) <= size, f'{len(data)} bytes do not fit'
    out[SPARE : SPARE + len(data)] = data
    struct.pack_into('<II', out, MENU, len(rows), SPARE + BASE + len(choices))
    return bytes(out)
