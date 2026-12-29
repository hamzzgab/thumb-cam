"""Videos, boomerangs, steady hyper-lapses and looks, checked on made-up pictures with known answers."""

import io
import struct
import subprocess
from pathlib import Path

import pytest

pytest.importorskip('numpy')
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from mac import align, cli, clips, files, hyperlapse, look, loops, movie

SIZE = (640, 480)


def flat(level, size=(64, 48)):
    return Image.new('RGB', size, (level,) * 3)


def jpeg(im):
    data = io.BytesIO()
    im.save(data, 'JPEG', quality=95)
    return data.getvalue()


def chunk(tag, body):
    return tag + struct.pack('<I', len(body)) + body + b'\0' * (len(body) & 1)


def clip(path, levels):
    """A clip as the camera saves it: 30 slots a second, None is an empty one, with sound in between."""
    pictures = b''.join(
        chunk(b'00dc', b'' if v is None else jpeg(flat(v))) + chunk(b'01wb', b'snd') for v in levels
    )
    head = chunk(b'LIST', b'hdrl' + chunk(b'avih', struct.pack('<14I', 33333, *[0] * 13)))
    path.write_bytes(
        b'RIFF' + bytes(4) + b'AVI ' + head + chunk(b'LIST', b'movi' + pictures) + chunk(b'idx1', b'')
    )
    return path


def pictures_in(mov):
    """Every JPEG in a .mov, found through its own index."""
    d = mov.read_bytes()
    at = d.index(b'stsz') + 12
    count = struct.unpack_from('>I', d, at)[0]
    sizes = struct.unpack_from(f'>{count}I', d, at + 4)
    places = struct.unpack_from(f'>{count}Q', d, d.index(b'co64') + 12)
    return [Image.open(io.BytesIO(d[p : p + n])).convert('RGB') for p, n in zip(places, sizes, strict=True)]


def levels(mov):
    return [round(np.asarray(im).mean() / 10) for im in pictures_in(mov)]


def test_boomerang_clip_goes_forward_then_back(tmp_path):
    source = clip(tmp_path / 'MOV1.AVI', [10, None, 40, None, 80, None, 120, None, 200, None])
    before = source.read_bytes()
    out = tmp_path / 'b.mov'
    assert cli.main(['boomerang', str(source), '--loops', '2', '--out', str(out)]) == 0
    once = [1, 4, 8, 12, 20, 12, 8, 4]
    assert levels(out) == [*once, *once, 1]
    d = out.read_bytes()
    assert movie.CLOCK / struct.unpack_from('>I', d, d.index(b'stts') + 16)[0] == pytest.approx(15, abs=0.01)
    assert source.read_bytes() == before


def test_boomerang_gif_and_chosen_stretch(tmp_path):
    source = clip(tmp_path / 'MOV1.AVI', [10] * 30 + [100] * 15 + [200] * 15)
    path, count = loops.make_boomerang([str(source)], tmp_path / 'b.gif', start=1.0, seconds=1.0)
    assert count == 58
    with Image.open(path) as im:
        assert np.asarray(im.convert('L')).mean() == pytest.approx(100, abs=4)


def test_broken_clips(tmp_path):
    source = clip(tmp_path / 'MOV1.AVI', [10, 60, 110, 160])
    whole = source.read_bytes()
    source.write_bytes(whole[:-600])  # cut off in the last picture
    assert len(clips.read_clip(source)[0]) == 3
    for bad in (b'', b'RIFF', whole[:60], b'hello' * 50):
        source.write_bytes(bad)
        with pytest.raises(files.Problem):
            clips.read_clip(source)


def test_timelapse_keeps_order_and_shape(tmp_path):
    for i, level in enumerate((10, 60, 110)):
        flat(level, (101, 75) if i else (103, 77)).save(tmp_path / f'P{i}.png')
    out = tmp_path / 't.mov'
    loops.make_timelapse([str(tmp_path)], out)
    assert levels(out) == [1, 6, 11] and {im.size for im in pictures_in(out)} == {(102, 76)}


@pytest.mark.skipif(not Path(movie.CONVERTER).exists(), reason='needs the video converter of macOS')
def test_the_mac_can_play_and_convert_the_video(tmp_path):
    for i in range(12):
        flat(20 * i, SIZE).save(tmp_path / f'P{i}.png')
    path, count = loops.make_timelapse([str(tmp_path)], tmp_path / 't.mp4')
    told = subprocess.run(['/usr/bin/avmediainfo', path], capture_output=True, text=True).stdout
    assert count == 12 and 'avc1' in told and '640' in told, told


