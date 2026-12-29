"""The Mac tool never harms an original, never overwrites, and says what is wrong. Made-up pictures only."""

import errno
import hashlib
import os
import subprocess
import sys
from itertools import pairwise

import pytest

pytest.importorskip('numpy')
import numpy as np
from PIL import Image, ImageSequence

from mac import card, cli, files, look, movie


def photo(path, seed=0, size=(320, 240)):
    noise = np.random.default_rng(seed).integers(0, 255, (6, 8, 3), 'uint8')
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(noise).resize(size, Image.Resampling.BICUBIC).save(path, quality=90)
    return path


def fingerprint(folder):
    files_in = sorted(p for p in folder.rglob('*') if p.is_file())
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in files_in}


@pytest.fixture
def photos(tmp_path):
    for i in range(1, 6):
        photo(tmp_path / f'in/PHO{i}.JPG', i)
    return tmp_path / 'in'


@pytest.fixture
def plugged_in(tmp_path):
    for i in (9, 10):
        photo(tmp_path / f'volumes/CAM/DCIM/100/PHO{i}.JPG', i)
    (tmp_path / 'volumes/CAM/DCIM/100/._PHO9.JPG').write_bytes(b'macOS leftovers')
    (tmp_path / 'volumes/Other disk').mkdir()
    return tmp_path / 'volumes'


def test_import_copies_only_what_is_new(plugged_in, tmp_path):
    before, target = fingerprint(plugged_in), tmp_path / 'out'
    assert card.import_new(target, volumes=plugged_in) == (2, 0)
    assert fingerprint(target) == {k: v for k, v in before.items() if not k.startswith('.')}
    photo(plugged_in / 'CAM/DCIM/100/PHO11.JPG', 11)
    assert card.import_new(target, volumes=plugged_in) == (1, 2)
    assert card.import_new(target, volumes=plugged_in) == (0, 3)


def test_import_finds_this_cameras_own_folders(tmp_path):
    cam = tmp_path / 'volumes/THUMB CAM'
    photo(cam / 'PHOTO/PHO00001.JPG', 1)
    (cam / 'VIDEO').mkdir()
    (cam / 'VIDEO/MOV00002.AVI').write_bytes(b'a clip')
    (cam / 'TIME.txt').write_text('not a picture')
    photo(tmp_path / 'volumes/Only photos/PHOTO/PHO9.JPG', 9)  # another disk, not a camera
    assert card.import_new(tmp_path / 'out', volumes=tmp_path / 'volumes') == (2, 0)
    assert sorted(f.name for f in (tmp_path / 'out').iterdir()) == ['MOV00002.AVI', 'PHO00001.JPG']


def test_import_keeps_both_when_the_camera_reuses_a_number(plugged_in, tmp_path):
    target = tmp_path / 'out'
    old = photo(target / 'PHO9.JPG', 99).read_bytes()
    assert card.import_new(target, volumes=plugged_in) == (2, 0)
    assert (target / 'PHO9.JPG').read_bytes() == old
    assert (target / 'PHO9-2.JPG').read_bytes() == (plugged_in / 'CAM/DCIM/100/PHO9.JPG').read_bytes()


def test_no_card_two_cards_and_empty_card(plugged_in, tmp_path):
    empty = tmp_path / 'none'
    empty.mkdir()
    with pytest.raises(files.Problem, match='No camera card'):
        card.import_new(tmp_path / 'out', volumes=empty)
    (plugged_in / 'Second/DCIM').mkdir(parents=True)
    with pytest.raises(files.Problem, match='More than one card'):
        card.import_new(tmp_path / 'out', volumes=plugged_in)
    with pytest.raises(files.Problem, match='no photos or videos'):
        card.import_new(tmp_path / 'out', plugged_in / 'Second')


def test_import_stops_before_the_disk_is_full(plugged_in, tmp_path, monkeypatch):
    monkeypatch.setattr(card.shutil, 'disk_usage', lambda _: type('Usage', (), {'free': 10}))
    with pytest.raises(files.Problem, match=r'full. Copied 0'):
        card.import_new(tmp_path / 'out', volumes=plugged_in)
    assert not list((tmp_path / 'out').iterdir())


def test_a_bad_copy_is_noticed_and_removed(plugged_in, tmp_path, monkeypatch):
    monkeypatch.setattr(card.shutil, 'copyfileobj', lambda _source, target, _size: target.write(b'wrong'))
    with pytest.raises(files.Problem, match='did not copy correctly'):
        card.import_new(tmp_path / 'out', volumes=plugged_in)
    assert not list((tmp_path / 'out').iterdir())


def test_full_disk_removes_only_the_unfinished_file(photos, tmp_path, monkeypatch, capsys):
    keep = photo(tmp_path / 'out/keep.jpg').read_bytes()

    def full(*_args, **_more):
        raise OSError(errno.ENOSPC, 'No space left on device')

    monkeypatch.setattr(movie, 'index', full)
    assert cli.main(['timelapse', str(photos), '--out', str(tmp_path / 'out/a.mov')]) == 1
    assert 'disk is full' in capsys.readouterr().err
    assert [p.name for p in (tmp_path / 'out').iterdir()] == ['keep.jpg']
    assert (tmp_path / 'out/keep.jpg').read_bytes() == keep


