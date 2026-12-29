"""Puts the new list and label routines in the firmware and connects them to the camera's own code.

They go where old code was that only the two lists used, and after the filters (see filters.room).
What is left there is for later additions: free_room() says where.
"""

import hashlib
import struct
from functools import cache

import drawing
import filters
import labels
import menu_lists
import messages
import screens
import video_stamp
from firmware import BASE
from routine_code import Routine, more_shared_data, shared_data

PARTS, MORE_PARTS = (drawing, menu_lists, labels), (messages, screens, video_stamp)
# Old code that only the two lists used, now free for new code: (start, end, checksum).
# Row texts, the settings row item with its drawing, choice texts, a tick for an item that does not exist,
# and the colours of row items in both opening routines.
OWNED = (
    (0x0201BE90, 0x0201C25C, '4e3bfc2eae4bf83399e21190b54412920713d837ed29786fd1788d36c935d416'),
    (0x02010730, 0x020107D4, 'b3cf499c0b4ce52973997b3c65b9f71073d3b9a757264bc8095ae4760231f2ad'),
    (0x02010564, 0x02010598, '8793bfcd29054ab14ce598a8bad1756e6bedbdc31df6af3e4972aa7f17242ff2'),
    (0x02010B9C, 0x02010BD0, '697abeced67538cfb1df48e3998246771907fc71c9dd74966d285e5c7e49800b'),
    (0x02010608, 0x02010730, '1f2ff5a5da04fe514d1b4d17b2eb86ab3df19f00dc495e30dd8b0221602a7bdc'),
    (0x02010958, 0x020109BC, '1e30136d463bb016aeb663e3edf60c148e4cb9396760a64f6809ee65c581e200'),
)
# The code and tables of five windows that nothing opens: factory reset, two for deleting, format, and a menu
# 'Memory / PC Camera / Video'. Only their own tables point to them, and nothing points to those.
MORE_OWNED = (
    (0x0200F37C, 0x02010328, '721bfd36ddef2f280c33f32f85d622462f6a485d258709e14028ac1efc5e22a4'),
    (0x02011168, 0x02011460, '9311504d026b55bda2f5169ac7de36125c4c2b2be7015e088b7d8a2301770726'),
    (screens.EVENTS[1], 0x02083994, 'ce991dad5e2ebb765aaded324cc09865476c23a2fd7da293eff256e96379a8e7'),
)
EVENT_ROOM = (*screens.EVENTS, '15b170bf68d57eceac12cf84f0ba70bdb869576e060ad44a7561f5d6d3b4afa6')
# The routine that asks for a page's words must still hold the list in r14 when it does.
ASKS = (0x0201B190, 0x0201B488, 'dc480de116f14e5d890e84196149c2d9982063258c593bb56890da3d1d44d217')


def routines(parts, at):
    out = {}
    for write in (routine for part in parts for routine in part.ROUTINES):
        a = Routine(write.__name__, at)
        write(a)
        out[write.__name__] = a.finish()
    return out


def assemble(at):
    """{name: code or data} of version 9's look, as it must be with everything at the addresses in `at`."""
    return routines(PARTS, at) | {'ramps': shared_data()}


def assemble_more(at):
    """The same for what came later."""
    data = {'more_ramps': more_shared_data()} | screens.tables(at) | video_stamp.tables(at)
    return routines(MORE_PARTS, at) | data


def place(parts, rooms):
    """Give each part a place: biggest first, in the first room it fits. Also gives each room's end of use."""
    ends, at = [start for start, _ in rooms], {}
    for part in sorted(parts, key=lambda p: -len(parts[p])):
        size = len(parts[part])
        i = next((i for i, (_, end) in enumerate(rooms) if ends[i] + size <= end), None)
        assert i is not None, f'{part} ({size} bytes) does not fit'
        at[part] = ends[i]
        ends[i] += size
    return at, ends


@cache
def placed():
    """Where each routine goes, and the room left after the filters. Sizes do not depend on addresses.

    What came later has rooms of its own, so version 9's look stays where it was. While an update is being
    written, old and new code can then work together."""
    room = filters.room()
    at, ends = place(assemble({}), [(start, end) for start, end, _ in OWNED] + [room])
    more, _ = place(assemble_more({}), [(start, end) for start, end, _ in MORE_OWNED])
    return at | more, (ends[-1], room[1])


def addresses():
    return placed()[0]


def free_room():
    """Unused memory for a later addition: (start, end)."""
    return placed()[1]


def hooks():
    """{address: (old instruction, new instruction)}"""
    at = addresses()
    return {a: change for part in (*PARTS[1:], *MORE_PARTS) for a, change in part.hooks(at).items()}


def patch(d):
    for start, end, sha in (*OWNED, *MORE_OWNED, EVENT_ROOM, ASKS):
        found = hashlib.sha256(d[start - BASE : end - BASE]).hexdigest()
        assert found == sha, f'code at {start:#x} is not the expected one'
    start, end = filters.room()
    assert not any(d[start - BASE : end - BASE]), 'the room after the filters is in use'
    out = bytearray(messages.set_layout(messages.set_layout(labels.set_labels(d)), screens.ROWS))
    at = addresses()
    for name, data in (assemble(at) | assemble_more(at)).items():
        out[at[name] - BASE : at[name] - BASE + len(data)] = data
    for address, (old, new) in hooks().items():
        found = struct.unpack_from('<I', d, address - BASE)[0]
        assert found == old, f'unexpected instruction at {address:#x}: {found:08x}'
        struct.pack_into('<I', out, address - BASE, new)
    screens.held_buttons(bytes(out), out)
    return bytes(out)
