"""Drawing. Everything goes through dot(), fill() and the letter sets; the camera can keep its screen turned."""

# The camera's own routines
rotation = firmware(0x0202F5FC)
picture = firmware(0x0204B61C)
flush = firmware(0x0201FF8C)
fill_box = firmware(0x0204C56C)
mark_changed = firmware(0x0201F078)

SCREEN_HIGH, SCREEN_WIDE = 0x0208BFD0, 0x0208BFD2
CLEAR, SOLID_BLACK = 249, 1  # the camera's own see-through colour, and black

turn = word(0)
canvas = word(0)
high = word(0)
wide = word(0)
box = room(8)
digits = room(12)


def aim():
    """Look up once per picture where and how to draw."""
    global turn, canvas, high, wide
    turn = rotation()
    canvas = picture()
    high = u16(SCREEN_HIGH)
    wide = u16(SCREEN_WIDE)


def fill(x, y, w, h, colour):
    put16(box, x)
    put16(box + 2, x + w - 1)
    put16(box + 4, y)
    put16(box + 6, y + h - 1)
    fill_box(box, colour)


def step_right():
    size = high if turn == 4 or turn == 5 else 1
    return -size if turn == 3 or turn == 4 else size


def step_down():
    size = 1 if turn == 4 or turn == 5 else wide
    return -size if turn == 3 or turn == 5 else size


def place(x, y):
    if turn == 3 or turn == 4:
        x = wide - 1 - x
    if turn == 3 or turn == 5:
        y = high - 1 - y
    if turn == 4 or turn == 5:
        return x * high + y
    return y * wide + x


def blit(x, y, w, h, dots, ramp):
    """Draw one letter. Shade 0 leaves the screen as it is."""
    right = step_right()
    row = canvas + place(x, y)
    n = 0
    for j in range(0, h):
        at = row
        for i in range(0, w):
            if (n & 3) == 0:
                four = u8(dots + (n >> 2))
            if four & 3:
                put8(at, u8(ramp + (four & 3) - 1))
            four = four >> 2
            n += 1
            at += right
        row += step_down()


def glyph(letters, code):
    return letters + 6 * (code - 32)


def draw_glyph(x, y, letters, code, ramp):
    """Returns how far to move on."""
    g = glyph(letters, code)
    if u8(g + 2) > 0 and x >= 0 and x + u8(g + 2) <= 160 and y + u8(g + 4) + u8(g + 3) <= 80:
        blit(x, y + u8(g + 4), u8(g + 2), u8(g + 3), letters + u16(g), ramp)
    return u8(g + 5)


def width(words, letters):
    total = 0
    while u8(words):
        total += u8(glyph(letters, u8(words)) + 5)
        words += 1
    return total


def text(x, y, words, letters, ramp):
    while u8(words):
        x += draw_glyph(x, y, letters, u8(words), ramp)
        words += 1
    return x


def text_right(x, y, words, letters, ramp):
    text(x - width(words, letters), y, words, letters, ramp)


def text_middle(y, words, letters, ramp):
    text((160 - width(words, letters)) // 2, y, words, letters, ramp)


def pill(x, y, w, h, letters, ramp):
    """A box with rounded ends; the ends are letters 123 and 125 of a set."""
    draw_glyph(x, y, letters, 123, ramp)
    draw_glyph(x + w - 4, y, letters, 125, ramp)
    fill(x + 4, y, w - 8, h, u8(ramp + 2))


def number(value):
    """A number as text. It stays valid until the next call."""
    at = digits + 11
    put8(at, 0)
    if value < 0:
        value = 0
    while True:
        at -= 1
        put8(at, 48 + value % 10)
        value = value // 10
        if value == 0:
            return at


def pick(names, i):
    """Text number i of a list made by the builder."""
    return names + u16(names + 2 * i)


def join(to, words):
    """Copy text and return the place of its end."""
    while u8(words):
        put8(to, u8(words))
        words += 1
        to += 1
    put8(to, 0)
    return to


def icon(n, x, y, ramp):
    draw_glyph(x, y, ICONS, 32 + n, ramp)