def test_never_overwrites(photos, tmp_path, capsys):
    taken = tmp_path / 'taken.gif'
    taken.write_bytes(b'mine')
    assert cli.main(['gif', str(photos), '--out', str(taken)]) == 1
    assert 'already exists' in capsys.readouterr().err
    with pytest.raises(files.Problem), files.new_file(taken):
        pass
    assert taken.read_bytes() == b'mine'


def test_default_results_take_the_next_free_name(photos, tmp_path, monkeypatch):
    monkeypatch.setattr(files, 'HOME', tmp_path / 'home')
    for _ in range(2):
        assert cli.main(['gif', str(photos)]) == 0
    assert sorted(p.name for p in (tmp_path / 'home/Made').iterdir()) == ['PHO1-2.gif', 'PHO1.gif']


@pytest.mark.parametrize('way', ['plain', 'link', 'dots'])
def test_refuses_to_save_in_the_repo(photos, tmp_path, way):
    link = tmp_path / 'link'
    link.symlink_to(files.REPO)
    folder = {'plain': files.REPO / 'new', 'link': link / 'new', 'dots': files.REPO / 'src/../new'}[way]
    for args in (
        ['gif', str(photos), '--out', f'{folder}/a.gif'],
        ['look', str(photos), '--clean', '--out', str(folder)],
    ):
        assert cli.main(args) == 1
    with pytest.raises(files.Problem, match='outside'):
        card.import_new(folder, tmp_path)
    assert not (files.REPO / 'new').exists()


def test_damaged_photos_are_skipped_and_named(photos, tmp_path, capsys):
    whole = (photos / 'PHO2.JPG').read_bytes()
    (photos / 'PHO2.JPG').write_bytes(whole[: len(whole) // 2])
    (photos / 'PHO3.JPG').write_bytes(b'not a photo')
    assert cli.main(['gif', str(photos), '--out', str(tmp_path / 'a.gif')]) == 0
    said = capsys.readouterr().out
    assert 'PHO2.JPG' in said and 'PHO3.JPG' in said
    with Image.open(tmp_path / 'a.gif') as im:
        assert im.n_frames == 3


def test_too_few_and_missing_photos(tmp_path, capsys):
    (tmp_path / 'empty').mkdir()
    one = photo(tmp_path / 'one/a.jpg')
    for given, words in (
        (tmp_path / 'empty', 'No photos'),
        (one, 'at least 2'),
        (tmp_path / 'gone', 'Not found'),
    ):
        assert cli.main(['gif', str(given), '--out', str(tmp_path / 'a.gif')]) == 1
        assert words in capsys.readouterr().err


def test_folder_order_follows_the_numbers(tmp_path):
    for n in (10, 9, 100):
        photo(tmp_path / f'PHO{n}.JPG')
    assert [p.stem for p in files.find([tmp_path])] == ['PHO9', 'PHO10', 'PHO100']


def test_every_command_leaves_originals_alone(photos, tmp_path):
    before = fingerprint(photos)
    for command in ('gif', 'boomerang', 'timelapse'):
        assert cli.main([command, str(photos), '--out', str(tmp_path / f'{command}.mov')]) == 0
    cli.main(['hyperlapse', str(photos), '--out', str(tmp_path / 'h.mov')])
    assert (
        cli.main(
            ['look', str(photos), '--style', 'disposable', '--sharpen', '--out', str(tmp_path / 'looks')]
        )
        == 0
    )
    assert fingerprint(photos) == before


def test_look_into_the_originals_folder_adds_files_only(photos):
    before = fingerprint(photos)
    for _ in range(2):
        look.make_look([str(photos / 'PHO1.JPG')], photos, 'film')
    after = fingerprint(photos)
    assert before.items() <= after.items() and set(after) - set(before) == {
        'PHO1-film.jpg',
        'PHO1-film-2.jpg',
    }


def test_gif_really_moves_and_repeats(photos, tmp_path):
    cli.main(['gif', str(photos), '--fps', '4', '--out', str(tmp_path / 'a.gif')])
    with Image.open(tmp_path / 'a.gif') as im:
        assert (im.format, im.n_frames, im.info['loop'], im.info['duration']) == ('GIF', 5, 0, 250)
        shown = [np.asarray(f.convert('RGB'), float) for f in ImageSequence.Iterator(im)]
    assert min(np.abs(a - b).mean() for a, b in pairwise(shown)) > 10


def test_starts_as_a_folder(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    command = [sys.executable, '-B', str(files.REPO / 'src/mac'), 'import', '--card', str(tmp_path / 'gone')]
    done = subprocess.run(command, capture_output=True, text=True, env=env)
    assert done.returncode == 1 and done.stderr.startswith('No card at')
