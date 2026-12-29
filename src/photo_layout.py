"""Photo screen layout: info bar along the bottom, evenly placed icons on top.

Only settings in the camera's own layout table change; there is no new program code.
Positions are on a 320x240 grid that the camera scales to its 160x80 screen (x / 2, y / 3).
"""

import struct

ICON, TEXT = 0x0201A4F8, 0x0201D334
BLACK, ORANGE, GREY = 1, 30, 33  # places in the camera's colour list
SMALL = 0  # built-in 6x12 font
# place in storage: (kind, id, old x y w h, new x y w h, text settings)
TOP = 9
LAYOUT = {
    0x850AC: (ICON, 0, (2, 0, 33, 48), (6, TOP, 33, 48), None),  # photo mode
    0x8513C: (ICON, 15, (75, 0, 32, 48), (75, TOP, 32, 48), None),  # self-timer, when on
    0x8525C: (ICON, 7, (210, 2, 32, 48), (210, TOP, 32, 48), None),  # flash, when on
    0x8510C: (ICON, 8, (250, 0, 32, 48), (246, TOP, 32, 48), None),  # card, only on a problem
    0x8519C: (ICON, 10, (288, 4, 32, 48), (282, TOP, 32, 48), None),  # battery
    0x851CC: (TEXT, 12, (10, 200, 250, 30), (0, 198, 234, 42), (GREY, SMALL)),  # date and time
    0x850DC: (TEXT, 3, (10, 160, 100, 30), (234, 198, 86, 42), (ORANGE, SMALL)),  # space left, or NO CARD
    0x8516C: (
        TEXT,
        17,
        (120, 80, 100, 80),
        (120, 60, 100, 120),
        None,
    ),  # self-timer digits: old box cut them off
}


def patch(d):
    out = bytearray(d)
    for at, (kind, wid, old, new, text) in LAYOUT.items():
        assert struct.unpack_from('<Ih4h', d, at) == (kind, wid, *old), f'unexpected layout at {at:#x}'
        struct.pack_into('<4h', out, at + 6, *new)
        if text:
            assert d[at + 16] == 255, 'label already has a background'
            out[at + 16] = BLACK  # fills the label's whole box: together they form the bar
            out[at + 32 : at + 35] = bytes((2, *text))  # centred, colour, font
    return bytes(out)
