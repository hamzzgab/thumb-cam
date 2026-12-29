"""Runs the camera's own screen program on the Mac, to see and test its screens without the camera."""

from PIL import Image, ImageDraw

from firmware import BASE, colours
from openrisc import MASK, Processor, Stuck
from openrisc import STOP as RETURN

MEMORY, SIZE, FB, STACK = 0x02000000, 0x400000, 0x02200000, 0x02380000
LOADED = 0x8C200  # program, tables and fonts, copied to memory at start-up
W, H = 160, 80
KEPT = (2, *range(14, 31, 2))  # registers a routine must hand back unchanged


class Machine(Processor):
    """The camera's processor and memory with its program loaded."""

    def __init__(self, image):
        super().__init__()
        self.image = image
        self.m = bytearray(SIZE)
        self.running = False
        part = image[MEMORY - BASE : LOADED]
        self.m[: len(part)] = part

    def get(self, address, size):
        at = address - MEMORY
        if not 0 <= at < SIZE or address % size:
            raise Stuck(f'bad read {address:x}')
        return int.from_bytes(self.m[at : at + size], 'little')

    def put(self, address, value, size):
        at = address - MEMORY
        if not 0 <= at < SIZE or address % size:
            raise Stuck(f'bad write {address:x}')
        self.m[at : at + size] = (value & (1 << 8 * size) - 1).to_bytes(size, 'little')

    load, store = get, put

    def text(self, address):
        at = address - MEMORY
        return bytes(self.m[at : self.m.index(0, at)])

    def call(self, entry, *args, limit=3000000):
        """Call one routine of the camera's program and return its answer."""
        outer = self.r, self.flag, self.running
        top = self.r[1] - 512 if self.running else STACK  # a stand-in may call back into the program
        self.r, self.flag, self.running = [0] * 32, False, True
        self.r[1], self.r[9] = top, RETURN
        for register in KEPT:
            self.r[register] = 0xA5A50000 + register
        for i, value in enumerate(args):
            self.r[3 + i] = value & MASK
        try:
            self.run(entry, limit)
            assert self.r[1] == top, 'stack not restored'
            assert all(self.r[k] == 0xA5A50000 + k for k in KEPT), 'registers not restored'
            return self.r[11]
        finally:
            self.r, self.flag, self.running = outer


WINDOWS = {
    'photo': 0x02082BEC,
    'video': 0x020831EC,
    'playback': 0x02082F10,
    'settings': 0x02083994,
    'options': 0x02083A9C,
    'mode': 0x02083B94,
    'message': 0x02083E88,
    'date': 0x02083474,
    'prompt': 0x02083D5C,
    'version': 0x02083F84,
    'no files': 0x02083C84,
    'delete': 0x020841B0,
}
SETTINGS = 0x020827B4  # the settings list the camera hands to its settings screen
OK, PREVIOUS, NEXT, MODE, MENU = 0x1C, 0x1E, 0x20, 0x25, 0x26  # buttons
TICK = 0x0B  # the once-a-second update

MODES = {'photo': 4, 'video': 2, 'playback': 5}
START_UP = (0x02033A3C, 0x0204AF18, 0x02002C08, 0x02004990, 0x0200506C)
MODE_NOW = 0x0208A1C0  # followed by the mode it came from
CARD = 0x0208D11C  # facts about the memory card and what is on it
FRONT = 0x0208A4DC  # which window is in front
LENS_FACTS = 0x0208BFA0
LENS_CHIP = 0x39  # this camera's lens chip type
LAST_EVENT = 45
# Places in the unused memory above the stack
ARGUMENTS, EVENT_BOX, TEXT_BOX = STACK, STACK + 0x1000, STACK + 0x2000
MODE_FACTS, LENS_BOX = STACK + 0x3000, STACK + 0x3100


def answer(value):
    """A stand-in that does nothing and gives this answer."""
    return lambda c, r: value


