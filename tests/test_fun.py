"""The Fun mode, as built, in the pretend camera: opening it, every item, every button, every fault."""

import inspect
import io
import itertools
import struct
from functools import cache

import pytest
from PIL import Image

import build
import fun_app
import fun_entry
import new_look
from firmware import BASE, changed_blocks, original
from fun_camera import BATTERY, CARD, RECORDER, STATE, FunCamera
from fun_compiler import Program
from simulator import MENU, MODE, NEXT, OK, PREVIOUS, STACK

SMALL = {'size': (32, 16), 'clip': 9, 'hidden': ()}  # a tiny GIF; the full size takes minutes here
FILE, AT = fun_app.make(**SMALL)
BOOTH, GIF, BOOM, TIME, HYPER, SURPRISE, LIVE = range(7)
ALL = range(7)
FILTER = STATE + 102


@cache
def image():
    return build.build()[1]


@cache
def image_before():
    """The same firmware without Fun."""
    return build.changed(original(), [c for c in build.CHANGES if c is not fun_entry])


def check(name, good, *seen):
    assert good, (name, *seen)


def at_list(file=FILE, card=4, **more):
    """A camera in Fun mode, reached from Video with the Mode button."""
    c = FunCamera(image(), {'FUN.BIN': bytearray(file)} if file else {}, card).begin(2)
    for name, value in more.items():
        setattr(c, name, value)
    return c.push(MODE)


def in_item(n, start=True, **more):
    c = at_list(**more)
    for _ in range(n):
        c.push(NEXT)
    c.push(OK)
    return c.push(OK) if start else c


def var(c, name):
    """A variable of the card program."""
    program = c.get(c.get(0x0208A1CC + 12, 4) + 12, 4) - AT['leave']
    return c.get(program + variables()[name], 4)


@cache
def variables():
    """Where each variable is, found by building the program again."""
    p = Program(
        fun_app.source(),
        fun_app.data(ALL),
        fun_app.numbers(False, len(ALL), False, SMALL['size'], SMALL['clip']),
    )
    body, _ = p.build('start')
    code = len(body) - (len(p.data) + 3 & ~3)
    return {k: code + p.places[k][0] for k in ('view', 'item', 'state', 'shots')}


def photos(c):
    return [x for x in c.log if x[0] == 'photo']


def clean(c, why):
    """Nothing left open, recording or borrowed."""
    check(
        why,
        not c.open_files and c.get(RECORDER, 1) == 0 and c.get(FILTER, 1) == c.start_filter,
        c.open_files,
        c.get(RECORDER, 1),
    )


FunCamera.start_filter = 0


# ---- The firmware part
def test_modes():
    c = FunCamera(image(), {'FUN.BIN': bytearray(FILE)}).begin(4)
    seen = []
    for _ in range(9):
        c.push(MODE)
        seen.append('fun' if c.in_fun() else c.mode())
    check('mode order', seen == [2, 'fun', 5, 4] * 2 + [2], seen)


