"""The date on videos and on the short preview after a photo, in the style of the date on photos.

date_stamp.py draws the date for pictures that are 640 dots wide and sends all others to the camera's own
routines. Here those get our digits too: the same ones on small pictures, and larger ones, 20 dots tall, on
anything wider than 640. The layer has one colour and no shades, so these are plain dots.
For photos nothing changes.
"""

from assembler import call
from date_stamp import CALLS, COLOUR, COLOURS, FIRST_BYTE, ORDER, PHOTO_WIDE, SIGN, code, yuv
from date_stamp import START as PHOTO_CODE

PLACE_LAYER = 0x020336D0  # the camera's own: place(layer, x, y)
PLACE_CALLS = (0x02045EE4, 0x02045FC4)  # preview; photo and video
LARGE, SMALL = 5, 6  # letter sets; date_stamp uses 4 and the camera 0, 1 and 3
LARGE_HEIGHT, SMALL_HEIGHT = 32, 12  # rows the layer is lifted from the bottom, besides the camera's own 8
LARGE_ROOM, SMALL_ROOM = 34 + 188, 8 + 94  # from the left edge of the date to the picture's right edge
ROWS, DIGIT, SIGN_WIDE = 20, 2, 1  # bytes in a row of a digit and of a sign
# Twenty rows for each of 0-9 (16 dots wide), then '.', ' ' and ':' (8 dots wide). Made by draw_stamp.py.
FONT = bytes.fromhex(
    '000007c01ff03ff03c783838783c783c783c783c783c783c783c783c783c38383c781ff01fe007c0'  # 0
    '000003c00fc01fc03fc033c023c003c003c003c003c003c003c003c003c003c003c03ffc3ffc3ffc'  # 1
    '000007c01ff03ff83c78783c783c0038007800f801f003e007c00f801e003c007c007ffc7ffc7ffc'  # 2
    '00000fc01ff03ff87c78783c003c0038007807f007c007f00078003c003c783c787c7ff83ff00fe0'  # 3
    '000000f001f001f003f0077007700e701c701c70387070707070fffefffe7ffe0070007000700070'  # 4
    '00003ff83ff83ff83800380038003be03ff07ff87c7c003c003c003c003c783c7c7c3ff81ff00fc0'  # 5
    '000007e00ff01ff83c783838780078007be07ff07ff87c7c783c783c783c383c3c7c1ff80ff007e0'  # 6
    '00007ffc7ffc7ffc00380078007000f000e001e003c003c00780078007800f000f000f000f000f00'  # 7
    '00000fe01ff03ff83c78783c783c38383c781ff00fe03ff8783c783c783c783c783c3ff81ff80fe0'  # 8
    '00000fc01ff03ff07c787838783c783c783c7c7c3ffc1ffc0fbc003c003c38783c783ff01fe00fc0'  # 9
    '000000000000000000000000000000003c3c3c3c'  # full stop
    '0000000000000000000000000000000000000000'  # space
    '0000000000383838380000000000000038383838'  # colon
)


def video_pick(a):
    """In place of date_stamp's pick(width): sizes other than a photo's get our letters and colour too."""
    a.andi(3, 3, 0xFFFF)
    a.sfeqi(3, PHOTO_WIDE)
    a.bnf('other')
    a.addi(5, 0, 0)
    a.const(4, a.address('stamp_x'))
    a.sw(4, 0, 5)
    a.go(PHOTO_PICK)
    a.label('other')
    a.const(4, COLOURS)
    for offset, value in zip((8, 4, 0), yuv(COLOUR), strict=True):
        a.addi(5, 0, value)
        a.sw(4, offset, 5)
    a.addi(11, 0, SMALL_HEIGHT << 8 | SMALL)
    a.addi(5, 3, -SMALL_ROOM)
    a.sfgeui(3, PHOTO_WIDE)
    a.bnf('small')
    a.addi(11, 0, LARGE_HEIGHT << 8 | LARGE)
    a.addi(5, 3, -LARGE_ROOM)
    a.label('small')
    a.srli(5, 5, 4)
    a.slli(5, 5, 4)
    a.const(4, a.address('stamp_x'))
    a.sw(4, 0, 5)
    a.jr(9)


def video_place(a):
    """place(layer, x, y): at the x that video_pick worked out, or for photos the one given."""
    a.const(6, a.address('stamp_x'))
    a.lwz(6, 6, 0)
    a.sfeqi(6, 0)
    a.bf('photo')
    a.move(4, 6)
    a.label('photo')
    a.go(PLACE_LAYER)


def video_draw(a):
    """draw(text, layer, layer width, letter set)"""
    a.andi(6, 6, 255)
    a.sfeqi(6, SMALL)
    a.bnf('not small')
    a.addi(4, 4, -FIRST_BYTE)  # the photo's digits, from the start of the layer
    a.addi(6, 0, 4)
    a.label('not small')
    a.sfeqi(6, LARGE)
    a.bf('large')
    a.go(PHOTO_DRAW)
    a.label('large')
    large_rows(a)


def large_rows(a):
    """r7 row, r8 place in the row, r12 what comes next in ORDER."""
    a.andi(5, 5, 0xFFFF)
    a.srli(5, 5, 3)
    a.move(11, 4)
    a.addi(7, 0, 0)
    a.label('row')
    a.move(8, 4)
    a.const(12, a.address('stamp_font') + len(FONT))
    a.label('next')
    a.lbz(13, 12, 0)
    a.addi(12, 12, 1)
    a.sfgeui(13, 255)
    a.bf('row done')
    a.const(15, a.address('stamp_font'))
    a.sfgeui(13, SIGN)
    a.bf('sign')
    one_digit(a)
    a.j('next')
    a.label('sign')
    one_sign(a)
    a.j('next')
    a.label('row done')
    a.add(4, 4, 5)
    a.addi(7, 7, 1)
    a.sfeqi(7, ROWS)
    a.bnf('row')
    a.jr(9)


def one_digit(a):
    a.add(13, 13, 3)
    a.lbz(13, 13, 0)
    a.addi(13, 13, -ord('0'))
    a.addi(17, 0, ROWS)
    a.mul(13, 13, 17)
    a.add(13, 13, 7)
    a.add(13, 13, 13)
    a.add(13, 13, 15)
    a.lbz(17, 13, 0)
    a.sb(8, 0, 17)
    a.lbz(17, 13, 1)
    a.sb(8, 1, 17)
    a.addi(8, 8, 2)


def one_sign(a):
    a.addi(13, 13, -SIGN - 10)
    a.addi(17, 0, ROWS)
    a.mul(13, 13, 17)
    a.add(13, 13, 7)
    a.add(13, 13, 15)
    a.lbz(17, 13, 10 * DIGIT * ROWS)
    a.sb(8, 0, 17)
    a.addi(8, 8, 1)


PHOTO_PICK, PHOTO_DRAW = (code(PHOTO_CODE)[1][name] for name in ('pick', 'draw'))
ROUTINES = (video_pick, video_place, video_draw)


def tables(at):
    """Data the routines need. `stamp_x` is written while the camera runs."""
    return {'stamp_font': FONT + ORDER + bytes(-len(FONT + ORDER) % 4), 'stamp_x': bytes(4)}


def hooks(at):
    """{address: (old instruction, new instruction)}"""
    old = code(PHOTO_CODE)[1]
    new = {'pick': 'video_pick', 'draw': 'video_draw'}
    out = {a: (call(a, old[name]), call(a, at[new[name]])) for a, (_, name) in CALLS.items()}
    return out | {a: (call(a, PLACE_LAYER), call(a, at['video_place'])) for a in PLACE_CALLS}
