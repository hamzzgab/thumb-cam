#!/usr/bin/env python3
"""Write one approved change to the camera, or put the original back.

  write.py CHOICE          check only, writes nothing
  write.py CHOICE WRITE    really write

update: the newest version (the README says what is in it).
undo-update: puts back the version that was on the camera before this one.
undo-light: only makes the screen fully bright for good. Needs no screen; its row stays, without effect.
undo-fun: only takes Fun out of the Mode button; photo, video and playback stay as they are.
undo-screens: only puts back the original layouts, lists, filters, photo date and Fun (they go together).
undo-space: only puts back the original 'photos left' number.
undo-words: only puts back the original menu words.
undo-video: only puts back the original dim-light speed (12.5 a second, brighter).
undo-quality: only puts back the original photo compression.
restore: puts back everything, car pictures included.
"""

import os
import struct
import sys

import backup as B
import build
import rw_payload
import screen_light
from firmware import BLOCK, PROGRAM, NoBackup, changed_blocks, remember, written

SCREENS, QUALITY, SPACE = [0xB1000, 0xB2000, 0xB3000, 0xB4000], [0x6E000], [0xA000]
WORDS, VIDEO = [0xBC000, 0xBD000], [0x8B000]
# Written in this order: new code and layouts, then what uses them. Undone the other way
# round. This way the screens keep working if the update from the version before is cut off.
LAYOUT = [0x4B000, 0x12000, 0x86000, 0x17000, 0x85000, 0x11000, 0x10000, 0x4C000, 0x84000]
FUN = [0x9000]  # only the Mode button; the code it leads to is in 0x4C000
LAYOUT += [0xC000, 0xF000, 0x1E000, 0x1F000, 0x47000, 0x48000, *FUN]
ICONS = [0xA2000, 0xA3000, 0xA4000, 0xA5000, 0xA8000, 0xA9000]
ICONS += [0xAB000, 0xAC000, 0xAD000, 0xAE000, 0xAF000, 0xB0000]
# Letters and icons go first, because the code in LAYOUT draws with them.
# The screen light's own code, and what the settings call in it. It comes first and goes last, because the
# screen's driver in 0x17000 uses it. A trial version had something else here; that also has to go first.
LIGHT = [0x13000]
GROUPS = {'update': LIGHT + SCREENS + ICONS + WORDS + SPACE + QUALITY + VIDEO + LAYOUT}
PREVIOUS, NO_LIGHT = 'undo-update', 'undo-light'
UNDO = {
    PREVIOUS: LAYOUT[::-1] + ICONS + SCREENS + LIGHT,
    'undo-screens': LAYOUT[::-1] + LIGHT,
    'undo-fun': FUN,
    NO_LIGHT: [0x17000, *LIGHT],
    'undo-space': SPACE,
    'undo-words': WORDS,
    'undo-video': VIDEO,
    'undo-quality': QUALITY,
    'restore': LAYOUT[::-1] + LIGHT + SPACE + QUALITY + VIDEO + ICONS + SCREENS + WORDS,
}
SCRATCH = 0xE0000  # 64 KB of empty storage, used to prove an erase clears only 4 KB
FIXED = PROGRAM  # above this the camera keeps its own settings
PAGE = 256  # most bytes the chip programs at a time
BLANK = b'\xff' * BLOCK
IDENTIFY, READ, PROGRAM, ERASE = 0, 1, 2, 3


class Flash:
    """The camera's storage chip, reached through the helper in its memory."""

    def __init__(self, bot):
        self.bot = bot

    def window(self, start, end):
        """Load the helper. It refuses writes outside this range by itself."""
        B.load_helper(self.bot, rw_payload.build(window=(start, end)))

    def run(self, command, address, n=0, data=b''):
        body = data if command == PROGRAM else bytes(n)
        head = struct.pack('<7I', rw_payload.MAGIC, 1, command, address, n, 1, 0)
        status = B.run_helper(self.bot, head + body)
        if status:
            raise RuntimeError(f'command {command} failed at 0x{address:x} (status {status})')
        return self.bot.rom_read(B.REQ + 28, n) if command in (IDENTIFY, READ) else b''

    def read(self, address, n):
        return b''.join(self.run(READ, address + o, min(B.STEP, n - o)) for o in range(0, n, B.STEP))

    def erase(self, address):
        self.run(ERASE, address)

    def put(self, address, data):
        self.erase(address)
        if self.read(address, BLOCK) != BLANK:
            raise RuntimeError(f'0x{address:x} did not erase')
        for o in range(0, BLOCK, PAGE):
            if data[o : o + PAGE] != BLANK[:PAGE]:
                self.run(PROGRAM, address + o, PAGE, data[o : o + PAGE])
        if self.read(address, BLOCK) != data:
            raise RuntimeError(f'0x{address:x} did not verify')


