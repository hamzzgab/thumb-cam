"""Writes a real GIF89a file from the frames of a clip: fixed colours, soft dots between them, LZW packing."""

GIF_EVERY = 3  # every third frame; GIF_W and GIF_H come from the builder
KEYS, CODES, INDEX_LINE, OUT, YUV = 0, 0x8000, 0xC000, 0xC200, 0xE400  # places in the working memory
OUT_MOST, TABLE = 0x2000, 8192
STEPS = YUV + GIF_W * GIF_H * 3 // 2
GREENS, BLUES = 0x4000, 0x8000
WORK_SIZE = STEPS + 0xC000
CLEAR_CODE, END_CODE = 256, 257

gif_file = word(-1)
clip_file = word(-1)
gif_work = word(0)
gif_frame = word(0)
gif_row = word(0)
gif_delay = word(0)
gif_bad = word(0)
gif_number = word(0)
gif_name = room(24)
out_n = word(0)
block_at = word(0)
bits = word(0)
bit_n = word(0)
code_size = word(0)
next_code = word(0)
prefix = word(0)


def send():
    """Write what is waiting."""
    global gif_bad, out_n
    if out_n > 0 and not gif_bad:
        gif_bad = file_write(gif_file, gif_work + OUT, out_n) != out_n
    out_n = 0


def put_byte(b):
    global out_n
    put8(gif_work + OUT + out_n, b)
    out_n += 1


def put_word(v):
    put_byte(v & 255)
    put_byte(v >> 8 & 255)


def pack_byte(b):
    """One byte of packed dots. They go out in blocks of at most 255 with the length in front."""
    global block_at
    if out_n - block_at == 256:
        put8(gif_work + OUT + block_at, 255)
        if out_n > OUT_MOST - 600:
            send()
        block_at = out_n
        put_byte(0)
    put_byte(b)


def put_code(code):
    global bits, bit_n
    bits = bits | code << bit_n
    bit_n += code_size
    while bit_n >= 8:
        pack_byte(bits & 255)
        bits = shr(bits, 8)
        bit_n -= 8


def clear_table():
    global code_size, next_code
    at = gif_work + KEYS
    end = at + 4 * TABLE
    while at < end:
        put32(at, 0)
        at += 4
    code_size = 9
    next_code = 258


def new_entry(key, slot):
    """Remember a new run of dots, or start again when all 4096 codes are used."""
    global next_code, code_size
    if next_code == 4096:
        put_code(CLEAR_CODE)
        clear_table()
        return
    put32(gif_work + KEYS + 4 * slot, key)
    put16(gif_work + CODES + 2 * slot, next_code)
    if next_code == 1 << code_size:
        code_size += 1
    next_code += 1


def pack_line():
    global prefix
    at = gif_work + INDEX_LINE
    end = at + GIF_W
    run = prefix
    keys = gif_work + KEYS
    while at < end:
        dot = u8(at)
        at += 1
        if run < 0:
            run = dot
            continue
        key = (run << 8 | dot) + 1
        slot = (dot << 5 ^ run) & TABLE - 1
        while u32(keys + 4 * slot) != key and u32(keys + 4 * slot) != 0:
            slot = slot + 1 & TABLE - 1
        if u32(keys + 4 * slot) == key:
            run = u16(gif_work + CODES + 2 * slot)
        else:
            put_code(run)
            new_entry(key, slot)
            run = dot
    prefix = run


def level(v, most, rest):
    """A brightness of 0 to 255 as one of most + 1 steps; `rest` (0 to 15) spreads the rounding over nearby dots."""
    if v < 0:
        v = 0
    if v > 255:
        v = 255
    return (v * most * 16 + rest * 255 + 127) * 16449 >> 26


def make_steps():
    """Work out every rounding once: 16 sets of 1,024 values from -256 up, for red, green and blue."""
    at = gif_work + STEPS
    for s in range(0, 16):
        for v in range(-256, 768):
            step = level(v, 5, s)
            put8(at, step * 42)
            put8(at + GREENS, level(v, 6, s) * 6)
            put8(at + BLUES, step)
            at += 1


def colour_line(row):
    """Turn one row of brightness and colour into places in the colour table: 6 reds, 7 greens, 6 blues."""
    light_at = gif_work + YUV + row * GIF_W
    tint_at = gif_work + YUV + GIF_W * GIF_H + (row >> 1) * GIF_W
    to = gif_work + INDEX_LINE
    steps = gif_work + STEPS + 256
    soft_row = soft + ((row & 3) << 2)
    for x in range(0, GIF_W):
        if (x & 1) == 0:
            u = u8(tint_at + x + SWAP) - 128
            v = u8(tint_at + x + 1 - SWAP) - 128
            red = v * 359 >> 8
            green = u * 88 + v * 183 >> 8
            blue = u * 454 >> 8
        y = steps + (u8(soft_row + (x & 3)) << 10) + u8(light_at + x)
        put8(to + x, u8(y + red) + u8(y + GREENS - green) + u8(y + BLUES + blue))


