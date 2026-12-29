"""What the camera itself does for us: state, messages, power, photos, filters and files."""

clock = firmware(0x02016000)  # thousandths of a second since power-on
pause = firmware(0x02016020)
still_alive = firmware(0x02020B2C)  # the main loop calls this so the safety timer does not restart the camera
post = firmware(0x02015DB4)
keep_awake = firmware(0x0200B9B4)  # restarts the count to automatic power-off
get_memory = firmware(0x02033BBC)
free_memory = firmware(0x02033C8C)
largest_piece = firmware(0x02033D80)
flush_data = firmware(0x02020008)
lens_on = firmware(0x0202AADC)
picture_mode = firmware(0x020037E0)
set_filter = firmware(0x020499C8)
take_photo = firmware(0x020091D4)
file_count = firmware(0x02000E70)
file_name = firmware(0x020024C8)
file_open = firmware(0x0205F0B0)
file_read = firmware(0x0205F1F0)
file_write = firmware(0x0205F268)
file_seek = firmware(0x0205F2E0)
file_size = firmware(0x0205F5F0)
file_close = firmware(0x0205F178)
file_delete = firmware(0x02065928)
forget_file = firmware(0x02001200)
count_space = firmware(0x0200BC5C)
decode = firmware(0x02047398)

STATE = 0x0208D11C
BATTERY, CARD, PHOTO_LIST, VIDEO_LIST = STATE + 1, STATE + 5, STATE + 64, STATE + 68
LOOK, FILTER, QUEUE = STATE + 9, STATE + 102, STATE + 128
LISTS = 0x02085D70  # 16 bytes each; the number of files is at 12
READY, FULL = 4, 3
PHOTO_WINDOW = 0x02082BF4

order = room(24)


def card_problem():
    """What to say if nothing can be saved, or 0."""
    if u8(CARD) == READY:
        return 0
    if u8(CARD) == FULL:
        return 'Card is full'
    return 'No card'


def problem():
    """Why a running item must stop, or 0. Battery level 1 is the camera's own 'low'."""
    if u8(BATTERY) == 1:
        return 'Battery low'
    return card_problem()


def photos_saved():
    list_ = u32(PHOTO_LIST)
    return u32(LISTS + 16 * list_ + 12) if list_ >= 0 else -1


def photo():
    """Take and save one photo as the photo screen does. Returns 1 if it was saved."""
    before = photos_saved()
    put32(zero_place(), 0)
    take_photo(u32(PHOTO_WINDOW), 1, zero_place())
    return photos_saved() == before + 1


def zero_place():
    return order + 20


def choose_filter(n):
    put8(FILTER, n)
    set_filter(n)


def hold_lens():
    """Stop new pictures while the chip decodes saved ones, as the camera does after a photo."""
    lens_on(0)
    picture_mode(7)
    pause(20)


def release_lens():
    lens_on(1)
    picture_mode(u8(LOOK))


def decode_to(kind, source, to, w, h):
    """Decode a JPEG (kind 0: open file, 2: memory) to brightness, then half-size colour. Returns 1 if it worked."""
    size = w * h
    flush_data(to, size + (size >> 1))
    put32(order, 0x100)
    put32(order + 4, to)
    put32(order + 8, to + size)
    put16(order + 12, kind)
    put32(order + 16, source)
    put16(order + 20, w)
    put16(order + 22, h)
    done = decode(order) >= 0
    flush_data(to, size + (size >> 1))
    return done


def exists(path):
    f = file_open(path, 1)
    if f < 0:
        return 0
    file_close(f)
    return 1


def same_text(a, b):
    while u8(a) == u8(b):
        if u8(a) == 0:
            return 1
        a += 1
        b += 1
    return 0
