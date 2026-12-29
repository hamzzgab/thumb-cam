"""Routines that draw smooth letters and rounded boxes on the camera's screen. Arguments are in r3 to r8."""

from smooth_letters import FIRST, LOW

# The camera's own routines
ROTATION, PICTURE, FLUSH, READ, FILL = 0x0202F5FC, 0x0204B61C, 0x0201FF8C, 0x02032358, 0x0204C56C
SIZES = 0x0208BFD0  # screen height, then width
AT_LEFT, AT_RIGHT, CENTRE = 1, 4, 2
MOST_AT_ONCE = 15  # bytes read from the storage chip in one go


def read(a):
    """read(place, to, count): copy from the storage chip in pieces of at most 15 bytes.
    Hardware fetches longer pieces. It rounds up to 16 and would write past the end of a small buffer."""
    a.begin(0, 2, 14, 18)
    a.take(2, 14, 18)
    a.label('more')
    a.sfeqi(18, 0)
    a.bf('done')
    a.addi(5, 0, MOST_AT_ONCE)
    a.sfgeu(18, 5)
    a.bf('full')
    a.move(5, 18)
    a.label('full')
    a.move(3, 2)
    a.move(4, 14)
    a.add(2, 2, 5)
    a.add(14, 14, 5)
    a.sub(18, 18, 5)
    a.jal(READ)
    a.j('more')
    a.label('done')
    a.end()


def flush(a):
    """flush(): make sure the finished picture reaches the screen's memory."""
    a.begin(0)
    a.jal(PICTURE)
    a.move(3, 11)
    a.const(5, SIZES)
    a.lhz(4, 5, 0)
    a.lhz(5, 5, 2)
    a.mul(4, 4, 5)
    a.jal(FLUSH)
    a.end()


# ---- blit: r2 x, r14 y, r18 wide, r20 rows left, r22 dots, r24 ramp, r26 way the screen is turned


def blit(a):
    """blit(x, y, w, h, dots, ramp): draw one letter. Shade 0 leaves the screen as it is.
    The four cases are the ways the camera's own drawing code can turn the screen."""
    a.begin(0, 2, 14, 18, 20, 22, 24, 26)
    a.take(2, 14, 18, 20, 22, 24)
    a.jal(ROTATION)
    a.move(26, 11)
    a.jal(PICTURE)
    a.const(5, SIZES)
    a.lhz(6, 5, 2)  # wide
    a.lhz(5, 5, 0)  # high
    choose_direction(a)
    find_first_dot(a)
    a.mul(26, 5, 6)  # dots on the screen: nothing is written past them
    a.addi(12, 0, 0)  # dots done
    a.label('row')
    a.sfeqi(20, 0)
    a.bf('done')
    a.move(6, 7)
    a.move(5, 18)
    draw_dots(a)
    a.add(7, 7, 4)
    a.addi(20, 20, -1)
    a.j('row')
    a.label('done')
    a.end()


def choose_direction(a):
    """r3 step right and r4 step down, 1 or -1. Counts x and y from the far side where needed."""
    a.addi(3, 0, 1)
    a.addi(4, 0, 1)
    a.addi(7, 26, -3)
    a.sfgeui(7, 2)
    a.bf('x runs on')
    a.sub(2, 6, 2)  # 3 and 4 run from the right
    a.addi(2, 2, -1)
    a.addi(3, 0, -1)
    a.label('x runs on')
    a.sfeqi(26, 3)
    a.bf('y back')
    a.sfeqi(26, 5)
    a.bnf('y runs on')
    a.label('y back')
    a.sub(14, 5, 14)  # 3 and 5 run from the bottom
    a.addi(14, 14, -1)
    a.addi(4, 0, -1)
    a.label('y runs on')


def find_first_dot(a):
    """r7 place of the first dot; the steps become distances in memory."""
    a.addi(7, 26, -4)
    a.sfgeui(7, 2)
    a.bf('rows')
    a.mul(7, 2, 5)  # 4 and 5 are stored column by column
    a.add(7, 7, 14)
    a.mul(3, 3, 5)
    a.j('go')
    a.label('rows')
    a.mul(7, 14, 6)
    a.add(7, 7, 2)
    a.mul(4, 4, 6)
    a.label('go')


def draw_dots(a):
    """One row: r6 place, r5 dots left."""
    a.label('dot')
    a.andi(8, 12, 3)
    a.sfnei(8, 0)
    a.bf('have')
    a.lbz(2, 22, 0)  # four dots in every byte
    a.addi(22, 22, 1)
    a.label('have')
    a.andi(8, 2, 3)
    a.srli(2, 2, 2)
    a.addi(12, 12, 1)
    a.sfeqi(8, 0)
    a.bf('skip')
    a.sfgeu(6, 26)
    a.bf('skip')
    a.add(8, 8, 24)
    a.lbz(8, 8, -1)
    a.add(14, 11, 6)
    a.sb(14, 0, 8)
    a.label('skip')
    a.add(6, 6, 3)
    a.addi(5, 5, -1)
    a.sfnei(5, 0)
    a.bf('dot')


