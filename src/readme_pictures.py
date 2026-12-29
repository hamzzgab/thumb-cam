#!/usr/bin/env python3
"""Redraw the pictures in docs/screens from the newest version that is on the camera. Mac only."""

from firmware import ROOT, VERSION_SHAS, version
from simulator import MENU, NEXT, OK, Camera

DOCS = ROOT / 'docs/screens'
MESSAGE = (0x8100005A, 3)  # an example: which words, and how many seconds


def tour(image):
    """Every main screen, reached the way a person would reach it."""
    cameras = {
        'photo': Camera(image).start('photo'),
        'no-card': Camera(image, card=False).start('photo'),
        'filter': Camera(image).start('photo').press(NEXT).press(NEXT),
        'video': Camera(image).start('video'),
        'playback': Camera(image).start('playback'),
        'settings': Camera(image).start('photo').press(MENU),
        'photo-size': Camera(image).start('photo').press(MENU).press(NEXT).press(OK),
        'message': Camera(image).start('photo').open('message', *MESSAGE),
    }
    return {name: camera.picture(scale=3) for name, camera in cameras.items()}


def redraw(folder=DOCS):
    folder.mkdir(parents=True, exist_ok=True)
    for name, im in tour(version(max(VERSION_SHAS))).items():
        im.save(folder / f'{name}.png', optimize=True)


if __name__ == '__main__':
    redraw()
    print('Redrawn:', DOCS)
