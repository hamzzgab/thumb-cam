"""Even out and measure made-up clips laid out like the camera's."""

import io
import struct

import pytest
from PIL import Image

import check_video
import fix_video
from fix_video import chunk

FORM = struct.pack('<HHIIHH', 1, 1, 16000, 32000, 2, 16)
STEP = 33333


def picture(light):
    out = io.BytesIO()
    Image.new('RGB', (32, 24), (light, light, light)).save(out, 'JPEG')
    return out.getvalue()


def clip(path, pictures, cut=0):
    """Save a clip with some sound after every picture; `cut` drops bytes from its end."""
    sound = [bytes([i]) * (1066 + 2 * (i % 3)) for i in range(len(pictures))]
    body = b''.join(chunk(b'00dc', p) + chunk(b'01wb', s) for p, s in zip(pictures, sound, strict=True))
    head = chunk(b'avih', struct.pack('<14I', STEP, 0, 0, 16, len(pictures), 0, 2, 0, 32, 24, 0, 0, 0, 0))
    head += b'auds' + chunk(b'strf', FORM)
    movie = fix_video.group(b'movi', body)
    data = b'RIFF' + bytes(4) + b'AVI ' + head + movie + chunk(b'idx1', bytes(16))
    path.write_bytes(data[: len(data) - cut])
    return b''.join(sound)


@pytest.fixture
def laggy(tmp_path):
    """Three real pictures among padding of odd and even sizes."""
    path = tmp_path / 'clip.avi'
    real = [picture(v) for v in (50, 100, 150)]
    sound = clip(path, [real[0], b'', b'\0', real[1], b'\0\0', real[2]])
    return path, real, sound


def test_copy_keeps_every_real_picture_and_all_sound(laggy, tmp_path, capsys):
    path, real, sound = laggy
    original = path.read_bytes()
    fix_video.fix(path, tmp_path)
    copy = fix_video.read(tmp_path / 'clip-smooth.avi')
    assert (copy.video, copy.sound, copy.form, copy.size) == (real, sound, FORM, (32, 24))
    assert copy.step == 2 * STEP  # half the pictures, twice as long each
    assert path.read_bytes() == original
    assert '3 real pictures in 0.2 s = 15.0 a second' in capsys.readouterr().out


def test_an_existing_copy_is_never_overwritten(laggy, tmp_path):
    fix_video.fix(laggy[0], tmp_path)
    with pytest.raises(FileExistsError):
        fix_video.fix(laggy[0], tmp_path)


def test_a_cut_off_clip_is_read_up_to_the_damage(tmp_path):
    path = tmp_path / 'cut.avi'
    real = [picture(80)] * 3
    clip(path, real, cut=1000)
    assert fix_video.read(path).video == real
    assert len(fix_video.read(path).sound) == 1066 + 1068


def test_pictures_a_second_and_brightness(laggy):
    assert check_video.report(laggy[0]) == (
        'clip.avi: 0.2 s, 15.0 real pictures a second, brightness 100 of 255'
    )
