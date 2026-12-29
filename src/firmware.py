"""The firmware files on this Mac: the original backup, every version written so far, and their layout."""

import hashlib
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUPS = ROOT / 'firmware'  # one folder per backup, made by backup.py
PROGRAM = 0xD7000  # above this each camera keeps its own settings
PROGRAM_SHA = '52184e5c10711cbb98dce95684e298e9071a962581ce9c007237cfbfaa9dc9f1'
VERSIONS = ROOT / 'new-firmware'
VERSION_SHAS = {  # what each one changed is in the README
    1: 'd49fd955ce53d1a30467544c5cf0e45f62010556cc779c6a864ffd21efa32cfc',
    2: '7ccdcb4d5c6157545b9b49c3f5bf94b7abd9a0a9b3baa59dcd42477127c5a0f3',
    3: 'c7a011c6514d4adcf637312a55cabcb14fe3da3dd249c25148e6f524b3fffd18',
    4: '35c3afd7e9bb52537a6feff1a6c17d5da28d7d67a9278b853fcfd7d7f432d06f',
    5: '8c7ec32efa0fe5f5f49e383328e8a9e7b06fdcbbb2dd7a7136ffe9f2738a8e6a',
    6: '1f6b9fafc88de2ab3af5f299e14108673219a1047778cec7911bc9b302cc102c',
    7: '374282070813e7560dbc3177dbfb0c982d0693cadb31cd5ea76e8df63c50516b',
    8: 'd37ee0f231c46a4de49b47f9792696621ae6e41ab21bc6d28dbc8ec51faac558',
    9: 'e32cbbdad9548a96586b499eb6e2ed226bf7f47c3489bf978c37b49a757f24e5',
    10: 'b67d57818b2282fe0b1b4eaa22731605d227e3f8e615b583682eb3e4c1e13dfd',
    11: '9d99a84bc2ea430912fe1ca39875f287a02b0148ae7ad33e339831aeae7eacb4',
}
BASE = 0x01FFDC00  # memory address = place in the file + this
BLOCK = 4096  # the storage chip erases this much at a time
TABLE = 0x8C200  # resource list: pictures, icons, colours, letters, words


class NoBackup(Exception):
    """There is no usable copy of the camera's firmware on this computer."""


def read_checked(path, sha):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == sha, f'{path.name} has changed'
    return data


def original():
    """The camera's own firmware, from the oldest backup. Its program must be exactly the one we know."""
    folders = sorted(BACKUPS.glob('*/copy1.bin'))
    if not folders:
        raise NoBackup('No backup of the camera yet. Make one with src/backup.py.')
    data = folders[0].read_bytes()
    if data != folders[0].with_name('copy2.bin').read_bytes():
        raise NoBackup(f'The two copies in {folders[0].parent} differ. Make a new backup.')
    if hashlib.sha256(data[:PROGRAM]).hexdigest() != PROGRAM_SHA:
        raise NoBackup('This camera has different firmware. These changes are not for it.')
    return data


def version(number):
    path = VERSIONS / f'version{number}.bin'
    if not path.exists():
        raise NoBackup(f'Version {number} is not saved here.')
    return read_checked(path, VERSION_SHAS[number])


def extras():
    """Versions this computer wrote that are not in the list above, oldest first."""
    for path in sorted(VERSIONS.glob('written-*.bin')):
        data = path.read_bytes()
        assert fingerprint(data) in path.name, f'{path.name} has changed'
        yield data


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()[:12]


def written():
    """Every version that has been on the camera, oldest first."""
    saved = [version(n) for n in VERSION_SHAS if (VERSIONS / f'version{n}.bin').exists()]
    return saved + [d for d in extras() if d not in saved]


def remember(data):
    """Keep a version that was written, so later updates and undo know it. Returns the new file or None."""
    if data in written():
        return None
    number = len(list(VERSIONS.glob('written-*.bin'))) + 1
    path = VERSIONS / f'written-{number:03}-{fingerprint(data)}.bin'
    VERSIONS.mkdir(exist_ok=True)
    path.write_bytes(data)
    return path


def slot(d, i):
    """Place and size of one resource."""
    off, size = struct.unpack_from('<II', d, TABLE + 8 * i)
    return TABLE + off, size


def changed_blocks(old, new):
    return [a for a in range(0, len(old), BLOCK) if old[a : a + BLOCK] != new[a : a + BLOCK]]


def rgb565(colour):
    red, green, blue = colour
    return (red >> 3) << 11 | (green >> 2) << 5 | blue >> 3


def rgba(value):
    """A colour from the camera's list as red, green, blue, opacity."""
    red, green, blue = value >> 11 & 31, value >> 5 & 63, value & 31
    return red * 255 // 31, green * 255 // 63, blue * 255 // 31, (value >> 16 & 31) * 255 // 31


def colours(d):
    return [rgba(v) for v in struct.unpack_from('<256I', d, slot(d, 6)[0])]
