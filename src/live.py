#!/usr/bin/env python3
"""Live view on the Mac: the camera's lens picture, with the camera's own screen drawn on top.

  live.py [FIRMWARE.bin]        newest saved version if none is given. Stop it with Ctrl+C.

Take the memory card out before plugging the camera in. Without a card it starts as a webcam, not a disk.
The writing and icons come from simulator.py, which runs the firmware file, not from the camera over USB:
in this mode the camera sends only its lens picture. Nothing is sent to the camera and nothing leaves the Mac.
"""

import base64
import contextlib
import datetime
import http.server
import io
import json
import sys
import webbrowser
from pathlib import Path

from firmware import VERSION_SHAS, VERSIONS
from openrisc import Stuck
from simulator import MENU, MODE, MODE_NOW, MODES, NEXT, OK, PREVIOUS, TICK, Camera

BUTTONS = {'ok': OK, 'previous': PREVIOUS, 'next': NEXT, 'mode': MODE, 'menu': MENU}
SCREENS = {number: name for name, number in MODES.items()}
SCREENS[3] = 'playback'  # Fun needs its file from the card, so the live view goes on to the next mode
PAGE = Path(__file__).with_name('live.html')
PORT = 8765
LONGEST = 20  # bytes; a button name is shorter


def now():
    return datetime.datetime.now().timetuple()[:6]


class Live:
    """A simulated camera that runs along with the clock."""

    def __init__(self, image):
        self.image = image
        self.why = ''  # what stopped the simulator last
        self.show('photo')

    def show(self, name):
        self.camera = Camera(self.image, time=now()).start(name)

    def step(self, button=''):
        """Press a button, or let a second pass. Returns a note if the simulator can't follow."""
        camera = self.camera
        camera.clock(*now())
        try:
            if button:
                camera.press(BUTTONS[button])
            else:
                camera.event(TICK)
        except Stuck as e:
            self.why = str(e)
            self.show(camera.name)
            return 'That button needs the real camera, so the screen was reset.'
        wanted = SCREENS.get(camera.get(MODE_NOW, 4))
        if wanted and wanted != camera.name:
            self.show(wanted)
        return ''

    def picture(self):
        """The screen as an address the page can show."""
        out = io.BytesIO()
        self.camera.overlay().save(out, 'PNG')
        return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()


class Handler(http.server.BaseHTTPRequestHandler):
    """Answers only the page itself, on this Mac."""

    def reply(self, kind, body):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            self.reply('text/html', PAGE.read_bytes())
        else:
            self.send_error(404)

    def allowed(self, button):
        """Other web pages cannot send the X-Live header."""
        from_page = self.path == '/screen' and self.headers.get('X-Live') == '1'
        return from_page and (not button or button in BUTTONS)

    def do_POST(self):
        size = min(LONGEST, int(self.headers.get('Content-Length', 0)))
        button = self.rfile.read(size).decode()
        if not self.allowed(button):
            self.send_error(400)
            return
        live = self.server.live
        note = live.step(button)
        self.reply('application/json', json.dumps({'note': note, 'image': live.picture()}).encode())

    def log_message(self, *args):
        pass


def serve(live, port=PORT):
    server = http.server.HTTPServer(('127.0.0.1', port), Handler)
    server.live = live
    return server


def newest():
    return VERSIONS / f'version{max(VERSION_SHAS)}.bin'


def main():
    files = [a for a in sys.argv[1:] if a != '--quiet']
    path = Path(files[0]) if files else newest()
    server = serve(Live(path.read_bytes()))
    address = f'http://localhost:{PORT}'
    print(f'Showing {path.name} at {address}  (Ctrl+C stops it)')
    if '--quiet' not in sys.argv:
        webbrowser.open(address)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()


if __name__ == '__main__':
    main()
