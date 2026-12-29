"""The Fun mode: the list, the six items, the buttons, and how it borrows the photo and video modes.

The camera believes it is in its photo or video mode while Fun runs, because the live picture, photos and clips only
work there. Our record's three routines call the ones of the borrowed mode.
"""

switch_mode = firmware(0x02006BDC)
open_window = firmware(0x02011D80, fixed=2)
window_messages = firmware(0x02011BCC)
PHOTO_LAYOUT = 0x02082BF0  # where the photo screen's own window is described: whole screen
MODE_NOW = 0x0208A1C4
PHOTO_MODE, VIDEO_MODE, FUN_MODE, PLAYBACK_MODE = 4, 2, 3, 5
PHOTO_RECORD, VIDEO_RECORD = 0x02082BC8, 0x020831B8
OPENED, BACK, SECOND, CARD_CHANGED, END = 16, 18, 11, 1, 46
OK, PREVIOUS, NEXT, MODE, MENU = 28, 30, 32, 37, 38
DRAW = 6

BOOTH, GIF, BOOMERANG, TIME_LAPSE, HYPER_LAPSE, SURPRISE, LIVE = 0, 1, 2, 3, 4, 5, 6
TEST, LIST, ITEM, NOTE = 0, 1, 2, 3  # what the screen shows
WAITING, RUNNING, SAVING = 0, 1, 2  # what the item does
SHOTS, COUNT_DOWN = 4, 3000
TIME_GAP, HYPER_GAP, SETTLE = 1000, 2000, 400
BOOMERANG_FRAMES, LIVE_FRAMES, ROWS_AT_ONCE = 30, 90, 12

view = word(FIRST_VIEW)
item = word(0)
state = word(WAITING)
base = word(PHOTO_MODE)
moving = word(0)
shots = word(0)
due = word(0)
shown = word(0)
second = word(0)
note = word(0)
look = word(0)
own_filter = word(-1)  # the user's filter while Surprise uses another one
closing = word(0)  # a clip is long enough and gets finished on the next pass
window = room(16)
pairs = room(96)
layout = room(96)
label = room(40)


# ---- Borrowing a mode
def start(record):
    """Called by the camera every time Fun opens."""
    global moving
    put32(record + 12, leave)
    put32(record + 16, work)
    put32(MODE_NOW, base)
    call(u32(base_record() + 8), 0)
    make_window()
    if moving:
        moving = 0
        show_item()


def base_record():
    return VIDEO_RECORD if base == VIDEO_MODE else PHOTO_RECORD


def leave(value):
    """Called by the camera when it goes to another mode, for any reason."""
    global view, base
    stop_item()
    call(u32(base_record() + 12), 0)
    if moving:
        base = moving
    else:
        base = PHOTO_MODE
        view = LIST


def work(value):
    """Called by the camera on every pass of its main loop."""
    lapse = view == ITEM and state == RUNNING and item_code() == TIME_LAPSE
    if lapse:
        put32(LAST_KEPT, due - KEEP_AFTER)  # so the recorder keeps the first frame from `due` on
    call(u32(base_record() + 16), 0)
    if lapse and u32(LAST_KEPT) != due - KEEP_AFTER:
        next_lapse(TIME_GAP)
    if view == TEST:
        test_work()
    if view == ITEM and state != WAITING:
        run_item()


def pair(n, event, routine):
    put32(pairs + 8 * n, event)
    put32(pairs + 8 * n + 4, routine)


def make_window():
    pair(0, OPENED, on_open)
    pair(1, BACK, on_back)
    pair(2, OK, on_ok)
    pair(3, PREVIOUS, on_previous)
    pair(4, NEXT, on_next)
    pair(5, MODE, on_mode)
    pair(6, MENU, on_menu)
    pair(7, SECOND, on_second)
    pair(8, CARD_CHANGED, on_card)
    pair(9, END, 0)
    row = u32(PHOTO_LAYOUT)
    for i in range(0, 12):
        put32(layout + 4 * i, u32(row + 4 * i))
    put8(layout + 16, 255)
    put32(window, pairs)
    put32(window + 4, layout)
    put32(window + 8, 0)
    put32(window + 12, 1)
    open_window(window, 0)


