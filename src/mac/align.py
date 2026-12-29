"""Find how one picture has to move, turn and grow to lie on top of another.

A move is four numbers (a, b, x, y): dot (u, v), counted from the middle of the new picture, lies at
(u + a*u - b*v + x, v + b*u + a*v + y) in the old one.
"""

import numpy as np
from PIL import ImageFilter

STILL = np.zeros(4)
ROUNDS = 12  # most improvement steps per size


def matrix(move):
    a, b, x, y = move
    return np.array([[1 + a, -b, x], [b, 1 + a, y], [0, 0, 1.0]])


def detail(im):
    """Grey picture without its slow light changes, so passing clouds do not count as movement."""
    grey = im.convert('L')
    a = np.asarray(grey, np.float32)
    away = np.asarray(grey.filter(ImageFilter.BoxBlur(max(2, im.width // 24))), np.float32)
    d = np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(1)), np.float32) - away
    return d / (d.std() + 1e-3) if a.std() > 1 else np.zeros_like(a)


def halve(a):
    h, w = (v // 2 * 2 for v in a.shape)
    return (a[:h:2, :w:2] + a[1:h:2, :w:2] + a[:h:2, 1:w:2] + a[1:h:2, 1:w:2]) / 4


def grid(shape):
    h, w = shape
    v, u = np.mgrid[0:h, 0:w].astype(np.float32)
    return u - (w - 1) / 2, v - (h - 1) / 2


def sample(a, x, y):
    """Values between dots, and which places lie inside the picture."""
    h, w = a.shape
    inside = (x >= 0) & (y >= 0) & (x < w - 1) & (y < h - 1)
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    i, j = x.astype(np.int32), y.astype(np.int32)
    p, q = x - i, y - j
    top = a[j, i] * (1 - p) + a[j, i + 1] * p
    low = a[j + 1, i] * (1 - p) + a[j + 1, i + 1] * p
    return top * (1 - q) + low * q, inside


def placed(old, move, u, v):
    """The old picture as the new one should see it."""
    a, b, x, y = move
    h, w = old.shape
    return sample(old, u + a * u - b * v + x + (w - 1) / 2, v + b * u + a * v + y + (h - 1) / 2)


def rough_shift(old, new):
    """First guess of a plain shift, from the strongest peak of the phase correlation."""
    window = np.outer(np.hanning(old.shape[0]), np.hanning(old.shape[1]))
    cross = np.fft.rfft2(old * window) * np.conj(np.fft.rfft2(new * window))
    peaks = np.fft.irfft2(cross / (np.abs(cross) + 1e-6), old.shape)
    y, x = np.unravel_index(np.argmax(peaks), peaks.shape)
    h, w = old.shape
    return np.array([0, 0, x - w * (x > w // 2), y - h * (y > h // 2)], float)


def improve(old, new, move):
    """Small least-squares steps; dots that disagree strongly, such as people walking past, count less."""
    u, v = grid(old.shape)
    for _ in range(ROUNDS):
        seen, inside = placed(old, move, u, v)
        gy, gx = np.gradient(seen)
        gap = new - seen
        weight = inside / np.maximum(1, np.abs(gap) / 0.5)
        slopes = np.stack([gx * u + gy * v, gy * u - gx * v, gx, gy]).reshape(4, -1)
        weighted = slopes * weight.reshape(-1)
        square = weighted @ slopes.T + np.eye(4) * 1e-3
        step = np.linalg.solve(square, weighted @ gap.reshape(-1))
        if not np.isfinite(step).all():
            return move
        # the slopes are measured in the already moved picture, so the step is joined on, not added
        joined = matrix(move) @ matrix(step)
        move = np.array([joined[0, 0] - 1, joined[1, 0], joined[0, 2], joined[1, 2]])
        if np.abs(step[2:]).max() < 0.01 and np.abs(step[:2]).max() * old.shape[1] < 0.01:
            break
    return move


def match(old, new, move):
    """How alike the pictures are once lined up: 1 is the same, 0 is unrelated."""
    seen, inside = placed(old, move, *grid(old.shape))
    if inside.mean() < 0.3:
        return 0.0
    p, q = seen[inside] - seen[inside].mean(), new[inside] - new[inside].mean()
    return float((p * q).sum() / (np.sqrt((p * p).sum() * (q * q).sum()) + 1e-6))


def line_up(old, new):
    """The move from `new` to `old` and how well it fits. Works from a small copy up to full size."""
    sizes = [(old, new)]
    while min(sizes[-1][0].shape) > 60:
        sizes.append(tuple(map(halve, sizes[-1])))
    small = sizes[-1]
    best = max(
        (improve(*small, start) for start in (rough_shift(*small), STILL)), key=lambda m: match(*small, m)
    )
    for pair in reversed(sizes[:-1]):
        best = improve(*pair, best * (1, 1, 2, 2))
    return best, match(old, new, best)
