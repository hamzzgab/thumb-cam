#!/usr/bin/env python3
"""Draw the README's banner, demo and filter chart with the camera's own program. Mac only."""

from PIL import Image, ImageDraw

import build
import filter_design
from firmware import ROOT
from page_font import page_font
from simulator import MENU, NEXT, OK, PREVIOUS, Camera, scene

NIGHT, BODY, EDGE = (17, 19, 26), (38, 42, 54), (64, 70, 88)
YELLOW, WHITE, GREY = (255, 214, 0), (245, 246, 250), (150, 156, 172)
SMOOTH = 3  # draw this much larger, then shrink, for soft edges
FILTERS = ('NORMAL', 'CINEMA', 'FADE', 'INSTANT', 'DISPOSABLE', 'SEPIA', 'NOIR', 'POP', 'VAPOR')


def framed(screen, scale=3, rim=14):
    """A screen inside a small camera body."""
    w, h = 160 * scale, 80 * scale
    big = Image.new('RGBA', ((w + 2 * rim) * SMOOTH, (h + 2 * rim) * SMOOTH))
    box = [0, 0, big.width - 1, big.height - 1]
    ImageDraw.Draw(big).rounded_rectangle(box, 20 * SMOOTH, fill=BODY, outline=EDGE, width=2 * SMOOTH)
    body = big.resize((w + 2 * rim, h + 2 * rim), Image.LANCZOS)
    body.paste(screen.convert('RGB').resize((w, h), Image.NEAREST), (rim, rim))
    return body


def tour(image):
    """The demo: every step a person would press, as (screen, how long to show it in ms)."""
    camera = Camera(image).start('photo')
    frames = [(camera.picture(scale=1), 1100)]
    for _ in range(4):
        frames.append((camera.press(NEXT).picture(scale=1), 650))
    for _ in range(4):
        camera.press(PREVIOUS)
    frames.append((camera.press(MENU).picture(scale=1), 900))
    for _ in range(3):
        frames.append((camera.press(NEXT).picture(scale=1), 420))
    frames.append((camera.press(OK).picture(scale=1), 800))
    frames.append((camera.press(NEXT).picture(scale=1), 800))
    frames.append((camera.press(OK).picture(scale=1), 1000))
    frames.append((Camera(image).start('video').picture(scale=1), 1000))
    frames.append((Camera(image).start('playback').picture(scale=1), 1200))
    return frames


def demo(image, path):
    pictures, times = [], []
    for screen, ms in tour(image):
        page = Image.new('RGB', (508, 268), NIGHT)
        body = framed(screen)
        page.paste(body, (0, 0), body)
        pictures.append(page.quantize(128, dither=Image.Dither.NONE))
        times.append(ms)
    pictures[0].save(path, save_all=True, append_images=pictures[1:], duration=times, loop=0, optimize=True)


def banner(image, path):
    page = Image.new('RGB', (1280, 400), NIGHT)
    d = ImageDraw.Draw(page)
    d.text((64, 124), 'Thumb Camera', font=page_font(66), fill=WHITE)
    d.text((66, 214), 'New software for a camera', font=page_font(30, bold=False), fill=GREY)
    d.text((66, 252), 'the size of your thumb.', font=page_font(30, bold=False), fill=GREY)
    d.rounded_rectangle([66, 312, 126, 318], 3, fill=YELLOW)
    settings = Camera(image).start('photo').press(MENU).press(NEXT)
    shots = (Camera(image).start('photo').press(NEXT).picture(scale=1), settings.picture(scale=1))
    for screen, place in zip(shots, ((610, 34), (756, 146)), strict=True):
        body = framed(screen, rim=12)
        page.paste(body, place, body)
    page.save(path, optimize=True)


def filter_chart(path):
    """What each filter should do to a photo. An estimate: the real colours come from the lens chip."""
    w, h, gap, bar = 300, 150, 14, 34
    page = Image.new('RGB', (3 * w + 4 * gap, 3 * (h + bar) + 2 * gap), NIGHT)
    d = ImageDraw.Draw(page)
    view = scene().resize((w, h), Image.LANCZOS)
    for i, name in enumerate(FILTERS):
        x, y = gap + i % 3 * (w + gap), gap + i // 3 * (h + bar)
        page.paste(filter_design.apply(name, view), (x, y))
        d.text((x + 2, y + h + 6), name.capitalize(), font=page_font(16), fill=WHITE)
    page.save(path, optimize=True)


def draw(image, folder):
    folder.mkdir(parents=True, exist_ok=True)
    banner(image, folder / 'banner.png')
    demo(image, folder / 'demo.gif')
    filter_chart(folder / 'filters.png')


if __name__ == '__main__':
    draw(build.build()[1], ROOT / 'docs/readme')