def redraw():
    if u32(window + 8):
        mark_changed(u32(window + 8))


# ---- What the window hears: (window, count, values). values[0]: 0 pressed, 1 held, 2 let go
def on_open(w, n, values):
    put32(w + 48, on_message)
    redraw()
    return 0


def on_back(w, n, values):
    redraw()
    return 0


def on_message(message):
    if u32(message) != DRAW:
        return window_messages(message)
    draw()
    return 0


def pressed(n, values):
    return n == 1 and u32(values) == 0


def on_mode(w, n, values):
    if pressed(n, values):
        switch_mode(PLAYBACK_MODE, 0)
    return 0


def move(n, values, by):
    """One row further on a press, and again for every report that the button is still held."""
    global item
    if n == 1 and u32(values) < 2 and view == LIST:
        item = (item + by + ITEMS) % ITEMS
        redraw()
    return 0


def on_previous(w, n, values):
    return move(n, values, -1)


def on_next(w, n, values):
    return move(n, values, 1)


def on_menu(w, n, values):
    global view
    if pressed(n, values):
        if view == ITEM:
            stop_item()
        view = LIST
        redraw()
    return 0


def on_ok(w, n, values):
    global view
    if not pressed(n, values):
        return 0
    if view == TEST:
        view = LIST
    elif view == LIST:
        choose_item()
    elif view == NOTE:
        view = ITEM
    elif state == WAITING:
        begin()
    elif state == RUNNING:
        stop_by_button()
    redraw()
    return 0


def on_second(w, n, values):
    if state != WAITING:
        keep_awake(1)
    if view != LIST:
        redraw()
    return 0


def on_card(w, n, values):
    redraw()
    return 0


# ---- Items
def item_code():
    """The items of the list in order; the GIF can be left out by the builder."""
    return u8(codes + item)


def is_clip(code):
    return code == GIF or code == BOOMERANG or code == TIME_LAPSE or code == LIVE


def clip_frames(code):
    if code == GIF:
        return GIF_CLIP_FRAMES
    return LIVE_FRAMES if code == LIVE else BOOMERANG_FRAMES


def choose_item():
    """Open an item, after changing the borrowed mode if it needs the other one."""
    global moving
    code = item_code()
    need = VIDEO_MODE if is_clip(code) else PHOTO_MODE
    if need == base:
        show_item()
    else:
        moving = need
        switch_mode(FUN_MODE, 0)


def show_item():
    global view, state, shots
    view = ITEM
    state = WAITING
    shots = 0
    redraw()


def tell(words):
    """Show a message; OK goes back to the item."""
    global view, note
    note = words
    view = NOTE
    redraw()


def begin():
    global state, shots, due
    code = item_code()
    trouble = problem()
    if trouble:
        tell(trouble)
        return
    keep_awake(1)
    state = RUNNING
    due = clock()
    if code == SURPRISE:
        surprise()
        return
    if code == BOOTH:
        due += COUNT_DOWN
    if is_clip(code):
        if not record(code == GIF, code == LIVE, code == TIME_LAPSE):
            fail(0)
    else:
        shots = 0


def surprise():
    """Choose a filter that differs from the last one, and give the lens chip a moment."""
    global look, due, own_filter
    own_filter = u8(FILTER)
    seed = shr(clock() * 1103515245 + 12345, 16)
    look = (look + seed % (FILTERS - 2)) % (FILTERS - 1) + 1
    choose_filter(look)
    due = clock() + SETTLE


def fail(words):
    """Stop because of a problem. The card's or battery's own reason comes first."""
    trouble = problem()
    stop_item()
    tell(trouble if trouble else words if words else 'Not saved')


def stop_item():
    """End whatever runs, and put back every setting that was changed."""
    global state, own_filter, closing
    closing = 0
    if state == SAVING:
        gif_close(0)
        release_lens()
    end_recording()
    if item_code() == GIF and view == ITEM:
        recorder_option(SIZE_OPTION, setting(14))
    if own_filter >= 0:
        choose_filter(own_filter)
    own_filter = -1
    state = WAITING


def stop_by_button():
    global shots
    code = item_code()
    if code == BOOTH or code == HYPER_LAPSE:
        stop_item()
    if code == TIME_LAPSE:
        stop_item()
        shots = 0
        tell('Video saved')