def test_wrong_ending(tmp_path, capsys):
    source = clip(tmp_path / 'MOV1.AVI', [10, 60])
    assert cli.main(['boomerang', str(source), '--out', str(tmp_path / 'a.txt')]) == 1
    assert '.gif, .mp4 or .mov' in capsys.readouterr().err


def scene(seed=1):
    """A made-up street, much bigger than one photo."""
    rng = np.random.default_rng(seed)
    im = Image.new('RGB', (1600, 1200), (150, 180, 210))
    draw = ImageDraw.Draw(im)
    for _ in range(500):
        x, y = rng.uniform((0, 0), im.size)
        w, h = rng.uniform(10, 130, 2)
        colour = tuple(int(c) for c in rng.integers(20, 235, 3))
        (draw.rectangle if rng.random() < 0.6 else draw.ellipse)((x, y, x + w, y + h), fill=colour)
    return im


def walk(count, rng):
    """Camera places in the scene: steadily forward, with a shake added. Matrices from photo to scene."""
    places, steady = [], []
    for i in range(count):
        shake = rng.normal(0, 1, 4) * (0.008, 0.015, 9, 9)
        for add, to in ((shake, places), (np.zeros(4), steady)):
            grow, turn = 1.15 * np.exp(-0.01 * i + add[0]), add[1]
            a, b = grow * np.cos(turn), grow * np.sin(turn)
            to.append(np.array([[a, -b, 3 * i + add[2]], [b, a, i + add[3]], [0, 0, 1]]))
    return places, steady


def shoot(view, place, light=1.0):
    middle = np.array([(view.width - 1) / 2, (view.height - 1) / 2])
    corner = np.array([(SIZE[0] - 1) / 2, (SIZE[1] - 1) / 2])
    shift = middle + place[:2, 2] - place[:2, :2] @ (corner + 0.5) + 0.5
    numbers = (*place[0, :2], shift[0], *place[1, :2], shift[1])
    return view.transform(SIZE, Image.Transform.AFFINE, numbers, Image.Resampling.BICUBIC).point(
        lambda v: v * light
    )


@pytest.fixture(scope='module')
def shaky(tmp_path_factory):
    """30 walking photos: two blurred, one unrelated, one darker, and someone walking past."""
    folder, view = tmp_path_factory.mktemp('walk'), scene()
    places, _ = walk(30, np.random.default_rng(3))
    for i, place in enumerate(places):
        im = shoot(view, place, 0.75 if i == 12 else 1)
        ImageDraw.Draw(im).ellipse((20 * i, 300, 20 * i + 70, 470), fill=(30, 30, 40))
        if i in (8, 20):
            im = im.filter(ImageFilter.GaussianBlur(6))
        if i == 15:
            im = shoot(scene(7), place)
        im.save(folder / f'P{i:02}.jpg', quality=88)
    return folder, places


def test_line_up_finds_a_known_move():
    view, (places, _) = scene(), walk(6, np.random.default_rng(5))
    small = [align.detail(shoot(view, p).resize((320, 240), Image.Resampling.LANCZOS)) for p in places]
    for i in range(5):
        move, fit = align.line_up(small[i], small[i + 1])
        true = np.linalg.inv(places[i]) @ places[i + 1]
        true[:2, 2] /= 2  # compared at half size
        assert fit > 0.9 and np.abs(align.matrix(move)[:2, 2] - true[:2, 2]).max() < 0.15
        assert np.abs(align.matrix(move)[:2, :2] - true[:2, :2]).max() < 0.001


def test_unrelated_and_empty_pictures_do_not_line_up():
    here, there = (align.detail(shoot(scene(s), np.eye(3)).resize((320, 240))) for s in (1, 7))
    assert align.line_up(here, there)[1] < hyperlapse.ALIKE
    blank = align.detail(flat(100, (320, 240)))
    assert align.line_up(blank, blank)[1] == 0


def shake_left(places):
    """How far the picture's middle and corners jump against a steady path, in dots (root mean square)."""
    corners = np.array([[0, 0, 1], [300, 220, 1], [-300, 220, 1], [300, -220, 1], [-300, -220, 1]], float).T
    path = np.stack([(p @ corners)[:2].ravel() for p in places])
    jump = path[2:] - 2 * path[1:-1] + path[:-2]
    return float(np.sqrt((jump**2).mean()))


