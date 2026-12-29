"""Save moving pictures: a GIF, or a video that QuickTime can play.

A video is first written as a QuickTime file of JPEG pictures, in a temporary folder. The Mac's own
converter (avconvert) then turns it into H.264. A .mov output keeps the JPEG version and needs no converter.
"""

import io
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from mac.files import Problem, new_file

CONVERTER = '/usr/bin/avconvert'
CLOCK = 60000  # time units per second
UNITY = struct.pack('>9i', 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)


def box(kind, *parts):
    body = b''.join(parts)
    return struct.pack('>I4s', 8 + len(body), kind) + body


def table(kind, *values, count=None):
    """A box holding a list of 32-bit numbers, with its length in front."""
    return box(kind, struct.pack(f'>2I{len(values)}I', 0, len(values) if count is None else count, *values))


def sample_tables(size, step, sizes, places):
    """Where each picture is in the file, how big it is and how long it shows."""
    width, height = size
    codec = struct.pack('>6xH2H4s2I2H2I', 1, 0, 0, b'thmb', 0, 512, width, height, 72 << 16, 72 << 16)
    codec += struct.pack('>IH32sHh', 0, 1, bytes([5]) + b'Photo'.ljust(31, b'\0'), 24, -1)
    return box(
        b'stbl',
        box(b'stsd', struct.pack('>2I', 0, 1), box(b'jpeg', codec)),
        table(b'stts', len(sizes), step, count=1),
        table(b'stsc', 1, 1, 1, count=1),
        box(b'stsz', struct.pack(f'>3I{len(sizes)}I', 0, 0, len(sizes), *sizes)),
        box(b'co64', struct.pack(f'>2I{len(places)}Q', 0, len(places), *places)),
    )


def handler(role, kind):
    return box(b'hdlr', struct.pack('>I4s4s12xB', 0, role, kind, 0))


def index(size, step, sizes, places):
    """The part of a QuickTime file that describes the pictures before it."""
    length = step * len(sizes)
    clock = struct.pack('>5I', 0, 0, 0, CLOCK, length)
    movie = box(b'mvhd', clock, struct.pack('>IH10x', 0x10000, 0x100), UNITY, bytes(24), struct.pack('>I', 2))
    shape = struct.pack('>2I', size[0] << 16, size[1] << 16)
    track = box(b'tkhd', struct.pack('>6I', 7, 0, 0, 1, 0, length), bytes(16), UNITY, shape)
    source = box(b'dinf', box(b'dref', struct.pack('>2I', 0, 1), box(b'url ', struct.pack('>I', 1))))
    pictures = sample_tables(size, step, sizes, places)
    info = box(b'minf', box(b'vmhd', struct.pack('>I8x', 1)), handler(b'dhlr', b'url '), source, pictures)
    media = box(b'mdia', box(b'mdhd', clock, bytes(4)), handler(b'mhlr', b'vide'), info)
    return box(b'moov', movie, box(b'trak', track, media))


def write_mov(f, pictures, fps):
    """Write pictures one at a time, so a long video never has to fit in memory. Returns how many."""
    f.write(box(b'ftyp', b'qt  ', bytes(4), b'qt  '))
    start = f.tell()
    f.write(struct.pack('>I4sQ', 1, b'mdat', 0))  # its 64-bit size is filled in at the end
    sizes, places, shape = [], [], None
    for im in pictures:
        data = io.BytesIO()
        im.save(data, 'JPEG', quality=92, subsampling=2)
        shape = im.size
        places.append(f.tell())
        sizes.append(data.tell())
        f.write(data.getbuffer())
    if not sizes:
        raise Problem('There are no pictures to save.')
    end = f.tell()
    f.seek(start + 8)
    f.write(struct.pack('>Q', end - start))
    f.seek(end)
    f.write(index(shape, round(CLOCK / fps), sizes, places))
    return len(sizes)


def convert(source, target):
    command = [CONVERTER, '--preset', 'PresetHighestQuality', '--source', source, '--output', target]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode or not Path(target).exists():
        last = (done.stderr or done.stdout).strip().splitlines()[-1:]
        raise Problem(
            f'The Mac could not make the video ({" ".join(last)}). Use a name ending in .mov instead.'
        )


def save_video(path, pictures, fps):
    if path.suffix.lower() == '.mov':
        with new_file(path) as f:
            return write_mov(f, pictures, fps)
    if not Path(CONVERTER).exists():
        raise Problem('This Mac has no video converter. Use a name ending in .mov instead.')
    with tempfile.TemporaryDirectory() as folder:
        raw, ready = Path(folder, 'raw.mov'), Path(folder, 'ready.mp4')
        with raw.open('wb') as f:
            count = write_mov(f, pictures, fps)
        convert(raw, ready)
        with new_file(path) as out, ready.open('rb') as f:
            shutil.copyfileobj(f, out)
    return count


def save_gif(path, pictures, fps):
    """A GIF that repeats forever. One set of 256 colours for all pictures stops colours from flickering."""
    pictures = list(pictures)
    if not pictures:
        raise Problem('There are no pictures to save.')
    some = pictures[:: max(1, len(pictures) // 8)]
    small = [im.resize((96, 96)) for im in some]
    strip = Image.new('RGB', (96 * len(small), 96))
    for i, im in enumerate(small):
        strip.paste(im, (96 * i, 0))
    colours = strip.quantize(256)
    first, *rest = [im.quantize(palette=colours, dither=Image.Dither.FLOYDSTEINBERG) for im in pictures]
    with new_file(path) as f:
        wait = max(20, round(100 / fps) * 10)  # GIF counts in hundredths; players slow down below 0.02 s
        first.save(f, 'GIF', save_all=True, append_images=rest, duration=wait, loop=0, disposal=1)
    return len(pictures)


def save(path, pictures, fps):
    kind = path.suffix.lower()
    if kind not in ('.gif', '.mp4', '.mov'):
        raise Problem('Give the result a name ending in .gif, .mp4 or .mov.')
    return (save_gif if kind == '.gif' else save_video)(path, pictures, fps)
