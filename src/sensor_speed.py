"""Dim-light video speed: let the picture sensor slow down to 25 pictures a second, not 12.5.

The sensor sets its own exposure, in steps of 1/100 s (151 picture lines each). Its start-up settings
allow 8 steps = 80 ms per picture in dim light. This changes the limit to 4 steps = 40 ms, wherever the
settings state it. Bright scenes use shorter exposures, so they stay at 30.
"""

import struct

LIST = 0x88874  # sensor list; its one entry says where the settings are
STEPS, LINES = 4, 151
OLD, NEW = 8 * LINES, STEPS * LINES
# (page, register): (old, new). Page is chosen by register 0xfd.
CHANGES = {
    (1, 0x02): (8, STEPS),  # most steps per picture
    (2, 0xBE): (OLD & 255, NEW & 255),
    (2, 0xBF): (OLD >> 8, NEW >> 8),  # the same limit in lines, twice
    (2, 0xD0): (OLD & 255, NEW & 255),
    (2, 0xD1): (OLD >> 8, NEW >> 8),
    (0, 0x03): (0x03, NEW >> 8),  # exposure at start: not above the limit
    (0, 0x04): (0x6C, NEW & 255),
}


def settings(d):
    """Return [(place, page, register, value)], read the way the camera does: pairs until ff ff."""
    (head,) = struct.unpack_from('<I', d, LIST)
    at, size = struct.unpack_from('<2I', d, LIST + head + 8)
    at += LIST
    out, page, end = [], None, at + size
    while at < end and d[at : at + 2] != b'\xff\xff':
        if d[at] == 0xFD:
            page = d[at + 1]
        out.append((at, page, d[at], d[at + 1]))
        at += 2
    assert d[at : at + 2] == b'\xff\xff', 'settings have no end mark'
    return out


def patch(d):
    out = bytearray(d)
    rows = settings(d)
    assert [v for _, p, r, v in rows if (p, r) == (1, 0xF7)] == [LINES], 'step length is not the expected one'
    for (page, reg), (old, new) in CHANGES.items():
        hits = [(at, v) for at, p, r, v in rows if (p, r) == (page, reg)]
        assert len(hits) == 1 and hits[0][1] == old, f'unexpected setting {page}:{reg:02x} {hits}'
        out[hits[0][0] + 1] = new
    return bytes(out)