def gif_header():
    global out_n, block_at
    out_n = 0
    for i in range(0, 6):
        put_byte(u8('GIF89a' + i))
    put_word(GIF_W)
    put_word(GIF_H)
    put_byte(0xF7)
    put_word(0)
    for i in range(0, 256):
        n = i if i < 252 else 0
        put_byte(n // 42 * 51)
        put_byte(n // 6 % 7 * 85 // 2)
        put_byte(n % 6 * 51)
    put_word(0xFF21)
    put_byte(11)
    for i in range(0, 11):
        put_byte(u8('NETSCAPE2.0' + i))
    put_word(0x0103)
    put_word(0)
    put_byte(0)
    send()


def frame_start():
    global block_at, bits, bit_n, prefix, gif_row
    put_word(0xF921)
    put_word(0x0404)
    put_word(gif_delay)
    put_word(0)
    put_byte(0x2C)
    put_word(0)
    put_word(0)
    put_word(GIF_W)
    put_word(GIF_H)
    put_byte(0)
    put_byte(8)
    block_at = out_n
    put_byte(0)
    bits = 0
    bit_n = 0
    prefix = -1
    gif_row = 0
    clear_table()
    put_code(CLEAR_CODE)


def frame_end():
    put_code(prefix)
    if next_code == 1 << code_size and code_size < 12:
        grow()
    put_code(END_CODE)
    if bit_n > 0:
        pack_byte(bits & 255)
    put8(gif_work + OUT + block_at, out_n - block_at - 1)
    if out_n - block_at > 1:
        put_byte(0)
    send()


def grow():
    global code_size
    code_size += 1


def name_gif(n):
    """PHOTO/GIF00001.GIF and so on."""
    at = join(gif_name, 'PHOTO/GIF00000.GIF') - 5
    while n > 0:
        put8(at, 48 + n % 10)
        n = n // 10
        at -= 1


def free_name():
    """Find a number that is not used yet, by doubling and then halving the step."""
    global gif_number
    low = gif_number
    step = 1
    name_gif(low + step)
    while step < 0x8000 and exists(gif_name):
        low += step
        step = step * 2
        name_gif(low + step)
    while step > 1:
        step = step >> 1
        name_gif(low + step)
        if exists(gif_name):
            low += step
    gif_number = low + 1
    name_gif(gif_number)
    return gif_number < 99999 and not exists(gif_name)


def gif_open():
    """Open the finished clip and a new GIF. Returns 1 if everything is ready."""
    global clip_file, gif_file, gif_work, gif_frame, gif_bad, gif_row
    gif_bad = 0
    gif_frame = 0
    gif_row = GIF_H
    clip_file = file_open(CLIP_NAME, 1)
    if clip_file < 0:
        return 0
    if find_frames(clip_file) == 0 or frames < GIF_EVERY:
        return 0
    gif_work = get_memory(WORK_SIZE, 64)
    if gif_work == 0 or not get_buffer(0x80000) or not free_name():
        return 0
    gif_file = file_open(gif_name, 7)
    if gif_file < 0:
        return 0
    make_steps()
    gif_header()
    return not gif_bad


def gif_frames():
    return frames // GIF_EVERY


def gif_load():
    """Decode the next picture of the clip."""
    n = gif_frame * GIF_EVERY
    long = u32(frame_long + 4 * n)
    if long > buffer_size:
        return 0
    if not read_at(clip_file, u32(frame_at + 4 * n) + 8, buffer, long):
        return 0
    flush_data(buffer, long)
    return decode_to(2, buffer, gif_work + YUV, GIF_W, GIF_H)


def gif_rows(count):
    """Do a few rows, so the camera stays responsive. Returns 1 when the file is complete, -1 if it failed."""
    global gif_frame, gif_row
    if gif_bad:
        return -1
    if gif_row == GIF_H:
        if gif_frame == gif_frames():
            put_byte(0x3B)
            send()
            return -1 if gif_bad else 1
        if not gif_load():
            return -1
        frame_start()
    while count > 0 and gif_row < GIF_H:
        colour_line(gif_row)
        pack_line()
        gif_row += 1
        count -= 1
    if gif_row == GIF_H:
        frame_end()
        gif_frame += 1
    return 0


def gif_close(keep):
    """Close both files and give the memory back. A GIF that is not complete is deleted."""
    global clip_file, gif_file, gif_work
    if clip_file >= 0:
        file_close(clip_file)
    if gif_file >= 0:
        file_close(gif_file)
        if keep:
            count_space()
        else:
            file_delete(gif_name)
    clip_file = -1
    gif_file = -1
    if gif_work:
        free_memory(gif_work)
    gif_work = 0
    drop_buffer()
