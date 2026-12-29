"""Finding pictures and saving results safely: nothing that exists is ever overwritten."""

import errno
import re
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

REPO = Path(__file__).resolve().parent.parent.parent
HOME = Path.home() / 'Pictures/Thumb Camera'  # where imports and results go unless told otherwise
PHOTOS = {'.jpg', '.jpeg', '.png'}
CLIPS = {'.avi'}


class Problem(Exception):
    """Something the user has to know; shown as one short message."""


def explain(error):
    """A system error in plain words."""
    if error.errno in (errno.ENOSPC, errno.EDQUOT):
        return 'The disk is full. The unfinished file was removed.'
    if error.errno in (errno.EACCES, errno.EPERM):
        return f'macOS does not allow access to {error.filename}.'
    if error.errno in (errno.EIO, errno.ENXIO, errno.ENODEV):
        return 'The card or disk stopped answering. Plug it in again and repeat the command.'
    return str(error)


def natural(path):
    """Sorting key that puts photo 9 before photo 10."""
    parts = re.split(r'(\d+)', path.name.lower())
    return [(int(p), '') if p.isdigit() else (-1, p) for p in parts], str(path)


def is_media(path, kinds):
    hidden = path.name.startswith('.')  # macOS leaves '._name' files on cards
    return path.suffix.lower() in kinds and not hidden and path.is_file() and not path.is_symlink()


def find(inputs, kinds=PHOTOS):
    """The chosen files, with folders opened up. Files keep the given order, folders are sorted by number."""
    found = []
    for item in map(Path, inputs):
        if not item.exists():
            raise Problem(f'Not found: {item}')
        found += (
            sorted((p for p in item.iterdir() if is_media(p, kinds)), key=natural)
            if item.is_dir()
            else [item]
        )
    if not found:
        raise Problem('No photos found there.')
    return found


def check_outside_repo(path):
    """Personal pictures must never end up in the repository."""
    path = Path(path).expanduser().resolve()
    if any(p.exists() and p.samefile(REPO) for p in (path, *path.parents)):
        raise Problem(f'Choose a folder outside {REPO}: personal pictures stay out of the project.')
    return path


def numbered(path):
    """The path itself, then name-2, name-3 and so on."""
    yield path
    n = 2
    while True:
        yield path.with_name(f'{path.stem}-{n}{path.suffix}')
        n += 1


def output(chosen, default):
    """Where to save. A chosen name must be free; the default moves on to the next free number."""
    if chosen:
        path = check_outside_repo(chosen)
        if path.exists():
            raise Problem(f'{path} already exists. Choose another name.')
        return path
    return next(p for p in numbered(check_outside_repo(HOME / 'Made' / default)) if not p.exists())


@contextmanager
def new_file(path):
    """Open a file that must not exist yet. If writing fails, only this new file is removed."""
    path = check_outside_repo(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        f = path.open('xb')
    except FileExistsError:
        raise Problem(f'{path} already exists. Nothing was changed.') from None
    try:
        with f:
            yield f
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def load(path, longest=None):
    """One photo, upright and in colour, at most `longest` dots wide or high. None if it cannot be read."""
    try:
        with Image.open(path) as im:
            if longest:
                im.draft('RGB', (longest, longest))  # much faster for big photos
            im = ImageOps.exif_transpose(im).convert('RGB')
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as error:
        if isinstance(error, OSError) and error.errno and error.errno != errno.EINVAL:
            raise
        return None
    if longest:
        im.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    return im


def readable(paths, least=1):
    """Leave out damaged photos, say which, and stop if too few remain."""
    good = []
    for path in paths:
        if load(path, 64) is None:
            print(f'Skipped {path.name}: it cannot be read.')
        else:
            good.append(path)
    if len(good) < least:
        raise Problem(f'This needs at least {least} readable photos; found {len(good)}.')
    return good


def even(size):
    """Video needs even widths and heights."""
    return tuple(max(2, v // 2 * 2) for v in size)


def frames(paths, longest):
    """Photos one at a time, all in the shape of the first."""
    size = None
    for path in paths:
        im = load(path, longest)
        if im is None:
            raise Problem(f'{path.name} can no longer be read.')
        size = size or even(im.size)
        yield im if im.size == size else ImageOps.fit(im, size, Image.Resampling.LANCZOS)
