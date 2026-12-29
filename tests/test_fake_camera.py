"""The pretend camera must notice when its program changes, although it remembers instructions."""

import struct

from fake_camera import Loader
from openrisc import STOP

ENTRY = 0x2000
RETURN = 0x44004800


def set_result(value):
    """The instruction 'answer = value'."""
    return 0x27 << 26 | 11 << 21 | value


def answer(loader):
    loader.r[9] = STOP
    loader.run(ENTRY, 10)
    return loader.r[11]


def send(loader, address, *words):
    loader.write(1, b'\0' * 16 + struct.pack('<III', 0, address, 0))
    loader.write(1, struct.pack(f'<{len(words)}I', *words))


def test_a_new_program_over_usb_is_noticed():
    loader = Loader()
    for value in (1, 2):
        send(loader, ENTRY, set_result(value), RETURN)
        assert answer(loader) == value


def test_a_program_that_changes_itself_is_noticed():
    loader = Loader()
    send(loader, ENTRY, set_result(1), RETURN)
    assert answer(loader) == 1
    loader.store(ENTRY, 7, 1)  # the lowest byte holds the value
    assert answer(loader) == 7
