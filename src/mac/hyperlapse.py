"""A smooth video from photos taken while walking.

First every photo is compared at a small size: blurred ones and ones that do not line up are left out. Then
the camera's path is smoothed, and each photo is moved to where a steady camera would have been.
"""

from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from mac import movie
from mac.align import detail, line_up, matrix
from mac.files import Problem, find, frames, output, readable
from mac.loops import longest_for

LOOK = 320  # size used for comparing
SHARP = 0.45  # a photo this much softer than its neighbours is blurred
ALIKE = 0.45  # below this two photos do not line up
PATIENCE = 3  # so many misses in a row mean a new place, not bad photos
KEEP = 0.75  # never crop away more than a quarter of the width


@dataclass
class Plan:
    """Which photos to use, and how to move each one."""

    keep: list = field(default_factory=list)
    moves: list = field(default_factory=list)  # from the steady view to the photo, in comparing size
    blurred: list = field(default_factory=list)
    lost: list = field(default_factory=list)
    zoom: float = 1.0


def sharpness(im):
    """Strength of fine detail compared with the picture's own contrast."""
    a = np.asarray(im.convert('L'), np.float32)
    fine = 4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
    return float(np.abs(fine).mean() / (a.std() + 1))


def find_blurred(sharp):
    """Photos much softer than those around them. The scene decides what is normal."""
    out = []
    for i, value in enumerate(sharp):
        near = sharp[max(0, i - 5) : i + 6]
        if value < SHARP * float(np.median(near)):
            out.append(i)
    return out


def follow(details, order):
    """Chain the photos: lists of (photo, place) for each stretch that lines up, and the lost ones."""
    stretches, lost, missed = [], [], []
    todo = list(order)
    while todo:
        i = todo.pop(0)
        if not stretches:
            stretches.append([(i, np.eye(3))])
            continue
        last, place = stretches[-1][-1]
        move, fit = line_up(details[last], details[i])
        if fit >= ALIKE:
            stretches[-1].append((i, place @ matrix(move)))
            lost += missed
            missed = []
            continue
        missed.append(i)
        if len(missed) == PATIENCE or not todo:
            stretches.append([(missed[0], np.eye(3))])
            todo = missed[1:] + todo
            missed = []
    good = [s for s in stretches if len(s) > 1]
    lost += [i for s in stretches if len(s) == 1 for i, _ in s]
    return good, sorted(lost)


def smooth(path, width):
    """Weighted average along the path, mirrored at both ends so they do not lag behind."""
    n = len(path)
    reach = min(n - 1, int(3 * width))
    if reach < 1:
        return path
    weights = np.exp(-(np.arange(-reach, reach + 1) ** 2) / (2 * width**2))
    first, last = 2 * path[0] - path[reach:0:-1], 2 * path[-1] - path[-2 : -reach - 2 : -1]
    longer = np.concatenate([first, path, last])
    weights /= weights.sum()
    return np.stack([np.convolve(column, weights, 'valid') for column in longer.T], 1)


def steady(places, width):
    """For each photo, the way from a steady view to the photo itself."""
    path = np.array(
        [[np.log(np.hypot(m[0, 0], m[1, 0])), np.arctan2(m[1, 0], m[0, 0]), *m[:2, 2]] for m in places]
    )
    path[:, 1] = np.unwrap(path[:, 1])
    out = []
    for place, (size, turn, x, y) in zip(places, smooth(path, width), strict=True):
        a, b = np.exp(size) * np.cos(turn), np.exp(size) * np.sin(turn)
        out.append(np.linalg.inv(place) @ np.array([[a, -b, x], [b, a, y], [0, 0, 1]]))
    return out


def crop_zoom(moves, size):
    """The biggest centred part of the view that every moved photo fills."""
    half = np.array([(size[0] - 1) / 2, (size[1] - 1) / 2])
    best = 1.0
    for m in moves:
        for corner in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            reach = m[:2, :2] @ (half * corner)
            for axis in range(2):
                room = half[axis] - np.sign(reach[axis]) * m[axis, 2]
                best = min(best, room / max(abs(reach[axis]), 1e-6))
    return max(best, 0.0)


def plan(paths, width=8.0):
    """Look at every photo once at a small size and decide what to do with it."""
    details, sharp, size = [], [], None
    for im in frames(paths, LOOK):
        details.append(detail(im))
        sharp.append(sharpness(im))
        size = im.size
    blurred = find_blurred(sharp)
    stretches, lost = follow(details, [i for i in range(len(paths)) if i not in blurred])
    if not stretches:
        raise Problem('These photos do not line up with each other. Time-lapse may suit them better.')
    while True:
        moves = [m for s in stretches for m in steady([place for _, place in s], width)]
        zoom = crop_zoom(moves, size)
        if zoom >= KEEP or width < 0.3:  # follow the real path more closely rather than crop too much
            break
        width *= 0.75
    return Plan([i for s in stretches for i, _ in s], moves, blurred, lost, zoom), size


def moved(im, move, zoom, size):
    """The photo as the steady camera would have seen it, cropped and moved in one step."""
    grow = im.width / size[0]
    middle = np.array([(im.width - 1) / 2, (im.height - 1) / 2])
    turn = move[:2, :2] * zoom
    shift = move[:2, 2] * grow + middle - turn @ middle
    # Pillow counts from the corner of a dot, not its middle
    shift += turn @ (-0.5, -0.5) + 0.5
    numbers = (*turn[0], shift[0], *turn[1], shift[1])
    return im.transform(im.size, Image.Transform.AFFINE, numbers, Image.Resampling.BICUBIC)


def make_hyperlapse(inputs, out=None, fps=12, width=None, smoothing=8.0):
    paths = readable(find(inputs), 3)
    target = output(out, f'{paths[0].stem}-hyperlapse.mp4')
    todo, size = plan(paths, smoothing)
    for group, why in ((todo.blurred, 'too blurred'), (todo.lost, 'does not line up')):
        for i in group:
            print(f'Left out {paths[i].name}: {why}.')
    chosen = frames([paths[i] for i in todo.keep], longest_for(target, width))
    pictures = (moved(im, m, todo.zoom, size) for im, m in zip(chosen, todo.moves, strict=True))
    count = movie.save(target, pictures, fps)
    print(f'Cropped to {todo.zoom:.0%} of the width to hide moving edges.')
    return target, count