# ---- text: r14 x, r18 y, r20 words, r22 letters, r24 ramp, r26 side, r28 width, r30 drawing,
# r2 next character


def text(a):
    """text(x, y, words, letters, ramp, side): draw words from x, or ending at x (AT_RIGHT).
    Returns the width. Without a ramp it only measures."""
    a.begin(72, 2, 14, 18, 20, 22, 24, 26, 28, 30)
    a.take(14, 18, 20, 22, 24, 26)
    a.addi(28, 0, 0)
    a.addi(30, 0, 0)  # 0 while measuring, 1 while drawing
    a.label('again')
    a.move(2, 20)
    a.label('next')
    a.lbz(5, 2, 0)
    a.sfeqi(5, 0)
    a.bf('end of words')
    a.addi(2, 2, 1)
    read_record(a)
    a.sfeqi(30, 0)
    a.bnf('draw')
    a.add(28, 28, 12)
    a.j('next')
    a.label('draw')
    draw_letter(a)
    a.j('next')
    a.label('end of words')
    draw_after_measuring(a)
    a.label('done')
    a.move(11, 28)
    a.end()


def read_record(a):
    """Fetch what the letter table says about character r5 to the stack; r12 = steps to the next letter."""
    a.addi(5, 5, -FIRST)
    a.slli(5, 5, 2)
    a.add(3, 22, 5)
    a.addi(4, 1, 0)
    a.addi(5, 0, 4)
    a.our('read')
    a.lhz(12, 1, 2)
    a.srli(12, 12, 12)


def draw_letter(a):
    a.lhz(6, 1, 2)
    a.andi(5, 6, 15)
    a.sfeqi(5, 0)
    a.bf('blank')
    read_dots(a)
    a.lhz(12, 1, 2)
    a.move(3, 14)
    a.srli(4, 12, 8)
    a.andi(4, 4, 15)
    a.add(4, 4, 18)
    a.andi(5, 12, 15)
    a.srli(6, 12, 4)
    a.andi(6, 6, 15)
    a.addi(6, 6, 1)
    a.addi(7, 1, 4)
    a.move(8, 24)
    a.our('blit')
    a.label('blank')
    a.lhz(12, 1, 2)
    a.srli(12, 12, 12)
    a.add(14, 14, 12)


def read_dots(a):
    """Fetch the letter's dots to the stack: r5 wide, height - 1 in the next 4 bits of r6."""
    a.srli(6, 6, 4)
    a.andi(6, 6, 15)
    a.addi(6, 6, 1)
    a.mul(5, 5, 6)
    a.addi(5, 5, 3)
    a.srli(5, 5, 2)
    a.lhz(3, 1, 0)
    a.const(4, LOW)
    a.add(3, 3, 4)
    a.addi(4, 1, 4)
    a.our('read')


def draw_after_measuring(a):
    a.sfeqi(24, 0)
    a.bf('done')
    a.sfeqi(30, 0)
    a.bnf('done')
    a.addi(30, 0, 1)
    a.sfeqi(26, AT_RIGHT)
    a.bnf('again')
    a.sub(14, 14, 28)
    a.j('again')


# ---- pill: r2 x, r14 y, r18 wide, then the right edge, r20 high, r22 ramp, r24 corners


def pill(a):
    """pill(x, y, w, h, ramp, corners): a filled box. `corners` holds left, 0, right, 0."""
    a.begin(8, 2, 14, 18, 20, 22, 24)
    a.take(2, 14, 18, 20, 22, 24)
    fill_middle(a)
    a.add(18, 18, 2)
    a.label('side')
    a.move(3, 2)
    a.move(4, 14)
    a.move(5, 24)
    a.letters(6, 'small')
    a.move(7, 22)
    a.addi(8, 0, 0)
    a.our('text')
    a.addi(3, 18, -4)
    a.sfeq(3, 2)
    a.bf('done')
    a.move(2, 3)
    a.addi(24, 24, 2)
    a.j('side')
    a.label('done')
    a.end()


def fill_middle(a):
    """Between the corners, which are 4 dots wide. The camera wants left, right, top and bottom."""
    a.addi(3, 2, 4)
    a.sh(1, 0, 3)
    a.add(3, 2, 18)
    a.addi(3, 3, -5)
    a.sh(1, 2, 3)
    a.sh(1, 4, 14)
    a.add(3, 14, 20)
    a.addi(3, 3, -1)
    a.sh(1, 6, 3)
    a.move(3, 1)
    a.lbz(4, 22, 2)
    a.jal(FILL)


ROUTINES = (read, flush, blit, text, pill)
