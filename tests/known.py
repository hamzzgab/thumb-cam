"""Only instructions seen in the camera's own program may be run in the tests."""

from functools import cache

import openrisc

NOP = 0x15000000
SPECIAL = {0x2D, 0x30}  # reading and writing the processor's special registers
PROGRAM = set(openrisc.INSTRUCTIONS) - SPECIAL - {0x12}
HELPER = {
    0,
    1,
    3,
    4,
    5,
    6,
    0x11,
    0x21,
    0x23,
    0x27,
    0x29,
    0x2A,
    0x2D,
    0x2E,
    0x2F,
    0x30,
    0x35,
    0x36,
    0x38,
    0x39,
}
HELPER_SUMS = {0, 3, 4}  # add, and, or
HELPER_COMPARISONS = {0, 1, 3}  # equal, not equal, at least


@cache
def program(word):
    kind = word >> 26
    assert kind in PROGRAM, f'unknown instruction {word:08x}'
    assert kind != NOP >> 26 or word == NOP, f'odd empty instruction {word:08x}'
    return openrisc.decode(word)


@cache
def helper(word):
    """The few instructions our helpers use; they are known to work inside the camera's loader."""
    kind = word >> 26
    assert kind in HELPER, f'unknown instruction {word:08x}'
    if kind == 0x38:
        assert word & 0x7FF in HELPER_SUMS, f'unknown sum {word:08x}'
    if kind == 0x2E:
        assert word >> 6 & 3 == 1, f'unknown shift {word:08x}'
    if kind in (0x2F, 0x39):
        assert word >> 21 & 31 in HELPER_COMPARISONS, f'unknown comparison {word:08x}'
    return openrisc.decode(word)
