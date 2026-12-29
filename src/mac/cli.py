"""Mac tool for the camera's photos and videos. Originals are only ever read.

  python src/mac import                         copy new photos and videos from the card
  python src/mac gif PHOTOS                     a moving GIF
  python src/mac boomerang CLIP or PHOTOS       forward then backward
  python src/mac timelapse PHOTOS               photos as a video
  python src/mac hyperlapse PHOTOS              steady video from photos taken while walking
  python src/mac look PHOTOS --style disposable     grain, light leaks, borders, clean up, sharpen

PHOTOS can be files or a folder. Results go to Pictures/Thumb Camera/Made unless you choose with --out.
"""

import argparse
import sys

from mac.files import HOME, Problem, explain


def positive(text):
    value = float(text)
    if not 0 < value <= 10000:
        raise argparse.ArgumentTypeError('must be more than 0')
    return value


def speed(text):
    value = positive(text)
    if value > 60:
        raise argparse.ArgumentTypeError('can be 60 at most')
    return value


def size(text):
    value = int(text)
    if not 16 <= value <= 8000:
        raise argparse.ArgumentTypeError('must be from 16 to 8000')
    return value


def movie_command(commands, name, words, fps):
    p = commands.add_parser(name, help=words)
    p.add_argument('inputs', nargs='+', help='files or a folder')
    p.add_argument('--out', help='result, ending in .gif, .mp4 or .mov')
    p.add_argument('--fps', type=speed, default=fps, help='pictures per second')
    p.add_argument('--width', type=size, help='longest side in dots')
    return p


def look_command(commands):
    p = commands.add_parser('look', help='clean up or style photos')
    p.add_argument('inputs', nargs='+', help='files or a folder')
    p.add_argument('--out', dest='folder', help='folder for the results')
    p.add_argument('--style', choices=['clean', 'disposable', 'instant', 'film'])
    for name in ('clean', 'sharpen', 'leak'):
        p.add_argument(f'--{name}', action='store_true')
    p.add_argument('--grain', type=positive, help='strength, about 3 to 15')
    p.add_argument('--border', choices=['white', 'instant', 'film'])
    p.add_argument('--seed', type=int, default=0, help='another number gives other grain and leaks')


def parser():
    p = argparse.ArgumentParser('mac', description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = p.add_subparsers(dest='command', required=True, metavar='COMMAND')
    card = commands.add_parser('import', help='copy new photos and videos from the card')
    card.add_argument('--card', help="the card's folder, if it is not found by itself")
    card.add_argument('--out', dest='folder', default=HOME / 'Imported', help='where to copy to')
    movie_command(commands, 'gif', 'a moving GIF', 4)
    boomerang = movie_command(commands, 'boomerang', 'forward then backward', None)
    boomerang.add_argument('--start', type=float, default=0.0, help='second of the clip to begin at')
    boomerang.add_argument('--seconds', type=positive, default=1.0, help='length to use from the clip')
    boomerang.add_argument('--loops', type=int, choices=range(1, 21), default=3, metavar='1-20')
    movie_command(commands, 'timelapse', 'photos as a video', 12)
    hyper = movie_command(commands, 'hyperlapse', 'steady video from walking photos', 12)
    hyper.add_argument('--smoothing', type=positive, default=8.0, help='higher is steadier but crops more')
    look_command(commands)
    return p


def run(command, options):
    """Imports happen here, so `import` works even without numpy."""
    if command == 'import':
        from mac.card import import_new

        copied, old = import_new(options['folder'], options['card'])
        return f'Copied {copied} new files to {options["folder"]}. {old} were there already.'
    if command == 'look':
        from mac.look import make_look

        folder, made = make_look(**options)
        return f'Saved {made} photos in {folder}.'
    from mac import hyperlapse, loops

    make = {'gif': loops.make_gif, 'boomerang': loops.make_boomerang, 'timelapse': loops.make_timelapse}
    path, count = make.get(command, hyperlapse.make_hyperlapse)(**options)
    return f'Saved {path} ({count} pictures).'


def main(args=None):
    options = vars(parser().parse_args(args))
    if options.get('start', 0) < 0:
        print('--start cannot be negative.', file=sys.stderr)
        return 1
    try:
        print(run(options.pop('command'), options))
    except Problem as problem:
        print(problem, file=sys.stderr)
    except OSError as error:
        print(explain(error), file=sys.stderr)
    except ModuleNotFoundError as error:
        print(f'This Python lacks {error.name}. Use ~/.virtualenvs/.venv/bin/python.', file=sys.stderr)
    except KeyboardInterrupt:
        print('Stopped. The unfinished file was removed.', file=sys.stderr)
    else:
        return 0
    return 1
