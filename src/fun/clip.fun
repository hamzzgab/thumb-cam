"""Short clips: the camera's own recorder, and the reversed half of a Boomerang."""

start_recording = firmware(0x0200C86C)
stop_recording = firmware(0x0200C8FC)
recorder_option = firmware(0x02047138)
setting = firmware(0x0200534C)
# The steps of the camera's own stop routine 0x02046724, in its order
stop_drawing = firmware(0x02053458)
stop_encoder = firmware(0x02032BC8)
free_frames = firmware(0x02035EF4)
stop_sound = firmware(0x020345D0)
stop_timer = firmware(0x02033824)
finish_file = firmware(0x02046384)
card_idle = firmware(0x020315B8)
card_free = firmware(0x02031DA0)
light = firmware(0x020028C0)
forget_picture = firmware(0x02038BD0)
frame_header = firmware(0x0205BDD4)
frame_index = firmware(0x02045D1C)

RECORDER = 0x0208FB9C
CLIP_FILE, CLIP_WRITER, CLIP_FRAMES = RECORDER + 40, RECORDER + 48, RECORDER + 108
CLIP_DIGITS = 9  # VIDEO/MOV00001.AVI
CLIP_NAME = 0x0208E18C  # path of the clip that was recorded last
LENGTH, SOUND, SIZE_OPTION, QUALITY, SPEED, SKIP = 2, 5, 6, 7, 9, 10
LONGEST = RECORDER + 76  # a clip's longest time, in thousandths of a second
LAST_KEPT, KEEP_AFTER = 0x0208BECC, 100  # with SKIP on, a frame is kept this long after the last one
LAPSE_HOURS = 6 * 3600
RIFF_LIST, MOVIE, FRAME = 0x5453494C, 0x69766F6D, 0x63643030  # 'LIST', 'movi', '00dc'
MOST_FRAMES = 128

frame_at = room(4 * MOST_FRAMES)
frame_long = room(4 * MOST_FRAMES)
frames = word(0)
chunk = room(12)
still_name = room(24)
buffer = word(0)
buffer_size = word(0)
record_from = word(0)
clip_on = word(0)  # we started a clip and have not ended it
own_longest = word(0)  # the camera's own LONGEST, in seconds, while a time-lapse uses another one


def record(small, sound, lapse):
    """Start a clip. Returns 1 if it runs."""
    global record_from, clip_on, own_longest
    clip_on = 1
    recorder_option(SOUND, sound)
    recorder_option(SKIP, lapse)
    if lapse:
        own_longest = u32(LONGEST) // 1000
        recorder_option(LENGTH, LAPSE_HOURS)
    recorder_option(QUALITY, 6)
    recorder_option(SPEED, 30)
    recorder_option(SIZE_OPTION, 1280 << 16 | 720 if small else setting(14))
    record_from = clock()
    start_recording()
    return u8(RECORDER) == 1


def recording():
    return u8(RECORDER) == 1


def get_buffer(want):
    """Borrow memory for one frame, less if there is not enough."""
    global buffer, buffer_size
    drop_buffer()
    while want >= 0x10000 and buffer == 0:
        buffer = get_memory(want, 64)
        buffer_size = want
        want = want >> 1
    return buffer


def drop_buffer():
    global buffer
    if buffer:
        free_memory(buffer)
    buffer = 0


def read_at(file, at, to, n):
    file_seek(file, at, 0)
    return file_read(file, to, n) == n


def find_frames(file):
    """Note where every frame of the clip is. Returns the end of the last piece read, or 0."""
    global frames
    frames = 0
    at = 12
    size = file_size(file)
    while at + 12 <= size:
        still_alive()
        if not read_at(file, at, chunk, 12):
            return 0
        long = u32(chunk + 4)
        # The recorder leaves these 12 bytes empty until the clip is finished
        empty = at < 0x10000 and u32(chunk) == 0 and long == 0
        if empty or u32(chunk) == RIFF_LIST and u32(chunk + 8) == MOVIE:
            at += 12
            continue
        if u32(chunk) == FRAME and long > 0 and frames < MOST_FRAMES:
            put32(frame_at + 4 * frames, at)
            put32(frame_long + 4 * frames, long)
            frames += 1
        if long < 0 or long > size:
            return 0
        at += 8 + long + (long & 1)
    return at


