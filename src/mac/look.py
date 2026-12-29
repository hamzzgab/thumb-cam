"""Clean up photos and add film looks. Every result is a new file."""

import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from mac.files import HOME, Problem, check_outside_repo, find, load, new_file, numbered

BORDERS = ('white', 'instant', 'film')
STYLES = {  # ready-made mixes for `--style`
    'clean': {'clean': True, 'sharpen': True},
    'disposable': {'clean': True, 'grain': 8, 'leak': True},
    'instant': {'clean': True, 'grain': 4, 'border': 'instant'},
    'film': {'clean': True, 'grain': 6, 'border': 'film'},
}


def averages(a, r):
    """Average of the square around each dot, reaching r dots each way."""
    padded = np.pad(a, ((r + 1, r), (r + 1, r)), 'edge').astype(np.float64)
    total = padded.cumsum(0).cumsum(1)
    n = 2 * r + 1
    return ((total[n:, n:] - total[:-n, n:] - total[n:, :-n] + total[:-n, :-n]) / n**2).astype(np.float32)


def flatten_noise(a, r, noise):
    """Smooth flat areas and leave edges alone (a guided filter)."""
    mean = averages(a, r)
    spread = np.maximum(averages(a * a, r) - mean**2, 0)
    keep = spread / (spread + noise**2)
    return averages(keep, r) * a + averages(mean * (1 - keep), r)


def clean(im):
    """Less speckle. Colour speckle is smoothed more, because eyes barely notice soft colour."""
    r = max(2, im.width // 800)
    y, cb, cr = (np.asarray(c, np.float32) for c in im.convert('YCbCr').split())
    parts = flatten_noise(y, r, 5), flatten_noise(cb, 3 * r, 8), flatten_noise(cr, 3 * r, 8)
    layers = [Image.fromarray(np.clip(np.rint(p), 0, 255).astype('uint8')) for p in parts]
    return Image.merge('YCbCr', layers).convert('RGB')


def sharpen(im):
    """Crisper edges, without touching colour or lifting faint speckle."""
    y, cb, cr = im.convert('YCbCr').split()
    y = y.filter(ImageFilter.UnsharpMask(radius=max(1, im.width / 1600), percent=80, threshold=3))
    return Image.merge('YCbCr', (y, cb, cr)).convert('RGB')


def grain(im, strength, rng):
    """Film grain: the same size on any photo, strongest in the middle tones."""
    small = (max(1, min(im.width, 1600)), max(1, round(im.height * min(1, 1600 / im.width))))
    noise = Image.fromarray(rng.normal(0, 1, small[::-1]).astype(np.float32)).resize(
        im.size, Image.Resampling.BICUBIC
    )
    a = np.asarray(im, np.float32)
    light = a.mean(2) / 255
    amount = strength * (0.35 + 2.6 * light * (1 - light))
    return as_image(a + (np.asarray(noise) * amount)[..., None])


def leak(im, rng):
    """Warm light coming in from one side, as through a badly closed camera back."""
    h, w = im.height, im.width
    v, u = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = u / w, v / h
    if rng.random() < 0.5:
        u = 1 - u
    centre, reach = rng.uniform(0.2, 0.8), rng.uniform(0.22, 0.38)
    glow = np.exp(-((u / reach) ** 2) - ((v - centre) / 0.55) ** 2)
    colour = np.array([255, rng.uniform(90, 150), 40], np.float32)
    a = np.asarray(im, np.float32)
    return as_image(255 - (255 - a) * (1 - glow[..., None] * 0.8 * colour / 255))


def film_holes(im, edge):
    """Rounded holes along the top and bottom, like 35 mm film."""
    draw = ImageDraw.Draw(im)
    wide, high = edge * 0.42, edge * 0.5
    count = max(4, round(im.width / (edge * 0.95)))
    for i in range(count):
        x = (i + 0.5) * im.width / count - wide / 2
        for y in ((edge - high) / 2, im.height - (edge + high) / 2):
            draw.rounded_rectangle((x, y, x + wide, y + high), wide / 5, fill=(236, 232, 222))


def border(im, kind):
    """Add a frame around the photo; the photo itself keeps every dot."""
    edge = round(min(im.size) * (0.12 if kind == 'film' else 0.05))
    side = edge // 4 if kind == 'film' else edge
    bottom = edge * 4 if kind == 'instant' else edge
    colour = {'white': (255, 255, 255), 'instant': (246, 243, 235), 'film': (14, 13, 12)}[kind]
    out = Image.new('RGB', (im.width + 2 * side, im.height + edge + bottom), colour)
    if kind == 'film':
        film_holes(out, edge)
    out.paste(im, (side, edge))
    return out


def as_image(a):
    return Image.fromarray(np.clip(np.rint(a), 0, 255).astype('uint8'))


def apply(im, choices, seed):
    """Clean first and frame last, so grain is not smoothed away and frames stay plain."""
    rng = np.random.default_rng(seed)
    steps = (
        ('clean', lambda im, _: clean(im)),
        ('sharpen', lambda im, _: sharpen(im)),
        ('leak', lambda im, _: leak(im, rng)),
        ('grain', lambda im, value: grain(im, value, rng)),
        ('border', border),
    )
    for name, step in steps:
        if choices.get(name):
            im = step(im, choices[name])
    return im


def date_taken(path):
    with Image.open(path) as im:
        kept = Image.Exif()
        for tag in (0x0132, 0x010F, 0x0110):  # date, maker and model; orientation is already applied
            if tag in im.getexif():
                kept[tag] = im.getexif()[tag]
        return kept


def make_look(inputs, folder=None, style=None, seed=0, **choices):
    """Make a new version of each photo; return the folder and how many were made."""
    wanted = {**STYLES.get(style, {}), **{k: v for k, v in choices.items() if v}}
    if not wanted:
        raise Problem('Choose a --style, or at least one of --clean --sharpen --grain --leak --border.')
    folder = check_outside_repo(folder or HOME / 'Made')
    made = 0
    for path in find(inputs):
        im = load(path)
        if im is None:
            print(f'Skipped {path.name}: it cannot be read.')
            continue
        im = apply(im, wanted, seed + zlib.crc32(path.name.encode()))  # same photo, same grain every time
        target = next(p for p in numbered(folder / f'{path.stem}-{style or "look"}.jpg') if not p.exists())
        with new_file(target) as f:
            im.save(f, 'JPEG', quality=95, subsampling=0, exif=date_taken(path))
        made += 1
    if not made:
        raise Problem('None of these photos can be read.')
    return folder, made
