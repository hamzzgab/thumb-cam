"""A pretend camera for Fun mode: the simulator plus a card with files, a clock, the main loop, photos and a
recorder. The camera's own code runs for modes, windows, buttons, drawing, memory and the clip file writer.
Pretended are the lens, the JPEG chips and the card itself.
"""

import io
import struct

from PIL import Image, ImageDraw

from openrisc import MASK, Stuck, signed
from simulator import FB, MEMORY, STACK, WINDOWS, Camera, H, W

STATE, CARD, BATTERY = 0x0208D11C, 0x0208D121, 0x0208D11D
MODE_NOW, MODE_WANTED, MODE_RECORD, MODE_LAST = 0x0208A1C4, 0x0208A1C0, 0x0208A1C8, 0x0208A1BC
RECORDER, LISTS, LAST_KEPT = 0x0208FB9C, 0x02085D70, 0x0208BECC
RECORDS = {2: 0x020831B8, 4: 0x02082BC8, 5: 0x02082EEC}
# Routines that only wait for or set up hardware
HARDWARE = (
    0x0202E9D0,
    0x0202EA0C,
    0x02003424,
    0x02035E8C,
    0x0203A62C,
    0x0203AAAC,
    0x02003894,
    0x020037E0,
    0x0203A9C4,
    0x02009404,
    0x02009A9C,
    0x0200304C,
    0x020478AC,
    0x02046160,
    0x0202EC88,
    0x0202F744,
    0x02009340,
    0x020028C0,
    0x0201D8C8,
    0x02049764,
    0x02033460,
    0x02033578,
    0x0203373C,
    0x02033824,
    0x02053458,
    0x02032BC8,
    0x02035EF4,
    0x020345D0,
    0x020315B8,
    0x02031DA0,
    0x02031D60,
    0x02031828,
    0x02038BD0,
    0x0200B3A4,
    0x0200B0A8,
    0x02005AB8,
    0x0203A660,
    0x0200BAC8,
    0x02005E28,
    0x02014E88,
    0x02044294,
    0x02020B2C,
    0x02017F7C,
    0x0204B9D4,
)