def prove_erase_size(f):
    f.window(SCRATCH, SCRATCH + 0x10000)
    if f.read(SCRATCH, 0x10000) != BLANK * 16:
        raise RuntimeError('test area is not empty')
    mark = b'\xa5' * PAGE
    for a in (SCRATCH, SCRATCH + BLOCK):
        f.run(PROGRAM, a, PAGE, mark)
    f.erase(SCRATCH)
    ok = f.read(SCRATCH, BLOCK) == BLANK and f.read(SCRATCH + BLOCK, PAGE) == mark
    f.erase(SCRATCH + BLOCK)
    if not ok or f.read(SCRATCH, 2 * BLOCK) != BLANK * 2:
        raise RuntimeError('erase test failed; nothing important was touched')


def version_before(new, earlier):
    for version in reversed(earlier):
        if version != new:
            return version
    raise RuntimeError('no earlier version is saved here; use restore to go back to the original')


def wanted_blocks(stock, new, earlier, group):
    """What each block of this group should hold afterwards, in writing order."""
    if group in GROUPS:
        source, blocks = new, GROUPS[group]
    elif group == PREVIOUS:
        source, blocks = version_before(new, earlier), UNDO[group]
    elif group == NO_LIGHT:
        source, blocks = build.without(screen_light), UNDO[group]
    else:
        source, blocks = stock, UNDO[group]
    return {a: source[a : a + BLOCK] for a in blocks}


def check_contents(live, known, may_differ):
    """Stop unless every block is one of our own versions or about to be put back."""
    for a in range(0, FIXED, BLOCK):
        ours = any(live[a : a + BLOCK] == version[a : a + BLOCK] for version in known)
        if not ours and a not in may_differ:
            raise RuntimeError(f'the camera differs from the backup at 0x{a:x}; nothing written')


def write_block(f, a, want, old):
    """Write one block, try once more if that fails, then try to put the old contents back."""
    for data, name in ((want, 'new'), (want, 'new, retry'), (old, 'previous')):
        try:
            f.window(a, a + BLOCK)
            f.put(a, data)
        except RuntimeError as e:
            print(f'0x{a:x}: {e}')
            continue
        print(f'0x{a:x}: {name} data written and verified')
        return data is want
    print('DO NOT UNPLUG OR TURN OFF THE CAMERA. Report this text.')
    return False


def apply(f, stock, new, earlier, group, commit):
    """Return True if every target block ends up as wanted."""
    targets = wanted_blocks(stock, new, earlier, group)
    f.window(SCRATCH, SCRATCH + BLOCK)
    if f.run(IDENTIFY, 0, 3) != B.CHIP:
        raise RuntimeError('unexpected storage chip')
    live = f.read(0, FIXED)
    known = (stock, new, *earlier, build.without(screen_light))
    check_contents(live, known, targets if group in UNDO else ())
    todo = [a for a in targets if live[a : a + BLOCK] != targets[a]]
    print('Camera contents are as expected. Blocks to write:', [hex(a) for a in todo] or 'none')
    if not todo:
        return True
    if not commit:
        print('CHECK ONLY: nothing was written.')
        return True
    prove_erase_size(f)
    print('Erase test passed.')
    return all(write_block(f, a, targets[a], live[a : a + BLOCK]) for a in todo)


def keep(new):
    """Save what is on the camera now, for the next update and its undo."""
    path = remember(new)
    if path:
        B.give_to_user(path)


def main():
    args = sys.argv[1:]
    if not args or args[0] not in (*GROUPS, *UNDO) or args[1:] not in ([], ['WRITE']):
        sys.exit(__doc__)
    if os.geteuid():
        sys.exit('Run this with sudo.')
    stock, new = build.build()
    if changed_blocks(stock, new) != sorted(LIGHT + SPACE + LAYOUT + VIDEO + ICONS + SCREENS + WORDS):
        sys.exit('Unexpected changes in the build. Stopped.')
    B.unmount()
    bot = B.enter_loader()
    ok = apply(Flash(bot), stock, new, written(), args[0], args[1:] == ['WRITE'])
    if ok:
        bot.release()
    print('FINISHED OK. Unplug the camera, then turn it off and on.' if ok else 'NOT FINISHED.')
    if ok and args[0] in GROUPS and args[1:]:
        keep(new)
    sys.exit(not ok)


if __name__ == '__main__':
    try:
        main()
    except NoBackup as e:
        sys.exit(f'{e}\nNothing was sent to the camera.')
    except (B.USBError, RuntimeError) as e:
        sys.exit(f'\nStopped: {e}\nLeave the camera plugged in and report this text.')