def test_hyperlapse_is_steady_and_leaves_out_bad_photos(shaky):
    folder, places = shaky
    todo, size = hyperlapse.plan(files.find([folder]))
    assert (todo.blurred, todo.lost) == ([8, 20], [15])
    assert todo.keep == [i for i in range(30) if i not in (8, 15, 20)]
    assert todo.zoom >= hyperlapse.KEEP and hyperlapse.crop_zoom(todo.moves, size) == pytest.approx(todo.zoom)
    grow = np.diag([2, 2, 1.0])
    views = [places[i] @ grow @ m @ np.linalg.inv(grow) for i, m in zip(todo.keep, todo.moves, strict=True)]
    before, after = shake_left([places[i] for i in todo.keep]), shake_left(views)
    print(f'shake {before:.1f} dots before, {after:.2f} after, view kept {todo.zoom:.0%}')
    assert after < before / 8


def test_hyperlapse_pictures_have_no_empty_edges(shaky, tmp_path, capsys):
    assert cli.main(['hyperlapse', str(shaky[0]), '--out', str(tmp_path / 'h.mov')]) == 0
    assert 'P08.jpg: too blurred' in capsys.readouterr().out
    shown = pictures_in(tmp_path / 'h.mov')
    assert len(shown) == 27 and {im.size for im in shown} == {SIZE}
    for im in shown:
        a = np.asarray(im).max(2)
        assert all((edge < 6).mean() < 0.02 for edge in (a[0], a[-1], a[:, 0], a[:, -1]))


def test_photos_of_different_places_are_refused(tmp_path, capsys):
    for i in range(4):
        shoot(scene(20 + i), np.eye(3)).save(tmp_path / f'P{i}.jpg')
    assert cli.main(['hyperlapse', str(tmp_path), '--out', str(tmp_path / 'h.mov')]) == 1
    assert 'do not line up' in capsys.readouterr().err


def test_a_new_place_starts_a_new_stretch():
    here, there = scene(1), scene(7)
    details = [align.detail(shoot(v, np.eye(3)).resize((320, 240))) for v in [here] * 4 + [there] * 4]
    good, lost = hyperlapse.follow(details, range(8))
    assert [[i for i, _ in s] for s in good] == [[0, 1, 2, 3], [4, 5, 6, 7]] and lost == []


def test_cleaning_lowers_noise_but_keeps_edges():
    a = np.zeros((300, 400, 3)) + 90
    a[:, 200:] = 170
    noisy = look.as_image(a + np.random.default_rng(1).normal(0, 5, a.shape))
    out = np.asarray(look.clean(noisy), float)
    assert out[50:250, 20:170].std() < np.asarray(noisy, float)[50:250, 20:170].std() / 2
    assert out[:, 204:210].mean() - out[:, 190:196].mean() > 76


def test_grain_leak_sharpen_and_borders():
    grey = flat(128, (400, 300))
    a = np.asarray(look.grain(grey, 8, np.random.default_rng(1)), float)
    assert 3 < a.std() < 12 and a.mean() == pytest.approx(128, abs=1)
    red, _, blue = np.asarray(look.leak(grey, np.random.default_rng(1)), float).mean((0, 1)) - 128
    assert red > blue + 5
    edge = look.as_image(
        np.repeat(np.where(np.arange(400) < 200, 80.0, 170.0)[None, :, None], 300, 0).repeat(3, 2)
    )
    soft = edge.filter(ImageFilter.GaussianBlur(1))
    steepest = [np.diff(np.asarray(im, float), axis=1).max() for im in (soft, look.sharpen(soft))]
    assert steepest[1] > 1.2 * steepest[0]
    for kind in look.BORDERS:
        framed = look.border(grey, kind)
        assert framed.width > 400 and framed.height > 300
        assert (
            framed.crop((framed.width // 2 - 150, 60, framed.width // 2 + 150, 260)).getextrema()
            == ((128, 128),) * 3
        )


def test_look_keeps_the_date_and_repeats_exactly(tmp_path):
    exif = Image.Exif()
    exif[0x0132], exif[0x0112] = '2026:12:29 18:30:00', 6
    flat(128, (400, 300)).save(tmp_path / 'a.jpg', exif=exif)
    results = [look.make_look([str(tmp_path / 'a.jpg')], tmp_path / n, 'disposable')[0] for n in 'xy']
    assert len({(r / 'a-disposable.jpg').read_bytes() for r in results}) == 1
    with Image.open(tmp_path / 'x/a-disposable.jpg') as im:
        assert (
            im.getexif()[0x0132] == '2026:12:29 18:30:00'
            and 0x0112 not in im.getexif()
            and im.size == (300, 400)
        )