def run_item():
    """One pass of the running item."""
    code = item_code()
    if state == SAVING:
        save_gif()
    elif is_clip(code):
        run_clip(code)
    elif problem():
        fail(0)
    elif code == BOOTH:
        run_booth()
    elif clock() - due >= 0:
        shoot(code)


def run_booth():
    global shown
    left = due - clock()
    if left <= 0:
        shoot(BOOTH)
        return
    if (left + 999) // 1000 != shown:
        shown = (left + 999) // 1000
        redraw()


def shoot(code):
    global shots, due, shown
    shown = 0
    if not photo():
        fail(0)
        return
    shots += 1
    if code == BOOTH:
        due = clock() + COUNT_DOWN
        if shots == SHOTS:
            stop_item()
            tell('4 photos saved')
    elif code == SURPRISE:
        stop_item()
    else:
        next_lapse(HYPER_GAP)
    redraw()


def next_lapse(gap):
    """Keep an even beat; if a photo or frame took too long, start a new beat."""
    global due
    due += gap
    if clock() - due >= 0:
        due = clock() + 200


def count_frames():
    global shots
    if u32(CLIP_FRAMES) != shots:
        shots = u32(CLIP_FRAMES)
        redraw()


def run_clip(code):
    global closing
    if problem() or not recording():
        fail(0)
        return
    if code == TIME_LAPSE:
        count_frames()
        return
    if u32(CLIP_FRAMES) < clip_frames(code):
        return
    if not closing:  # show 'Saving' first, because finishing keeps the camera busy
        closing = 1
        redraw()
        return
    if code == GIF:
        start_gif()
        return
    if code == LIVE:
        end_recording()
        if save_still(LIVE_FRAMES // 2):
            clip_done()
        else:
            fail('No still. Clip kept')
    elif finish_boomerang():
        clip_done()
    else:
        fail('Not reversed')


def clip_done():
    global shots
    stop_item()
    shots += 1
    redraw()


def start_gif():
    """The clip is complete: stop the recorder, then turn it into a GIF bit by bit."""
    global state, gif_delay
    took = clock() - record_from
    count = u32(CLIP_FRAMES)
    end_recording()
    gif_delay = took * GIF_EVERY // (count * 10)
    state = SAVING
    hold_lens()
    if gif_delay < 2 or gif_delay > 50:
        gif_delay = 10
    if not gif_open():
        fail('No GIF. Clip kept')
    redraw()


def save_gif():
    global state
    before = gif_frame
    done = 0 if problem() else gif_rows(ROWS_AT_ONCE)
    if problem() or done < 0:
        fail('No GIF. Clip kept')
    elif done:
        gif_close(1)
        release_lens()
        state = WAITING
        forget_clip()
        clip_done()
    elif gif_frame != before:
        redraw()


# ---- Pictures
def draw():
    aim()
    if view == LIST:
        draw_list()
    elif view == TEST:
        draw_test()
    else:
        draw_item()
    flush(canvas, high * wide)


def draw_list():
    fill(0, 0, 160, 80, SOLID_BLACK)
    for k in range(0, 3):
        n = (item + k + ITEMS - 1) % ITEMS
        code = u8(codes + n)
        ramp = DARK if k == 1 else WHITE
        if k == 1:
            pill(4, 25, 152, 16, BIG, YELLOW)
        icon(code, 7, 3 + 22 * k, ramp)
        text(27, 4 + 22 * k, pick(names, code), BIG, ramp)
    text(8, 69, pick(helps, item_code()), HELP, GREY)
    put8(join(join(join(label, number(item + 1)), '/'), number(ITEMS)), 0)
    text_right(151, 69, label, HELP, GREY)


def draw_label(right, words, ramp):
    w = width(words, SMALL) + 8
    x = 158 - w if right else 2
    pill(x, 65, w, 13, SMALL, INK)
    text(x + 4, 66, words, SMALL, ramp)


def draw_item():
    fill(0, 0, 160, 80, CLEAR)
    code = item_code()
    icon(EDGE + code, 3, 2, INK)
    icon(code, 3, 2, WHITE)
    level_ = u8(BATTERY)
    fill(142, 4, 13, 6, SOLID_BLACK)  # so the bar also shows over a bright picture
    icon(BATTERY_ICON + (level_ if level_ < 5 else 4), 141, 3, WHITE)
    if view == NOTE:
        w = width(note, BIG) + 16
        pill((160 - w) // 2, 59, w, 16, BIG, YELLOW)
        text_middle(60, note, BIG, DARK)
        return
    if state == RUNNING and code == BOOTH and shown > 0:
        text_middle(18, number(shown), COUNT, WHITE)
    draw_label(1, status(code), YELLOW)
    if code == SURPRISE and look > 0 and (shots > 0 or state == RUNNING):
        draw_label(0, pick(filters, look), WHITE)


def status(code):
    """The words in the corner."""
    if state == SAVING:
        end = join(label, 'Saving ')
        join(join(join(end, number(gif_frame)), '/'), number(gif_frames()))
        return label
    if state == RUNNING and code == TIME_LAPSE:
        join(join(label, number(shots)), ' frame' if shots == 1 else ' frames')
        return label
    if state == RUNNING and is_clip(code):
        return 'Saving' if closing else 'Recording'
    if state == WAITING and shots == 0:
        return 'Press OK'
    if code == BOOTH:
        join(join(join(label, number(shots if shots == SHOTS else shots + 1)), '/'), '4')
        return label
    if is_clip(code):
        join(join(label, number(shots)), ' saved')
        return label
    join(join(label, number(shots)), ' shot' if shots == 1 else ' shots')
    return label


# ---- The test page: only looks, saves nothing
live_frame = firmware(0x02017F5C)
test_step = word(0)
live_wide = word(0)
live_high = word(0)
live_row = word(0)
live_u = word(0)
live_v = word(0)
decode_time = word(-1)
decode_size = word(0)
sum_time = word(0)


def test_work():
    """Measure once: the live picture, how fast sums run, and how long decoding the newest photo takes."""
    global test_step
    test_step += 1
    if test_step == 30:
        look_at_live()
        time_sums()
        time_decode()
        redraw()


def look_at_live():
    global live_wide, live_high, live_row, live_u, live_v
    frame = live_frame()
    if frame == 0:
        return
    live_wide = u16(frame + 32)
    live_high = u16(frame + 34)
    live_row = u16(frame + 44)
    tint = u32(frame + 8) + (live_high >> 2) * live_row + (live_wide >> 2) * 2
    flush_data(tint, 16)
    live_u = u8(tint)
    live_v = u8(tint + 1)


def time_sums():
    global sum_time
    begun = clock()
    x = 1
    for i in range(0, SUMS):
        x = x * 3 + i
    sum_time = clock() - begun


def time_decode():
    """-1: no photo to try, -2: no memory, -3: the chip could not decode it."""
    global decode_time, decode_size
    decode_time = -1
    list_ = u32(PHOTO_LIST)
    if card_problem() or list_ < 0 or file_count(list_) < 1:
        return
    path = file_name(list_, file_count(list_) - 1, order)
    f = file_open(path, 1) if path else -1
    if f < 0:
        return
    decode_size = file_size(f) >> 10
    decode_time = -2
    to = get_memory(GIF_W * GIF_H * 3 // 2, 64)
    if to:
        hold_lens()
        begun = clock()
        decode_time = clock() - begun if decode_to(0, f, to, GIF_W, GIF_H) else -3
        release_lens()
        free_memory(to)
    file_close(f)


def line(y, name, a, between, b):
    text(6, y, name, SMALL, GREY)
    end = join(label, '-' if a < 0 else '')
    end = join(end, number(-a if a < 0 else a))
    end = join(end, between)
    if b >= 0:
        join(end, number(b))
    text(62, y, label, SMALL, WHITE)


def draw_test():
    fill(0, 0, 160, 80, SOLID_BLACK)
    line(1, 'Memory', largest_piece() >> 10, ' KB', -1)
    line(14, 'Live', live_wide, ' x ', live_high)
    line(27, 'Colour', live_u, ' , ', live_v)
    line(40, 'Photo', decode_time, ' ms, KB ', decode_size)
    line(53, 'Sums', sum_time, ' ms, row ', live_row)
    text(6, 69, 'Fun test. OK shows the list', HELP, YELLOW)