class Camera(Machine):
    """A started camera: its own code has loaded the icons, menu words, saved settings and windows."""

    def __init__(self, image, card=True, time=(2026, 12, 28, 18, 30, 5), gb=58.0):
        super().__init__(image)
        self.sensor = []  # every (setting, value) sent to the lens chip
        self.window, self.name = 0, ''
        self.replace_hardware()
        self.start_up()
        self.clock(*time)
        self.connect_lens()
        self.insert_card(card, gb)

    def replace_hardware(self):
        self.stubs.update(
            {
                0x02032358: self.flash,
                0x0204B61C: answer(FB),  # where the picture is kept
                0x0202F5FC: answer(0),  # not rotated
                0x0201FF8C: answer(0),  # memory cache upkeep
                0x0204B6C4: lambda c, r: self.paint(),  # 'show it now' would wait for the real screen
                0x02033128: answer(0),  # debug text, which would wait for a serial cable
                0x02020620: self.spare,  # start-up of the processor: only the free memory matters here
            }
        )

    def start_up(self):
        for step in START_UP:
            self.call(step)
        self.put(0x0208BFD0, H, 2)
        self.put(0x0208BFD2, W, 2)
        self.call(0x0204E0A0, 0x020842B8, 0x80000036)  # icons
        self.call(0x02005F14, 0)
        self.call(0x0201F420)
        self.call(0x02005708)

    def connect_lens(self):
        self.stubs.update(
            {
                0x02048F70: self.lens,
                0x0202AADC: answer(0),
                0x02049998: answer(640),
                0x02002A58: answer(0),  # saving settings: kept in memory only
            }
        )
        self.put(LENS_FACTS, LENS_BOX, 4)
        self.put(LENS_BOX + 64, LENS_CHIP, 4)
        for mode in MODES.values():
            self.put(MODE_NOW + 12 + 4 * mode, MODE_FACTS, 4)  # these modes exist

    def insert_card(self, card, gb):
        """A pretend memory card with a few files."""
        self.stubs.update(
            {
                0x0200257C: lambda c, r: self.string('PHO00012.JPG'),
                0x02000E70: answer(12),
                0x02032648: answer(0),
                0x020095B8: answer(0),
                0x0204784C: self.size,
                0x02047870: self.size,
            }
        )
        self.put(CARD + 1, 4, 1)
        self.put(CARD + 60, 4, 4)
        self.put(CARD + 52, 11, 4)
        self.put(CARD + 5, 2 if card else 0, 1)
        self.put(CARD + 84, int(gb * (1 << 20)), 4)

    @staticmethod
    def flash(c, r):
        a, to, n = r[3], r[4], r[5]
        assert a + n <= len(c.image)
        c.m[to - MEMORY : to - MEMORY + n] = c.image[a : a + n]

    def clock(self, *time):
        at = self.call(0x0203093C)
        self.put(at, time[0], 2)
        for i, v in enumerate(time[1:]):
            self.put(at + 2 + i, v, 1)
        self.put(0x0208A6C9, 0x3E, 1)  # 'every part of the date changed': write all of it

    def string(self, text):
        at = TEXT_BOX - MEMORY
        self.m[at : at + len(text) + 1] = text.encode() + b'\0'
        return TEXT_BOX

    def lens(self, c, r):
        self.sensor.append((self.get(r[3], 1), self.get(r[3] + 1, 1)))

    def spare(self, c, r):
        self.put(r[3], 0x0209F1C0, 4)
        self.put(r[4], 0x021F0000, 4)

    def size(self, c, r):
        self.put(r[3], 3264, 2)
        self.put(r[4], 2448, 2)

    def paint(self):
        return self.call(0x0201F168)

    def open(self, name, *args):
        for i, v in enumerate(args):
            self.put(ARGUMENTS + 4 * i, v, 4)
        self.window = self.call(0x02011D80, WINDOWS[name], len(args))
        assert self.window, f'{name} did not open'
        self.name = name
        self.paint()
        return self

    def start(self, name):
        """Photo, video or playback, as the camera itself switches to them."""
        for at in (MODE_NOW, MODE_NOW + 4):
            self.put(at, MODES[name], 4)
        return self.open(name).event(TICK)

    def handler(self, number):
        """The routine the front window has for this event, or None."""
        pairs = self.get(self.get(self.window + 132, 4), 4)
        while (n := self.get(pairs, 4)) != number:
            if n > LAST_EVENT:
                return None
            pairs += 8
        return self.get(pairs + 4, 4)

    def event(self, number, *args):
        """What a button press or the one-second tick does, on the front window."""
        self.window = self.get(FRONT, 4)
        routine = self.handler(number)
        if routine is None:
            return self  # this screen ignores that event
        for i, v in enumerate(args):
            self.put(EVENT_BOX + 4 * i, v, 4)
        self.call(routine, self.window, len(args), EVENT_BOX)
        self.window = self.get(FRONT, 4)
        self.paint()
        return self

    def press(self, button):
        return self.event(button, 0)

    def item(self, number):
        """Facts about one item on the open screen."""
        p = self.call(0x02019FE0, self.window, number)
        if not p:
            return None
        return {
            'box': tuple(self.get(p + 2 * i, 2) for i in range(4)),
            'shown': bool(self.call(0x0201E838, p)),
            'value': self.get(p + 56, 4),
            'at': p,
        }

    def words(self, number):
        return self.text(self.item(number)['value']).decode('latin1')

    def pixels(self):
        return bytes(self.m[FB - MEMORY : FB - MEMORY + W * H])

    def overlay(self):
        """The screen alone, see-through where the lens picture shows."""
        table = colours(self.image)
        im = Image.new('RGBA', (W, H))
        im.frombytes(b''.join(bytes(table[v]) for v in self.pixels()))
        return im

    def picture(self, behind=None, scale=4):
        """The screen as an image. `behind` is what the lens sees."""
        im = (behind or scene()).resize((W, H)).convert('RGB')
        top = self.overlay()
        im.paste(top, (0, 0), top)
        return im.resize((W * scale, H * scale), 0)


def scene():
    """A made-up view for the camera to look at, so no personal photo is needed."""
    im = Image.new('RGB', (640, 320))
    d = ImageDraw.Draw(im)
    for y in range(320):
        d.line([(0, y), (640, y)], fill=(110 + y // 4, 160 + y // 6, 215 - y // 8))
    d.ellipse([430, 40, 500, 110], fill=(255, 226, 150))
    d.polygon([(0, 230), (150, 90), (290, 230)], fill=(92, 108, 134))
    d.polygon([(180, 230), (340, 120), (520, 230)], fill=(74, 90, 116))
    d.rectangle([0, 225, 640, 320], fill=(84, 132, 82))
    d.polygon([(280, 320), (330, 225), (345, 225), (430, 320)], fill=(196, 176, 140))
    return im
