"""Read the camera's video clips: every picture inside is an ordinary JPEG."""

import io
import struct

from PIL import Image

from mac.files import Problem

JPEG = b'\xff\xd8'


def chunks(d):
    """Every (tag, start, size) between the pictures' list and the index."""
    at = d.find(b'movi') + 4
    while 4 <= at <= len(d) - 8:
        tag, size = d[at : at + 4], struct.unpack_from('<I', d, at + 4)[0]
        if tag in (b'LIST', b'RIFF'):
            at += 12
            continue
        if tag == b'idx1' or at + 8 + size > len(d):  # the end, or a clip that was cut off
            return
        yield tag, at + 8, size
        at += 8 + size + (size & 1)


def read_clip(path, start=0.0, seconds=None):
    """The clip's real pictures in this stretch, and how many there are per second.

    Slow clips hold empty pictures as padding. They count for time but are not returned."""
    d = path.read_bytes()
    head = d.find(b'avih')
    if d[:4] != b'RIFF' or head < 0 or head + 12 > len(d):
        raise Problem(f'{path.name} is not a clip this tool can read.')
    slot = struct.unpack_from('<I', d, head + 8)[0] / 1e6
    if not 0 < slot < 10:
        raise Problem(f'{path.name} has no usable speed.')
    pictures = [d[at : at + size] for tag, at, size in chunks(d) if tag[2:] in (b'dc', b'db')]
    first = round(start / slot)
    part = pictures[first : first + round(seconds / slot) if seconds else None]
    real = [p for p in part if p[:2] == JPEG]
    if len(real) < 2:
        raise Problem(f'{path.name} has no pictures in that stretch.')
    return real, len(real) / (len(part) * slot)


def picture(data, longest):
    """Decode one picture; None if it is damaged."""
    try:
        im = Image.open(io.BytesIO(data))
        im.draft('RGB', (longest, longest))
        im = im.convert('RGB')
    except (OSError, SyntaxError, ValueError):
        return None
    im.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    return im