def bad_files():
    f = FILE
    cut, longer = f[: len(f) // 2], f + bytes(8)
    turned = bytearray(f)
    turned[len(f) // 2] ^= 1
    body = f[fun_entry.HEADER :]
    return {
        'empty': b'',
        'header only': f[: fun_entry.HEADER],
        'half': cut,
        'too long': longer,
        'one bit wrong': bytes(turned),
        'other version': fun_entry.pack(body, version=9),
        'other file': b'FUX' + f[3:],
        'far too big': fun_entry.pack(bytes(0x10004)),
        'nonsense': bytes(range(256)) * 40,
    }


def refused(c, why):
    """The message shows, Mode moves on and nothing stays behind."""
    record = c.get(0x0208A1CC + 12, 4)
    check(why, c.in_fun() and c.get(record + 12, 4) == 0 and not c.open_files, c.mode())
    picture = c.pixels()
    check(why + ': a message shows', len(set(picture)) > 1)
    c.push(MODE)
    check(why + ': Mode moves on', c.mode() == 5, c.mode())
    c.push(MODE)
    check(why + ': photo works', c.mode() == 4)
    return bytes(picture)


def test_bad_files():
    seen = {name: refused(at_list(file), name) for name, file in bad_files().items() if file}
    check('all bad files get the same message', len(set(seen.values())) == 1)
    missing = refused(at_list(None), 'missing')
    no_card = refused(at_list(card=0), 'no card')
    check('three messages', len({missing, no_card, *seen.values()}) == 3)


def test_no_memory():
    c = FunCamera(image(), {'FUN.BIN': bytearray(FILE)}).begin(2)
    c.stubs[0x02033BBC] = lambda c, r: 0
    c.push(MODE)
    refused(c, 'no memory')


def test_again():
    c = at_list()
    free = c.call(0x02033D80)
    reads = []
    real = c.stubs[0x0205F1F0]
    c.stubs[0x0205F1F0] = lambda c, r: reads.append(1) or real(c, r)
    for _ in range(12):
        for _ in range(4):
            c.push(MODE)
        check('in Fun again', c.in_fun())
    check('loaded once', not reads and c.call(0x02033D80) == free, reads, free)


def test_try_again():
    c = at_list(None)
    c.files['FUN.BIN'] = bytearray(FILE)
    c.queue.append(1)
    c.loop(4)
    check(
        'opens once the file is there',
        len(set(c.pixels())) > 5 and c.get(c.get(0x0208A1CC + 12, 4) + 12, 4) != 0,
    )


def test_others_same():
    """Photo, video, playback and settings look exactly as without Fun, also after Fun was used."""
    base = image_before()
    for mode in (4, 2, 5):
        a, b, used = FunCamera(base).begin(mode), FunCamera(image()).begin(mode), at_list()
        used.call(0x02006BDC, mode, 0)
        used.loop(3)
        for c in (a, b, used):  # the clock on the screen shows the same moment
            c.loop(2)
        check('same screen', a.pixels() == b.pixels() == used.pixels(), mode)
        for c in (a, b, used):
            c.push(MENU)
        check('same menu', a.pixels() == b.pixels() == used.pixels(), mode)


def test_only_two_blocks_change():
    assert changed_blocks(image_before(), image()) == [0x9000, 0x4C000]


@pytest.mark.parametrize('place', ['mode', 'room'])
def test_an_unexpected_image_is_refused(place):
    odd = bytearray(image_before())
    at = fun_entry.MODE[0] if place == 'mode' else new_look.free_room()[0]
    odd[at + 8 - BASE] ^= 1
    with pytest.raises(AssertionError):
        fun_entry.patch(bytes(odd))


# ---- The list
def test_list():
    c = at_list()
    first, seen = c.pixels(), []
    for _ in ALL:
        c.push(NEXT)
        seen.append(var(c, 'item'))
    check('forward', seen == [1, 2, 3, 4, 5, 6, 0] and c.pixels() == first, seen)
    c.push(PREVIOUS)
    check('back over the top', var(c, 'item') == 6)
    c.push(PREVIOUS, 1, 1)
    c.push(PREVIOUS, 1, 1)
    c.push(PREVIOUS, 2, 1)
    check('held', var(c, 'item') == 4, var(c, 'item'))
    c.push(OK, 1), c.push(OK, 2), c.push(MODE, 2)
    check('holding or letting go of OK opens nothing', var(c, 'view') == 1 and c.in_fun())


def test_all_buttons():
    """Every item: open, start, Menu back to the list, Mode away; ready and running."""
    for n in ALL:
        for start in (False, True):
            for button in (MENU, MODE):
                c = in_item(n, start)
                check('item open', var(c, 'view') == 2, n)
                c.push(button)
                where = var(c, 'view')
                check(
                    'left',
                    where == 1
                    and c.mode() == (5 if button == MODE else 2 if n in (GIF, BOOM, TIME, LIVE) else 4),
                    n,
                    where,
                    c.mode(),
                )
                clean(c, f'item {n} left')
                before = c.photos, len(c.files)
                c.loop(80)
                check('nothing goes on', (c.photos, len(c.files)) == before, n)


def test_other_messages():
    """The camera itself changes mode or a stray button comes: Fun must end cleanly too."""
    for n in ALL:
        c = in_item(n)
        for b in (NEXT, PREVIOUS, 29, 31, 33, 36, 39):
            c.push(b, passes=1)
        c.call(0x02006BDC, 4, 0)
        c.loop(3)
        check('photo mode', c.mode() == 4 and not c.in_fun())
        clean(c, 'after a sudden change')


# ---- The items
def test_booth():
    c = in_item(BOOTH)
    c.loop(500)
    at = [x[1] for x in photos(c)]
    check('4 photos', c.photos == 4 and all(3800 < b - a < 4100 for a, b in itertools.pairwise(at)), at)
    c.push(OK), c.push(OK), c.loop(10)
    c.push(OK), c.loop(200)
    check('OK stops', c.photos == 4)


def test_time_lapse_is_one_video():
    c = in_item(TIME, False)
    c.put(RECORDER + 76, 600000, 4)
    c.push(OK), c.loop(1000)
    steps = [b - a for a, b in itertools.pairwise(c.kept)]
    check('one frame a second', len(c.kept) >= 32 and all(abs(s - 1000) <= 40 for s in steps), steps)
    check('no drift', abs(c.kept[-1] - c.kept[0] - 1000 * len(steps)) <= 40)
    check('count', var(c, 'shots') == len(c.kept) and not photos(c))
    check('may run for hours', c.get(RECORDER + 76, 4) == 6 * 3600 * 1000)
    awake = [t for k, t, *_ in c.log if k == 'awake']
    check('stays on', max(b - a for a, b in itertools.pairwise(awake)) < 2100)


def test_time_lapse_ends_with_a_finished_clip():
    c = in_item(TIME, False)
    c.put(RECORDER + 76, 600000, 4)
    c.push(OK), c.loop(200), c.push(OK), c.loop(50)
    check('OK stops and says so', var(c, 'state') == 0 and var(c, 'view') == 3)
    d = c.files[c.clip]
    count = struct.unpack_from('<I', d, d.index(b'avih') + 24)[0]
    check('every frame is there', count == len(frames(d)) == len(c.kept) > 5)
    check('size in the header', struct.unpack_from('<I', d, 4)[0] == len(d) - 8)
    check('recorder as before', c.get(RECORDER + 76, 4) == 600000 and c.get(RECORDER + 89, 1) == 0)
    clean(c, 'after a time-lapse')
    c.push(OK), c.push(OK), c.loop(60)
    check('a second one', len(c.files) == 3 and var(c, 'state') == 1)
    c.push(MENU)
    check('Menu ends it too', var(c, 'view') == 1 and c.get(RECORDER + 76, 4) == 600000)
    clean(c, 'after Menu')


def test_a_slow_card_does_not_break_the_beat():
    c = in_item(TIME)
    c.speed = 1700
    c.loop(12)
    c.speed = 33
    start = len(c.kept)
    c.loop(200)
    steps = [b - a for a, b in itertools.pairwise(c.kept[start + 1 :])]
    check('even again', steps and all(abs(s - 1000) <= 40 for s in steps), steps)


def test_hyper_lapse():
    for n, gap in ((HYPER, 2000),):
        c = in_item(n)
        c.loop(1500)
        at = [x[1] for x in photos(c)]
        steps = [b - a for a, b in itertools.pairwise(at)]
        check('even beat', len(at) >= 9 and all(abs(s - gap) <= 40 for s in steps), steps)
        check('count', var(c, 'shots') == len(at) == c.photos)
        awake = [t for k, t, *_ in c.log if k == 'awake']
        check('stays on', max(b - a for a, b in itertools.pairwise(awake)) < 2100)
        c.push(OK), c.loop(300)
        check('OK stops', c.photos == len(at))


def test_surprise():
    for own in (0, 3):
        c = in_item(SURPRISE, False)
        c.put(FILTER, own, 1)
        for _ in range(12):
            c.push(OK), c.loop(45)
            check('own filter back', c.get(FILTER, 1) == own)
        used = [x[2] for x in photos(c)]
        check(
            'filters',
            len(used) == 12
            and 0 not in used
            and max(used) < 9
            and all(a != b for a, b in itertools.pairwise(used)),
            used,
        )
        check('variety', len(set(used)) > 3, used)


def frames(d):
    at, out = 12, []
    while at + 8 <= len(d):
        kind, n = bytes(d[at : at + 4]), struct.unpack_from('<I', d, at + 4)[0]
        if kind == b'LIST' and d[at + 8 : at + 12] == b'movi':
            at += 12
            continue
        if kind == b'00dc':
            out.append(bytes(d[at + 8 : at + 8 + n]))
        at += 8 + n + (n & 1)
    return out


def test_boomerang():
    c = in_item(BOOM)
    c.loop(45)
    d = c.files[c.clip]
    got = frames(d)
    n = len(set(got))
    check('there and back', n >= 30 and got == got[:n] + got[n - 2 : 0 : -1], n, len(got))
    count = struct.unpack_from('<I', d, d.index(b'avih') + 24)[0]
    check(
        'finished file',
        count == len(got) and struct.unpack_from('<I', d, 4)[0] == len(d) - 8 and var(c, 'shots') == 1,
        count,
    )
    clean(c, 'after a boomerang')
    c.push(OK), c.loop(45)
    check(
        'a second one',
        len(c.files) == 3 and var(c, 'shots') == 2,
        list(c.files),
        var(c, 'shots'),
        var(c, 'state'),
        var(c, 'view'),
    )


def test_live():
    c = in_item(LIVE)
    c.loop(110)
    clip, still = c.files.get('VIDEO/MOV00001.AVI'), c.files.get('PHOTO/LIV00001.JPG')
    got = frames(clip)
    check('3 seconds of clip', 90 <= len(got) <= 94 and len(set(got)) == len(got), len(got))
    check(
        'the middle picture',
        bytes(still) == got[45].rstrip(b'\0') and Image.open(io.BytesIO(still)).size == (320, 180),
    )
    check('sound', c.sound == 1)
    clean(c, 'after a Live Photo')
    c.push(OK), c.loop(110)
    check('a second pair', 'PHOTO/LIV00002.JPG' in c.files and var(c, 'shots') == 2)


def gif_done(c, passes=120):
    c.loop(passes)
    return [bytes(v) for k, v in c.files.items() if k.endswith('.GIF')]


def test_gif():
    c = in_item(GIF)
    out = gif_done(c)
    im = Image.open(io.BytesIO(out[0]))
    check(
        'a GIF that repeats',
        len(out) == 1
        and out[0][:6] == b'GIF89a'
        and im.n_frames == 3
        and im.info['loop'] == 0
        and im.size == (32, 16),
    )
    check('clip gone', not [k for k in c.files if k.endswith('.AVI')] and ('forget', 1, 0) in c.log)
    clean(c, 'after a GIF')
    c.push(OK)
    check('the next number', len(gif_done(c)) == 2 and 'PHOTO/GIF00002.GIF' in c.files)
    wide, tall = c.get(RECORDER + 80, 2), c.get(RECORDER + 82, 2)
    check('size option back', wide << 16 | tall == c.call(0x0200534C, 14) != 0, wide, tall)


# ---- Faults
def test_faults():
    says = {}
    for n in ALL:
        for fault in ('full', 'pulled', 'battery'):
            c = in_item(n, fail_photo=None)
            c.loop(4)
            if fault == 'full':
                c.put(CARD, 3, 1), c.queue.append(0x30001)
            elif fault == 'pulled':
                c.pull_card()
            else:
                c.put(BATTERY, 1, 1), c.queue.append(0x10003)
            c.loop(200)
            check('stopped', var(c, 'state') == 0, n, fault, var(c, 'state'))
            clean(c, f'{fault} in item {n}')
            says[n, fault] = var(c, 'view')
            c.push(MODE)
            check('Mode moves on', c.mode() == 5, n, fault)
    check(
        'a message for each photo item',
        all(v == 3 for (n, _), v in says.items() if n not in (GIF, BOOM, LIVE)),
        says,
    )


def test_photo_faults():
    for n in (BOOTH, HYPER, SURPRISE):
        for fault in ('full', 'pulled', 'other'):
            c = in_item(n, fail_photo=fault)
            c.loop(150)
            check('message', var(c, 'view') == 3 and var(c, 'state') == 0 and c.photos == 0, n, fault)
            check('tried once', len(photos(c)) == 1, photos(c))
            clean(c, 'failed photo')


def test_no_start():
    for n in ALL:
        for card in (0, 3, 2):
            c = in_item(n, False)
            c.put(CARD, card, 1)
            c.push(OK), c.loop(30)
            check(
                'does not start', var(c, 'state') == 0 and var(c, 'view') == 3 and len(c.files) == 1, n, card
            )
            c.push(OK)
            check('OK closes the message', var(c, 'view') == 2)


def pull_after(n, steps):
    """Pull the card at the given card access after the item started."""
    c = in_item(n)
    left = [steps]
    for a in (0x0205F0B0, 0x0205F1F0, 0x0205F268, 0x0205F2E0):

        def access(c, r, real=c.stubs[a]):
            left[0] -= 1
            if left[0] == 0:
                c.pull_card()
            return real(c, r)

        c.stubs[a] = access
    c.loop(110)
    return c, left[0] <= 0


def test_pulled_each_step():
    done = {}
    for n in (GIF, BOOM, LIVE):
        steps, more = 1, True
        while more:
            c, more = pull_after(n, steps)
            if more:
                check('ends', var(c, 'state') == 0, n, steps, var(c, 'state'))
                clean(c, f'pulled at step {steps}')
                steps += 1 if steps < 20 else 40 if n == LIVE else 12
        done[n] = steps


def test_gif_faults():
    for name in ('decode', 'memory', 'full'):
        c = in_item(GIF, False)
        if name == 'decode':
            c.fail_decode = True
        real = c.stubs.get(0x02033BBC)
        c.push(OK)
        while c.get(RECORDER, 1):
            if name == 'memory' and c.get(RECORDER + 108, 4) >= 7:
                c.stubs[0x02033BBC] = lambda c, r: 0
            c.loop()
        if name == 'full':
            c.room = 300
        c.loop(100)
        check('message', var(c, 'view') == 3 and var(c, 'state') == 0, name)
        check(
            'no half GIF, clip kept',
            [k[-3:] for k in c.files if k != 'FUN.BIN'] == ['AVI'],
            name,
            list(c.files),
        )
        clean(c, name)
        assert real is None


def test_stack():
    deep = {}
    for n in ALL:
        c = in_item(n)
        c.deepest = STACK
        c.loop(120)
        c.push(MENU)
        deep[n] = STACK - c.deepest


def test_without_gif():
    file, _ = fun_app.make(hidden=(GIF, LIVE))
    c = at_list(file)
    first = c.pixels()
    for _ in range(5):
        c.push(NEXT)
    check('five items', c.pixels() == first)


def test_the_real_list():
    c = at_list(fun_app.make()[0])
    seen = [c.pixels()]
    for _ in range(4):
        c.push(NEXT)
        seen.append(c.pixels())
    check('four items, then the first again', len(set(seen)) == 4 and seen[4] == seen[0])
    hidden = inspect.signature(fun_app.make).parameters['hidden'].default
    names = [name for i, (name, _) in enumerate(fun_app.ITEMS) if i not in hidden]
    check('order', names == ['Photo Booth', 'Boomerang', 'Time-lapse', 'Surprise Filter'])
