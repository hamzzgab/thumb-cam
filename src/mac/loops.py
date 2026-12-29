"""GIFs, boomerang loops and time-lapse videos."""

from mac import movie
from mac.clips import picture, read_clip
from mac.files import CLIPS, Problem, even, find, frames, output, readable

VIDEO, SMALL = 1920, 480  # longest side of a video and of a GIF


def longest_for(path, width):
    return width or (SMALL if path.suffix.lower() == '.gif' else VIDEO)


def there_and_back(pictures):
    """Forward then backward. The two ends are not doubled, so a loop does not stop there."""
    return pictures + pictures[-2:0:-1]


def clip_pictures(path, longest, start, seconds):
    data, fps = read_clip(path, start, seconds)
    good = [im for im in (picture(p, longest) for p in data) if im]
    if len(good) < 2:
        raise Problem(f'The pictures in {path.name} cannot be read.')
    return [im.crop((0, 0, *even(im.size))) for im in good], fps


def make_gif(inputs, out=None, fps=4, width=None):
    paths = readable(find(inputs), 2)
    target = output(out, f'{paths[0].stem}.gif')
    return target, movie.save(target, frames(paths, longest_for(target, width)), fps)


def make_boomerang(inputs, out=None, fps=None, width=None, start=0.0, seconds=1.0, loops=3):
    """From one clip, or from a few photos."""
    paths = find(inputs, CLIPS) if inputs[0].lower().endswith('.avi') else readable(find(inputs), 2)
    target = output(out, f'{paths[0].stem}-boomerang.mp4')
    longest = longest_for(target, width)
    if paths[0].suffix.lower() in CLIPS:
        if len(paths) > 1:
            raise Problem('Give one clip at a time.')
        pictures, natural = clip_pictures(paths[0], longest, start, seconds)
    else:
        pictures, natural = list(frames(paths, longest)), 8
    once = there_and_back(pictures)
    repeat = 1 if target.suffix.lower() == '.gif' else loops  # a GIF already repeats by itself
    ending = [] if repeat == 1 and target.suffix.lower() == '.gif' else pictures[:1]  # finish where it began
    return target, movie.save(target, once * repeat + ending, fps or natural)


def make_timelapse(inputs, out=None, fps=12, width=None):
    paths = readable(find(inputs), 2)
    target = output(out, f'{paths[0].stem}-timelapse.mp4')
    return target, movie.save(target, frames(paths, longest_for(target, width)), fps)
