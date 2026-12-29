"""Run the real USB requests and the reading helper against a simulated processor and 1 MB chip."""

import random

import pytest

import backup as B
import ro_payload
from fake_camera import IDENTIFY, READ, FakeCamera

LAST = B.SIZE // B.STEP * B.STEP


def camera(**options):
    cam = FakeCamera(random.randbytes(B.SIZE), **options)
    B.load_helper(cam, ro_payload.build())
    return cam


def test_helper_fits_below_its_request_area():
    assert B.ENTRY + len(ro_payload.build()) < B.REQ - 0x200


def test_helper_arrives_unchanged():
    blob = ro_payload.build()
    assert camera().rom_read(B.ENTRY, len(blob)) == blob


def test_reads_are_right_and_use_only_reading_commands():
    cam = camera()
    assert B.request(cam, 0, 0, 3) == B.CHIP
    places = [0, B.STEP, 0xFF00, 0x10000 - 100, 0x7FFF0, LAST]
    places += [random.randrange(B.SIZE - B.STEP) for _ in range(30)]
    for at in places:
        n = min(B.STEP, B.SIZE - at)
        assert B.request(cam, 1, at, n) == cam.image[at : at + n], hex(at)
    assert cam.commands == {IDENTIFY, READ}


@pytest.mark.parametrize('command', [2, 3])
def test_write_and_erase_requests_are_refused(command):
    cam = camera()
    with pytest.raises(RuntimeError):
        B.request(cam, command, 0, 16)
    assert not cam.commands  # nothing was sent to the chip


def test_stuck_read_is_reported():
    with pytest.raises(RuntimeError, match='read failed'):
        B.request(camera(stuck=True), 1, 0, 16)
