"""Draw the photo screen's labels with the camera's own text code and check nothing is cut off.

The final labels are drawn by our own code (see test_labels.py), so these check the build just before that.
"""

import struct
from itertools import combinations

import pytest

import filters
import fonts
import menu_words
import photo_layout
from firmware import BASE
from routine import Routine

W, H = 160, 80
DRAW_TEXT = 0x0204D32C
FB, BOX, TEXT, STACK = 0x02200000, 0x02300000, 0x02301000, 0x02090000
STUBS = {
    0x0202F5FC: lambda c, r: 0,  # screen is not rotated
    0x0204B61C: lambda c, r: FB,  # where the picture is kept
    0x0201FF8C: lambda c, r: r[11],  # memory cache upkeep
}
DATE, SPACE, TIMER = 0x851CC, 0x850DC, 0x8516C
LABELS = [
    *((DATE, text) for text in ('2026/12/28 23:58:58', '2088/08/08 08:08:08')),
    *((SPACE, text) for text in ('58.0GB', '0.0GB', '999GB', 'NO CARD')),
    *((TIMER, text) for text in ('10', '5', '3', '0')),
]
CHANGED_WORD, WORDS = 0x7E, 226


def row(d, at):
    """The layout row that was at `at` in the original. The photo screen's table may have moved."""
    table = struct.unpack_from('<I', d, filters.PHOTO + 4)[0] - BASE
    start = table + at - filters.TABLES[filters.PHOTO][0]
    return d[start : start + filters.ROW]


def box(d, at):
    """Left, right, top, bottom in dots, rounded as the camera does at 0x0201df84."""
    x, y, w, h = struct.unpack_from('<4h', row(d, at), 6)
    left, top = x * W // 320, y * H // 240
    return left, left + w * W // 320 - 1, top, top + h * H // 240 - 1


def style(d, at):
    """Background, alignment, colour and font of a label."""
    settings = row(d, at)
    return settings[16], *settings[32:35]


def draw(d, at, text):
    """Run the camera's drawing routine for one label; return the dots it set."""
    left, right, top, bottom = box(d, at)
    background, alignment, colour, font = style(d, at)
    cpu = Routine(d, {0x0208BFE4: FB + W * H, 0x0208BFE8: FB}, top=0x8C200, limit=400000)
    for i, value in enumerate((left, right, top, bottom)):
        cpu.put(BOX + 2 * i, value & 0xFFFF, 2)
    for i, value in enumerate(text.encode() + b'\0'):
        cpu.put(TEXT + i, value, 1)
    cpu.put(0x0208BFD0, H, 2)
    cpu.put(0x0208BFD2, W, 2)
    cpu.put(STACK, background, 4)
    cpu.put(STACK + 4, 255, 4)
    cpu.start(DRAW_TEXT, {1: STACK, 3: BOX, 4: BOX, 5: TEXT, 6: font, 7: alignment, 8: colour}, STUBS)
    drawn = {}
    for a, n in cpu.writes:
        if FB <= a < FB + W * H:
            y, x = divmod(a - FB, W)
            assert n == 1
            assert left <= x <= right and top <= y <= bottom, f'drew outside its box: {x},{y}'
            drawn[x, y] = cpu.memory[a]
        else:
            assert STACK - 4096 <= a < STACK, f'wrote to unexpected memory {a:x}'
    return drawn


def lit(d, at, text):
    """Dots drawn in the text's colour, and how many the complete text has."""
    _, _, colour, font = style(d, at)
    return sum(v == colour for v in draw(d, at, text).values()), fonts.text_dots(d, text, font)


@pytest.mark.parametrize(('at', 'text'), LABELS, ids=[text for _, text in LABELS])
def test_text_is_drawn_complete_and_inside_its_box(old_look, at, text):
    drawn, complete = lit(old_look, at, text)
    assert drawn == complete


@pytest.mark.parametrize(('at', 'text'), [x for x in LABELS if x[0] != TIMER])
def test_bar_has_no_holes(old_look, at, text):
    left, right, top, bottom = box(old_look, at)
    assert len(draw(old_look, at, text)) == (right - left + 1) * (bottom - top + 1)


def test_the_same_check_catches_the_original_cut_off_timer(stock):
    drawn, complete = lit(stock, TIMER, '10')
    assert drawn < complete


def test_the_two_labels_join_into_one_full_width_bar(old_look):
    date, space = box(old_look, DATE), box(old_look, SPACE)
    assert (date[0], date[1] + 1, space[1]) == (0, space[0], W - 1)
    assert date[2:] == space[2:]
    assert date[3] == H - 1


def test_icons_do_not_overlap_each_other_or_the_bar(old_look):
    boxes = [box(old_look, at) for at, kind in photo_layout.LAYOUT.items() if kind[0] == photo_layout.ICON]
    assert all(p[1] < q[0] or q[1] < p[0] for p, q in combinations(boxes, 2))
    assert all(p[3] < box(old_look, DATE)[2] for p in boxes)


@pytest.mark.parametrize('text', ['10', '5', '3', '0'])
def test_the_self_timer_is_the_same_in_the_final_build(new, old_look, text):
    assert row(new, TIMER) == row(old_look, TIMER)
    assert draw(new, TIMER, text) == draw(old_look, TIMER, text)


@pytest.mark.parametrize('image', ['new', 'old_look'])
def test_only_one_menu_word_changed(request, stock, image):
    built = request.getfixturevalue(image)
    changed = [i for i in range(WORDS) if menu_words.letters(built, i) != menu_words.letters(stock, i)]
    assert changed == [CHANGED_WORD]