class FunCamera(Camera):
    def __init__(self, image, files=None, card=4):
        self.files, self.open_files = dict(files or {}), {}
        self.now, self.queue, self.photos, self.removed = 1000, [], 0, False
        self.log, self.deepest, self.kept = [], STACK, []
        super().__init__(image, card=True)
        self.put(CARD, card, 1)
        self.put(BATTERY, 4, 1)
        for mode, record in RECORDS.items():
            self.put(0x0208A1CC + 4 * mode, record, 4)
        self.put(0x0208A1D0, STACK + 0x3000, 4)
        self.put(STATE + 128, STACK + 0x3200, 4)
        for i in (64, 68):
            self.put(STATE + i, {64: 0, 68: 1}[i], 4)
        self.stubs.update({a: lambda c, r: 0 for a in HARDWARE})
        self.stubs.update(
            {
                0x02016000: lambda c, r: self.now,
                0x02016020: self.wait,
                0x02015DB4: self.post,
                0x02015EA8: self.take,
                0x0205F0B0: self.open_file,
                0x0205F1F0: self.read,
                0x0205F268: self.write,
                0x0205F2E0: self.seek,
                0x0205F5F0: self.size_of,
                0x0205F178: self.close,
                0x02065928: self.delete,
                0x0205F558: lambda c, r: 32768,
                0x0205F688: lambda c, r: 100000 if self.room > 0 else 0,
                0x0205F8A4: lambda c, r: 0,
                0x0205F63C: lambda c, r: self.place(r),
                0x0205F78C: lambda c, r: self.place(r),
                0x020074A0: self.save_photo,
                0x0200C86C: self.record,
                0x0204694C: self.next_frame,
                0x02047398: self.decode,
                0x02000E70: lambda c, r: self.get(LISTS + 16 * r[3] + 12, 4),
                0x020024C8: self.name_of,
                0x02001200: lambda c, r: self.log.append(('forget', r[3], r[4])) or 0,
                0x02017F5C: lambda c, r: self.live,
                0x0200B9B4: lambda c, r: self.log.append(('awake', self.now)) if r[3] else 0,
            }
        )
        # Playback opens its real window; reading and decoding the newest photo first is left out
        self.stubs[0x020099E0] = lambda c, r: self.call(0x02011D80, WINDOWS['playback'], 0) and 0
        self.live = STACK + 0x3400
        self.fake_live()
        self.fail_photo = None
        self.speed = 33  # thousandths of a second for one pass of the main loop

    # ---- memory: writes by the program are watched
    def store(self, a, v, n):
        if STACK - 0x8000 <= a < self.deepest:
            self.deepest = a
        if FB + W * H <= a < STACK - 0x8000:
            raise Stuck(f'write past the screen {a:x}')
        super().store(a, v, n)

    # ---- the card
    def open_file(self, c, r):
        name, mode = self.text(r[3]).decode(), r[4]
        if self.removed or len(self.open_files) > 3 or (name not in self.files and mode in (1, 3)):
            return -1
        if mode not in (1, 3):
            self.files[name] = bytearray()
        h = next(i for i in range(4) if i not in self.open_files)
        self.open_files[h] = [name, 0]
        return h

    def file(self, r):
        return None if self.removed else self.open_files.get(r[3])

    def read(self, c, r):
        f = self.file(r)
        if f is None:
            return -1
        data = bytes(self.files[f[0]][f[1] : f[1] + r[5]])
        self.m[r[4] - MEMORY : r[4] - MEMORY + len(data)] = data
        f[1] += len(data)
        return len(data)

    def write(self, c, r):
        f = self.file(r)
        if f is None:
            return -1
        if self.room_left(r[5]) < 0:
            self.put(CARD, 3, 1)
            return -1
        data = self.files[f[0]]
        data.extend(bytes(max(0, f[1] - len(data))))
        data[f[1] : f[1] + r[5]] = self.m[r[4] - MEMORY : r[4] - MEMORY + r[5]]
        f[1] += r[5]
        return r[5]

    room = 10**9

    def room_left(self, n):
        self.room -= n
        return self.room

    def seek(self, c, r):
        f = self.file(r)
        if f is None:
            return -3
        f[1] = (
            r[4] if r[5] == 0 else f[1] + signed(r[4]) if r[5] == 1 else len(self.files[f[0]]) + signed(r[4])
        )
        return 0

    def size_of(self, c, r):
        f = self.file(r)
        return -1 if f is None else len(self.files[f[0]])

    def place(self, r):
        f = self.file(r)
        return -1 if f is None else f[1]

    def close(self, c, r):
        return 0 if self.open_files.pop(r[3], None) else -1

    def delete(self, c, r):
        return 0 if self.files.pop(self.text(r[3]).decode(), None) is not None else -4

    def name_of(self, c, r):
        kind = '.JPG' if r[3] == 0 else '.AVI'
        names = sorted(n for n in self.files if n.endswith(kind))
        if not 0 <= r[4] < len(names):
            return 0
        data = names[r[4]].encode() + b'\0'
        self.m[0x02085D3C - MEMORY : 0x02085D3C - MEMORY + len(data)] = data
        return 0x02085D3C

    def pull_card(self):
        self.removed = True
        self.open_files.clear()
        for i in (64, 68):
            self.put(STATE + i, MASK, 4)
        self.put(CARD, 0, 1)
        self.queue.append(1)

    # ---- time and messages
    def wait(self, c, r):
        self.now += r[3]
        return 0

    def post(self, c, r):
        self.queue.append(r[4])
        return 0

    def take(self, c, r):
        self.put(r[4], 0 if self.queue else 1, 1)
        return self.queue.pop(0) if self.queue else 0

    # ---- photos
    def save_photo(self, c, r):
        self.now += 900
        self.log.append(('photo', self.now, self.get(STATE + 102, 1)))
        if self.fail_photo == 'full':
            self.put(CARD, 3, 1)
        if self.fail_photo == 'pulled':
            self.pull_card()
        if self.fail_photo or self.get(CARD, 1) != 4:
            return -1
        self.photos += 1
        self.files[f'PHOTO/PHO{self.photos:05}.JPG'] = bytearray(jpeg(self.photos))
        self.put(LISTS + 12, self.get(LISTS + 12, 4) + 1, 4)
        return 0

    # ---- clips: the camera's own writer makes the file; only the frames are ours
    frame_size, clip = (1280, 720), None

    def record(self, c, r):
        if self.get(CARD, 1) != 4:
            return -1
        self.sound = self.get(RECORDER + 66, 1)
        back, settings = 0x0204FFFC, self.string('x') + 64
        self.stubs[back] = self.recorder_calls
        self.put(0x0208BEC4, self.get(0x0208BEC4, 4) or self.call(0x02033BBC, 0x8000, 64), 4)
        data = (
            bytes((30, 0, 0, 0, 1, 6, 0, 0, 1, 1, 0, 0))
            + struct.pack('<IHHI', 600, 1280, 720, back)
            + bytes(4)
        )
        self.m[settings - MEMORY : settings - MEMORY + len(data)] = data
        options = [(at, self.get(RECORDER + at, n), n) for at, n in ((76, 4), (89, 1))]
        assert self.call(0x02045FF4, settings) == 0
        for at, value, n in options:  # the camera does the call above only when its video mode opens
            self.put(RECORDER + at, value, n)
        assert self.call(0x020461D8, RECORDER, 0) == 0
        self.put(RECORDER, 1, 1)
        self.put(RECORDER + 108, 0, 4)
        self.taken = 0
        return 0

    def recorder_calls(self, c, r):
        if r[4] == 25:
            n = 1 + sum(k.endswith('.AVI') for k in self.files)
            self.clip = f'VIDEO/MOV{n:05}.AVI'
            name = self.clip.encode() + b'\0'
            self.m[0x0208E18C - MEMORY : 0x0208E18C - MEMORY + len(name)] = name
            self.files[self.clip] = bytearray()
            self.open_files[0] = [self.clip, 0]
            self.put(r[5], 0, 4)
            self.put(r[5] + 4, 0, 4)
            return 1 << 20
        if r[4] in (0, 26):
            self.open_files.pop(0, None)
            self.put(LISTS + 28, self.get(LISTS + 28, 4) + 1, 4)
            self.log.append(('clip', self.clip))
        return 0

    def next_frame(self, c, r):
        if self.get(RECORDER, 1) != 1:
            return 0
        if self.get(CARD, 1) != 4:  # like the camera, it goes on until the screen stops it
            return 0
        if self.get(RECORDER + 89, 1) == 1:  # frame skipping, as at 0x02046bc8
            if self.now < self.get(LAST_KEPT, 4) + 100:
                return 0
            self.put(LAST_KEPT, self.now, 4)
            self.kept.append(self.now)
        data = jpeg(self.taken)
        size = (len(data) + 8 + 511) // 512 * 512
        at, h = 0x021F8000, self.get(RECORDER + 40, 4)
        assert size <= 0x7F00
        self.m[at - MEMORY : at - MEMORY + size] = (bytes(8) + data).ljust(size, b'\0')
        self.call(0x0205BDD4, self.get(RECORDER + 48, 4), at, 1, size - 8)
        self.call(0x0205F268, h, at, size)
        self.call(0x02045D1C, 1, size)
        self.taken += 1
        self.put(RECORDER + 108, self.taken, 4)
        return 0

    fail_decode = False

    def decode(self, c, r):
        a = r[3]
        kind, source = self.get(a + 12, 2), self.get(a + 16, 4)
        w, h = self.get(a + 20, 2), self.get(a + 22, 2)
        if self.fail_decode:
            return -1
        data = (
            bytes(self.files[self.open_files[source][0]])
            if kind == 0
            else bytes(self.m[source - MEMORY : source - MEMORY + 40000])
        )
        self.now += 25
        im = Image.open(io.BytesIO(data)).convert('YCbCr').resize((w, h))
        y, u, v = im.split()
        half = [p.resize((w // 2, h // 2)).tobytes() for p in (u, v)]
        both = bytes(b for pair in zip(*half, strict=True) for b in pair)
        for place, part in ((self.get(a + 4, 4), y.tobytes()), (self.get(a + 8, 4), both)):
            self.m[place - MEMORY : place - MEMORY + len(part)] = part
        return 0

    def fake_live(self):
        for at, v, n in (
            (4, self.live + 0x100, 4),
            (8, self.live + 0x100, 4),
            (32, 160, 2),
            (34, 80, 2),
            (44, 160, 2),
        ):
            self.put(self.live + at, v, n)
        self.m[self.live + 0x100 - MEMORY : self.live + 0x100 - MEMORY + 6400] = bytes((90, 200)) * 3200

    # ---- the main loop at 0x02006cb8, one pass at a time
    def loop(self, passes=1):
        for _ in range(passes):
            if self.get(MODE_WANTED, 4) <= 14:
                self.change_mode()
            self.call(0x02006258)
            self.call(0x0201F168)
            service = self.get(self.get(MODE_RECORD, 4) + 16, 4)
            if service:
                self.call(service, 0, limit=60_000_000)
            before, self.now = self.now // 1000, self.now + self.speed
            if self.now // 1000 != before:
                self.queue.append(11)
        self.window = self.get(0x0208A4DC, 4)
        return self

    def change_mode(self):
        old = self.get(MODE_RECORD, 4)
        if old and self.get(old + 12, 4):
            self.call(self.get(old + 12, 4), self.get(old + 4, 4))
        self.call(0x0201F3AC)
        mode = self.get(MODE_WANTED, 4)
        self.put(MODE_NOW, mode, 4)
        self.put(MODE_WANTED, 15, 4)
        record = self.get(0x0208A1CC + 4 * mode, 4)
        self.put(MODE_RECORD, record, 4)
        start = self.get(record + 8, 4)
        if start:
            self.call(start, self.get(record + 4, 4))

    def begin(self, mode=4):
        self.put(MODE_RECORD, 0, 4)
        self.call(0x02006BDC, mode, 0)
        return self.loop(2)

    def push(self, button, kind=0, passes=3):
        self.queue.append(button | kind << 16)
        return self.loop(passes)

    def mode(self):
        return self.get(MODE_NOW, 4)

    def in_fun(self):
        return self.get(MODE_RECORD, 4) == self.get(0x0208A1CC + 12, 4) != 0


def jpeg(n):
    """A small picture with a mark that moves, to tell the frames apart."""
    im = Image.new('RGB', (320, 180), (40, 90, 160))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 120, 320, 180), fill=(70, 140, 60))
    d.ellipse((n * 3, 60, n * 3 + 40, 100), fill=(250, 210, 30))
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=80)
    return out.getvalue()
