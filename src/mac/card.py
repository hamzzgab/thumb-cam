"""Copy new photos and videos from the camera's card. The card is only read."""

import filecmp
import os
import shutil
from pathlib import Path

from mac.files import Problem, check_outside_repo, is_media, natural, new_file, numbered

KINDS = {'.jpg', '.jpeg', '.avi', '.gif', '.mov', '.mp4', '.wav'}
VOLUMES = Path('/Volumes')
PIECE = 1 << 20


def media_folders(card):
    """Where this card keeps its pictures: PHOTO and VIDEO on this camera, DCIM on most others."""
    own = [card / name for name in ('PHOTO', 'VIDEO') if (card / name).is_dir()]
    return own if len(own) == 2 else [card / 'DCIM'] if (card / 'DCIM').is_dir() else []


def find_card(chosen=None, volumes=VOLUMES):
    """The plugged-in card: the one volume with a camera's picture folders."""
    if chosen:
        card = Path(chosen).expanduser()
        if not card.is_dir():
            raise Problem(f'No card at {card}.')
        return card
    cards = [v for v in volumes.iterdir() if not v.is_symlink() and media_folders(v)]
    if not cards:
        raise Problem(
            'No camera card found. Plug the camera in, wait for its disk to appear, then try again.'
        )
    if len(cards) > 1:
        names = ', '.join(str(c) for c in cards)
        raise Problem(f'More than one card found: {names}. Choose one with --card.')
    return cards[0]


def media_on(card):
    roots = media_folders(card) or [card]

    def stop(error):  # by default a folder that cannot be opened would be skipped in silence
        raise error

    names = (
        Path(folder) / n for root in roots for folder, _, files in os.walk(root, onerror=stop) for n in files
    )
    return sorted((p for p in names if is_media(p, KINDS)), key=natural)


def place_for(source, folder):
    """A free name for this file, or None if the same picture is there already."""
    for path in numbered(folder / source.name):
        if not path.exists():
            return path
        if path.is_file() and filecmp.cmp(source, path, shallow=False):
            return None
    return None


def copy(source, target):
    """Copy one file, read it back, and keep its date."""
    with new_file(target) as out, source.open('rb') as f:
        shutil.copyfileobj(f, out, PIECE)
        out.flush()
        if not filecmp.cmp(source, target, shallow=False):
            raise Problem(f'{source.name} did not copy correctly. Try again.')
    shutil.copystat(source, target)


def import_new(folder, chosen=None, volumes=VOLUMES):
    """Copy what is not in `folder` yet; return the number copied and the number already there."""
    folder = check_outside_repo(folder)
    found = media_on(find_card(chosen, volumes))
    if not found:
        raise Problem('There are no photos or videos on the card.')
    folder.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source in found:
        target = place_for(source, folder)
        if target is None:
            continue
        if shutil.disk_usage(folder).free < source.stat().st_size:
            raise Problem(f'The disk is full. Copied {copied} files; {source.name} and later ones are left.')
        copy(source, target)
        copied += 1
    return copied, len(found) - copied