def add_again(file, n, end):
    """Write frame n once more at the end of the clip."""
    size = u32(frame_long + 4 * n) + 8
    if size > buffer_size or card_problem():
        return 0
    if not read_at(file, u32(frame_at + 4 * n), buffer, size):
        return 0
    file_seek(file, end, 0)
    if frame_header(u32(CLIP_WRITER), buffer, 1, size - 8) < 0:
        return 0
    if file_write(file, buffer, size) != size:
        return 0
    return size if frame_index(1, size) >= 0 else 0


def add_reversed():
    """Add the frames again, last but one to second. Returns 1 if all were added."""
    file = u32(CLIP_FILE)
    size = file_size(file)
    end = find_frames(file)
    if end != size or frames < 3 or not get_buffer(0x80000):
        return 0
    n = frames - 2
    while n > 0:
        still_alive()
        long = add_again(file, n, end)
        if long == 0:
            file_seek(file, end, 0)
            return 0
        end += long
        n -= 1
    return 1


def save_still(n):
    """Save frame n of the last clip as PHOTO/LIV..., with the clip's own number. Returns 1 if it worked."""
    name = join(still_name, 'PHOTO/LIV00000.JPG') - 9
    for i in range(0, 5):
        put8(name + i, u8(CLIP_NAME + CLIP_DIGITS + i))
    done = 0
    file = file_open(CLIP_NAME, 1)
    if file < 0:
        return 0
    if find_frames(file) and n < frames and get_buffer(0x80000):
        long = u32(frame_long + 4 * n)
        if long <= buffer_size and read_at(file, u32(frame_at + 4 * n) + 8, buffer, long):
            while long > 2 and u8(buffer + long - 1) == 0:
                long -= 1
            done = write_still(long)
    drop_buffer()
    file_close(file)
    return done


def write_still(long):
    file = file_open(still_name, 7)
    if file < 0:
        return 0
    done = file_write(file, buffer, long) == long
    file_close(file)
    if done:
        count_space()
    else:
        file_delete(still_name)
    return done


def finish_boomerang():
    """The camera's own stop routine, with the reversed half added before the file is finished."""
    stop_drawing()
    stop_encoder(1)
    free_frames()
    stop_sound()
    stop_timer(s8(RECORDER + 1), 0)
    done = add_reversed()
    drop_buffer()
    if finish_file(RECORDER, 0) != 0:
        done = 0
    card_idle()
    card_free()
    put8(RECORDER, 0)
    after_stop()
    return done


def after_stop():
    """What the video screen does after a clip: clear its flags, light on, drop the last picture."""
    global clip_on
    clip_on = 0
    put32(STATE + 32, 0)
    put8(STATE + 6, 0)
    light(s8(STATE + 20), 0x20000015, 1)
    forget_picture()


def forget_clip():
    """Delete the clip that was only needed for a GIF, if the camera's list agrees about its name."""
    list_ = u32(VIDEO_LIST)
    last = file_count(list_)
    for n in range(last - 1, last + 1):
        path = file_name(list_, n, order)
        if path != 0 and same_text(path, CLIP_NAME):
            if file_delete(CLIP_NAME) == 0:
                forget_file(list_, n)
                count_space()
            return


def end_recording():
    """End a clip that still runs, or that the recorder ended by itself because of a problem."""
    if clip_on:
        if recording():
            stop_recording()
        after_stop()
        end_lapse()


def end_lapse():
    global own_longest
    if own_longest:
        recorder_option(SKIP, 0)
        recorder_option(LENGTH, own_longest)
    own_longest = 0
