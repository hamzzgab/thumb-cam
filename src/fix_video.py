#!/usr/bin/env python3
"""Make evenly timed copies of the camera's laggy clips. Mac only; the originals are only read.

The camera saves 30 pictures a second but pads slow clips with empty ones, in clumps. This keeps every
real picture and all the sound untouched, drops the padding, and spaces the real pictures evenly.

  fix_video.py OUTPUT_FOLDER CLIP...
"""

import struct
import sys
from pathlib import Path
from typing import NamedTuple

KEY = 16  # index flag: this part can be shown on its own
ANY_QUALITY = 0xFFFFFFFF


class Clip(NamedTuple):
    video: list  # one entry per picture, padding included
    sound: bytes
    step: int  # millionths of a second per picture
    form: bytes  # how the sound is stored
    size: tuple

    @property
    def real(self):
        return [v for v in self.video if v[:2] == b'\xff\xd8']  # a JPEG; padding is not

    @property
    def seconds(self):
        return len(self.video) * self.step / 1e6


def parts(d):
    """Each (tag, contents) of a clip, up to its index or the cut-off end of a damaged clip."""
    at = d.index(b'movi') + 4
    while at + 8 <= len(d):
        tag, n = struct.unpack_from('<4sI', d, at)
        if tag in (b'LIST', b'RIFF'):
            at += 12
            continue
        if tag == b'idx1' or at + 8 + n > len(d):
            return
        yield tag, d[at + 8 : at + 8 + n]
        at += 8 + n + (n & 1)


def read(path):
    d = path.read_bytes()
    video, sound = [], []
    for tag, contents in parts(d):
        if tag[2:] in (b'dc', b'db'):
            video.append(contents)
        elif tag[2:] == b'wb':
            sound.append(contents)
    head = d.index(b'avih') + 8
    step = struct.unpack_from('<I', d, head)[0]
    form = d.index(b'strf', d.index(b'auds')) + 8
    size = struct.unpack_from('<2I', d, head + 32)
    return Clip(video, b''.join(sound), step, d[form : form + 16], size)


def chunk(tag, body):
    return tag + struct.pack('<I', len(body)) + body + b'\0' * (len(body) & 1)


def group(kind, *members):
    return chunk(b'LIST', kind + b''.join(members))


def stream_head(kind, codec, speed, length, buffer, sample, size=(0, 0)):
    """`speed` is (scale, rate): rate / scale samples a second."""
    numbers = (0, 0, 0, 0, *speed, 0, length, buffer, ANY_QUALITY, sample, 0, 0, *size)
    return chunk(b'strh', struct.pack('<4s4sIHH8I4H', kind, codec, *numbers))


def heads(count, biggest, step, sound_length, form, size):
    w, h = size
    rate, align = struct.unpack_from('<I', form, 8)[0], struct.unpack_from('<H', form, 12)[0]
    file_head = struct.pack('<14I', step, 0, 0, 0x110, count, 0, 2, biggest, w, h, 0, 0, 0, 0)
    picture_form = struct.pack('<3I2H4s5I', 40, w, h, 1, 24, b'MJPG', w * h * 3, 0, 0, 0, 0)
    video_head = stream_head(b'vids', b'MJPG', (step, 1000000), count, biggest, 0, size)
    sound_head = stream_head(b'auds', bytes(4), (align, rate), sound_length // align, rate, align)
    return group(
        b'hdrl',
        chunk(b'avih', file_head),
        group(b'strl', video_head, chunk(b'strf', picture_form)),
        group(b'strl', sound_head, chunk(b'strf', form)),
    )


def interleave(real, sound, step, form):
    """Each picture, followed by the sound that belongs to it."""
    rate, align = struct.unpack_from('<I', form, 8)[0], struct.unpack_from('<H', form, 12)[0]
    done = 0
    for i, picture in enumerate(real, 1):
        yield b'00dc', picture
        upto = min(len(sound), round(i * step * rate / 1e6) // align * align)
        if i == len(real):
            upto = len(sound)
        if upto > done:
            yield b'01wb', sound[done:upto]
            done = upto


def write(path, real, sound, length, form, size):
    """Plain AVI: the real pictures at one steady rate, with the sound interleaved."""
    step = round(length * 1e6 / len(real))
    body, index, at = [], [], 4
    for tag, data in interleave(real, sound, step, form):
        index.append(struct.pack('<4s3I', tag, KEY, at, len(data)))
        body.append(chunk(tag, data))
        at += len(body[-1])
    head = heads(len(real), max(map(len, real)), step, len(sound), form, size)
    out = b'AVI ' + head + group(b'movi', *body) + chunk(b'idx1', b''.join(index))
    with open(path, 'xb') as f:  # 'x': never overwrite
        f.write(b'RIFF' + struct.pack('<I', len(out)) + out)


def fix(path, folder):
    clip = read(path)
    real, length = clip.real, clip.seconds
    out = folder / f'{path.stem}-smooth.avi'
    write(out, real, clip.sound, length, clip.form, clip.size)
    copy = read(out)  # check the copy before trusting it
    same = copy.video == real and copy.sound == clip.sound and abs(copy.seconds - length) < 0.05
    assert same, 'copy does not match'
    rate = len(real) / length
    print(
        f'{path.name}: {len(real)} real pictures in {length:.1f} s = {rate:.1f} a second, '
        f'now evenly spaced -> {out.name}'
    )


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[2:]:
        fix(Path(name), folder)


if __name__ == '__main__':
    main()
