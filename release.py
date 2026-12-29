#!/usr/bin/env python3
"""Everything a release needs. Never talks to the camera, and never publishes anything by itself.

release.py next NAME [TEXT]   print the version that merging a pull request with this name and text releases
release.py public FOLDER      make a copy that may be shared: our code, without the camera maker's firmware
"""

import io
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
MAJOR, MINOR, PATCH = 0, 1, 2
STEPS = {  # what each kind of change does to the version
    'feat': MINOR,
    'fix': PATCH,
    'perf': PATCH,
    'revert': PATCH,
    **dict.fromkeys(('docs', 'style', 'refactor', 'test', 'build', 'ci', 'chore')),
}
PRIVATE = ('firmware/', 'new-firmware/', 'docs/mockups/', 'CLAUDE.md', '.claude/')  # never copied
KINDS = {'.py', '.fun', '.md', '.txt', '.toml', '.yml', '.html', '.png', '.gif', '.jpg', ''}  # no others
PERSONAL = re.compile(rb'/Users/\w|/home/\w|[\w.+-]+@(gmail|icloud|outlook|hotmail|yahoo)\.')
PIECE = 48  # this many equal bytes in a row count as copied firmware
IGNORED = '\n# the maker owns the firmware, so these stay on your computer\nfirmware/\nnew-firmware/\n'


def numbers(tag):
    """v9 and v9.0.0 are the same version."""
    parts = [int(n) for n in tag[1:].split('.')]
    return (*parts, 0, 0)[:3]


def next_tag(title, body, tags):
    """The version that merging a pull request releases, or None (conventionalcommits.org and semver.org)."""
    found = re.match(r'(\w+)(?:\([^()]+\))?(!)?: \S', title)
    if not found or found[1] not in STEPS:
        raise ValueError(f'Start the name with one of {", ".join(STEPS)}, such as "feat: add a timer".')
    breaking = found[2] or re.search(r'^BREAKING[ -]CHANGE: ', body, re.M)
    step = MAJOR if breaking else STEPS[found[1]]
    if step is None:
        return None
    released = [numbers(t) for t in tags if re.fullmatch(r'v\d+(\.\d+\.\d+)?', t)]
    last = max(released, default=(0, 0, 0))
    return 'v' + '.'.join(map(str, (*last[:step], last[step] + 1, 0, 0)[:3]))


def git(*command):
    """What git answers, line by line."""
    done = subprocess.run(['git', *command], cwd=ROOT, capture_output=True, check=True, text=True)
    return done.stdout.splitlines()


def shared_files():
    """The files under version control that may be shared."""
    return [name for name in git('ls-files') if not name.startswith(PRIVATE)]


def plain_picture():
    """An empty picture. Its tables are in every JPEG file, also in those the maker made."""
    out = io.BytesIO()
    Image.new('RGB', (160, 80)).save(out, 'JPEG', quality=90, subsampling=2)
    return out.getvalue()


def firmware_pieces():
    """Every distinctive piece of the maker's firmware."""
    found, common = set(), plain_picture()
    for path in ROOT.glob('firmware/*/copy1.bin'):
        data = path.read_bytes()
        places = range(0, len(data) - PIECE + 1, PIECE)
        found |= {p for at in places if len(set(p := data[at : at + PIECE])) > PIECE // 4 and p not in common}
    return found


def problems(name, data, pieces):
    """Why this file may not be shared."""
    if Path(name).suffix not in KINDS:
        yield 'unexpected kind of file'
    if PERSONAL.search(data):
        yield 'holds a personal address or folder'
    written = [data, *(bytes.fromhex(h.decode()) for h in re.findall(rb'(?:[0-9a-fA-F]{2}){48,}', data))]
    if any(d[at : at + PIECE] in pieces for d in written for at in range(len(d) - PIECE + 1)):
        yield "holds a piece of the maker's firmware"


def make_public(folder):
    """Copy what may be shared into a new folder. Copies nothing if any file has a problem."""
    folder = Path(folder).resolve()
    if folder.exists() or folder.is_relative_to(ROOT):
        raise ValueError('Choose a new folder outside this one.')
    pieces, names = firmware_pieces(), shared_files()
    if not pieces:
        raise ValueError('The backup is needed here, to check that none of it is shared.')
    bad = [f'{n}: {why}' for n in names for why in problems(n, (ROOT / n).read_bytes(), pieces)]
    if bad:
        raise ValueError('Not shared:\n  ' + '\n  '.join(bad))
    for name in names:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, folder / name)
    with (folder / '.gitignore').open('a') as f:
        f.write(IGNORED)
    return names


def main(args):
    if len(args) not in (2, 3) or args[0] not in ('next', 'public') or (args[0] == 'public' and args[2:]):
        sys.exit(__doc__)
    try:
        if args[0] == 'next':
            print(next_tag(args[1], ''.join(args[2:]), git('tag')) or '')
        else:
            print(f'{len(make_public(args[1]))} files copied to {args[1]}. Nothing was published.')
    except ValueError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv[1:])
