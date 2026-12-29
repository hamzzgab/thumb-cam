"""The numbers in filters.py are the ones the design tool works out."""

import pytest
from PIL import Image

import filter_design as D
import filters


def view():
    return Image.linear_gradient('L').resize((60, 40)).convert('RGB')


def pixel_list(im):
    data = im.tobytes()
    return list(zip(data[::3], data[1::3], data[2::3], strict=True))


@pytest.mark.parametrize('name', filters.NAMES)
def test_camera_values_come_from_the_design(name):
    """In the order the camera sends them: one-colour setting, tone curve, strength, two colour mixes."""
    new = D.values(name)
    planned = [*new.tone, *new.power, *(int(v) & 255 for mix in new.mix for v in mix.flat)]
    in_firmware = bytes.fromhex(filters.VALUES[filters.NAMES.index(name)])
    assert list(in_firmware[3:]) == planned
    if new.one:
        assert tuple(in_firmware[:3]) == new.one


def test_normal_leaves_a_photo_alone():
    assert D.apply('NORMAL', view()).tobytes() == view().tobytes()


def test_black_and_white_has_no_colour():
    colourful = Image.merge('RGB', (view().getchannel(0), Image.new('L', (60, 40), 90), view().getchannel(1)))
    assert all(max(p) - min(p) <= 1 for p in pixel_list(D.apply('NOIR', colourful)))


def test_negative_swaps_light_and_dark():
    pixels = pixel_list(D.apply('NEGATIVE', view()))
    assert pixels[0] > pixels[-1]


def test_every_look_gives_a_picture_of_the_same_size():
    assert {D.apply(name, view()).size for name in D.LOOKS} == {(60, 40)}
