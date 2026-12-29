<p align="center"><img src="docs/readme/banner.png" alt="Thumb Camera: new software for a camera the size of your thumb"></p>

<p align="center">
  <b>A cheap thumb-size camera with a new look, better filters and smoother video.</b><br>
  One camera, eleven versions, every one reversible.
</p>

<p align="center"><img src="docs/readme/demo.gif" width="508" alt="Changing filters, opening settings, then video and playback"></p>

<p align="center"><i>Drawn by the camera's own program, running on a Mac.</i></p>

> [!WARNING]
> **Only for this exact camera:** board `E08-5295G`, firmware `260713 V1.1`, USB `0219:3280`. Cameras that look the
> same can be different inside. The tools refuse firmware they don't know, but writing to a camera can still make it
> unusable. You do this at your own risk.

## What it does

- **Clear screens.** Smooth letters, and labels that leave the picture free.
- **Nine filters.** Previous and Next change them, and the name shows on screen.
- **Fun mode.** Photo Booth, Boomerang, Time-lapse and Surprise Filter, loaded from the SD card.
- **A screen for the night.** Full, Medium, Dim or Night light, in Settings.
- **Your date, your way.** Small and orange in the corner of photos, or off.
- **Steadier video.** About 25 pictures a second in dim light instead of 12.
- **Space left at a glance.** In GB, or NO CARD when there isn't one.

## Filters

<p align="center"><img src="docs/readme/filters.png" alt="The nine filters on the same made-up view"></p>

This is an estimate. The camera's lens chip makes the real colours.

## Quick start

You need a Mac with Python 3.12 and [Homebrew](https://brew.sh).

**1. Set up**

```bash
brew install libusb && python3.12 -m venv venv && venv/bin/pip install -r requirements.txt
```

**2. Back up your camera.** Plug it in with its card inside. It must say **BACKUP GOOD**. The new version is built from
this backup, and it is the only way back, so keep a copy somewhere safe.

```bash
sudo venv/bin/python -B src/backup.py
```

**3. Check, then write.** The first command writes nothing. After the second, keep the camera plugged in until it says
**FINISHED OK**.

```bash
sudo venv/bin/python -B src/write.py update
```

```bash
sudo venv/bin/python -B src/write.py update WRITE
```

**4. Add Fun mode.** Build its file, then copy `new-firmware/FUN.BIN` to the top folder of the card. Without it, the camera
works as usual and Fun only says `NO FUN FILE`.

```bash
venv/bin/python src/fun_app.py
```

**To go back** to the version before, use `undo-update`. To go back to the camera's own software, use `restore`:

```bash
sudo venv/bin/python -B src/write.py restore WRITE
```

`src/write.py` without a choice lists every other undo.

## Photos on the Mac

`src/mac` copies photos off the card and makes things from them. It never changes an original.

| Command | What you get |
|---|---|
| `import` | New photos and videos, copied from the card |
| `gif`, `boomerang` | A moving GIF, or a clip that plays forward and back |
| `timelapse`, `hyperlapse` | A video from many photos, steadied for walking shots |
| `look` | Grain, light leaks, borders, or a clean-up |

```bash
venv/bin/python src/mac import
```

## Versions

The [releases](../../releases) say what each version changed. [CHANGELOG.md](CHANGELOG.md) has versions 1 to 9.

<details>
<summary><b>How it works</b></summary>

- `src/build.py` builds the newest version from the original backup. It never talks to the camera.
- `src/write.py` checks every block on the camera first, writes 4 KB at a time and reads each one back.
- `src/simulator.py` runs the camera's own screen program on the Mac: real menus, icons and button presses.
- `src/live.py` opens a page with the live lens picture and the simulated screen on top.
- `src/clock.py` sets the clock. `src/fix_video.py` makes evenly timed copies of laggy clips.
- `src/backup.py` copies the camera's firmware to the Mac twice and compares.

For the live page, take the card out before plugging the camera in, so that it works as a webcam. Put the card back
before writing. Filters chosen on the page don't change the lens picture.

</details>

<details>
<summary><b>Checks</b></summary>

`python3 check.py` runs everything without touching the camera: layout, lint, all tests, functions of at most 50
lines, and a CRAP score of at most 30 (complicated code that tests hardly touch).

Set it up with `venv/bin/pip install -r requirements-dev.txt`, then run `CHECK_TOOLS=venv python3 check.py`. Without a
backup of the camera, the tests that need its firmware are skipped, and the check says so.

GitHub runs the same check on every push. The name of a pull request decides the version, as in
[Conventional Commits](https://www.conventionalcommits.org): `fix:` gives 9.0.1, `feat:` gives 9.1.0, and `feat!:` gives
10.0.0. A new camera version is always a `feat!:`, because it needs a camera update. `docs:`, `test:`, `ci:` and `chore:`
release nothing.
`release.py public FOLDER` makes a copy that holds none of the maker's firmware.

`src/readme_art.py` redraws the pictures on this page. After a new version is on the camera, add its checksum to
`src/firmware.py` and run `src/readme_pictures.py` for the ones in `docs/screens`.

</details>

[What else this camera could do](docs/possibilities.md)

## Licence

Our code is [MIT](LICENSE). The USB code and the assembler build on [someone else's MIT code](src/LICENSE-usb), and the letters come from
Liberation Sans under the [SIL Open Font License](src/LICENSE-font). None of these cover the camera's own firmware,
which belongs to its maker.
