"""Adds the Fun mode: Mode now steps Photo, Video, Fun, Playback. Fun itself is a file on the card, FUN.BIN.

Mode slot 3 of the camera's own table is empty. It gets a record whose 'open' routine loads the file, checks
it and runs it. The file is read once and stays in memory until power-off. If it cannot run, a label says
why, and Mode still moves on. The routine and its data are one block in the room that new_look leaves free.
"""

import hashlib
import struct

import new_look
from assembler import Asm
from drawing import CENTRE
from filters import PHOTO, ROW
from firmware import BASE
from labels import BLACK, YELLOW, layout_rows
from routine_code import Routine

VERSION = 10  # the firmware the file is made for
HEADER = 12  # mark, size of the program, checksum
MODE = (0x02006C5C, 0x02006CB8)  # the camera's Mode button routine
MODE_SHA = '47b2a363'
SWITCH, TABLE = 0x02006BDC, 0x0208A1CC  # switch(mode, value); records of all modes
FUN, CARD_STATE = 3, 0x0208D121  # our slot; 0 = no card
OPEN, READ, SIZE_OF, CLOSE = 0x0205F0B0, 0x0205F1F0, 0x0205F5F0, 0x0205F178
GET, FREE, FLUSH = 0x02033BBC, 0x02033C8C, 0x02020008
SHOW, SHOW_OPEN = 0x02011D80, 0x02011B68  # open a window; fill in its item 0 with the words given
MODE_PRESS = 0x020085F4
OPENED, PRESS, CARD, END = 16, 37, 1, 46  # window events
# Where things are in our data, after the code. The zero in LOADED also ends the list of rows before it.
ROWS, LOADED, RECORD, WINDOW, NAME = 0, 2 * ROW, 2 * ROW + 4, 2 * ROW + 24, 2 * ROW + 72
WORDS = (b'NO CARD', b'NO FUN FILE', b'BAD FUN FILE', b'NO MEMORY')
BOX = (40, 140, 240, 39)  # where the label is centred, on the 320x240 grid


def places():
    """Where each text is in our data, and all texts."""
    at, out = {}, b'FUN.BIN\0'
    for words in WORDS:
        at[words] = NAME + len(out)
        out += words + b'\0'
    return at, out + bytes(-len(out) % 4)


def mark(version=VERSION):
    return int.from_bytes(b'FUN', 'little') | version << 24


def mode_button(record):
    """Photo 4, Video 2, Fun 3, Playback 5, and round again. Also puts our record in the table."""
    a = Asm(MODE[0])
    a.sw(1, -4, 9)
    a.addi(1, 1, -8)
    a.const(4, TABLE)
    a.movhi(5, record >> 16)
    a.ori(5, 5, record & 0xFFFF)
    a.sw(4, 4 * FUN, 5)
    a.lwz(4, 4, -8)  # the mode the camera is in
    for now, then in ((4, 2), (2, FUN), (FUN, 5)):
        a.addi(3, 0, then)
        a.sfeqi(4, now)
        a.bf('go')
    a.addi(3, 0, 4)
    a.label('go')
    a.addi(4, 0, 0)
    a.jal(SWITCH)
    a.addi(1, 1, 8)
    a.lwz(9, 1, -4)
    a.jr(9)
    return a.finish()


# ---- load: r2 our data, r14 the program, r18 the open file, r20 what to say if it fails


def load(a, data):
    """The record's 'open' routine."""
    a.begin(16, 2, 14, 18, 20)
    a.const(2, data)
    a.lwz(14, 2, LOADED)
    a.sfeqi(14, 0)
    a.bnf('run')
    a.addi(20, 2, places()[0][b'NO CARD'])
    a.const(3, CARD_STATE)
    a.lbz(3, 3, 0)
    a.sfeqi(3, 0)
    a.bf('tell')
    a.addi(20, 2, places()[0][b'NO FUN FILE'])
    a.addi(3, 2, NAME)
    a.addi(4, 0, 1)
    a.jal(OPEN)
    a.move(18, 11)
    a.sfeqi(11, -1)
    a.bf('tell')
    a.addi(20, 2, places()[0][b'BAD FUN FILE'])
    check_header(a)
    read_program(a)
    check_sum(a)
    run_or_tell(a)
    try_again(a)


def check_header(a):
    a.move(3, 18)
    a.addi(4, 1, 0)
    a.addi(5, 0, HEADER)
    a.jal(READ)
    a.sfeqi(11, HEADER)
    a.bnf('shut')
    a.lwz(3, 1, 0)
    a.const(4, mark())
    a.sfeq(3, 4)
    a.bnf('shut')
    a.move(3, 18)
    a.jal(SIZE_OF)
    a.lwz(3, 1, 4)
    a.addi(4, 3, HEADER)
    a.sfeq(4, 11)
    a.bnf('shut')
    a.addi(4, 3, -4)
    a.srli(4, 4, 16)  # only 4 bytes to 64 KB
    a.sfeqi(4, 0)
    a.bnf('shut')


def read_program(a):
    a.addi(4, 0, 64)
    a.jal(GET)
    a.move(14, 11)
    a.sfeqi(11, 0)
    a.bnf('room')
    a.addi(20, 2, places()[0][b'NO MEMORY'])
    a.j('shut')
    a.label('room')
    a.move(3, 18)
    a.move(4, 14)
    a.lwz(5, 1, 4)
    a.jal(READ)
    a.lwz(4, 1, 4)
    a.sfeq(11, 4)
    a.bnf('bad')
    a.move(3, 14)
    a.jal(FLUSH)  # what was read must be in memory, not only in the data cache, before it can run


def xor(a, d, b):
    a.emit(0x38 << 26 | d << 21 | d << 16 | b << 11 | 5)


def check_sum(a):
    a.addi(3, 0, 0)
    a.move(4, 14)
    a.lwz(5, 1, 4)
    a.add(5, 14, 5)
    a.label('sum')
    a.lwz(6, 4, 0)
    a.add(3, 3, 6)
    a.slli(7, 3, 5)
    xor(a, 3, 7)
    a.srli(7, 3, 3)
    xor(a, 3, 7)
    a.addi(4, 4, 4)
    a.sfgeu(4, 5)
    a.bnf('sum')
    a.lwz(4, 1, 8)
    a.sfeq(3, 4)
    a.bnf('bad')
    a.sw(2, LOADED, 14)
    a.j('shut')
    a.label('bad')
    a.move(3, 14)
    a.jal(FREE)


def run_or_tell(a):
    a.label('shut')
    a.move(3, 18)
    a.jal(CLOSE)
    a.lwz(14, 2, LOADED)
    a.sfeqi(14, 0)
    a.bf('tell')
    a.label('run')
    a.addi(3, 2, RECORD)
    a.emit(0x12 << 26 | 14 << 11)  # call the program
    a.j('end')
    a.label('tell')
    a.sw(1, 0, 20)
    a.addi(3, 2, WINDOW)
    a.addi(4, 0, 2)
    a.jal(SHOW)
    a.label('end')
    a.end()


def try_again(a):
    """What the window does when a card is put in or taken out."""
    a.label('retry')
    a.addi(3, 0, FUN)
    a.addi(4, 0, 0)
    a.go(SWITCH)


def rows(d):
    """The window: like the photo screen's, see-through, with only one label."""
    at = struct.unpack_from('<I', d, PHOTO + 4)[0] - BASE
    label = bytearray(row_of_a_label(d))
    struct.pack_into('<h4h', label, 4, 0, *BOX)
    label[32:34] = bytes((CENTRE, YELLOW))
    return d[at : at + ROW] + bytes(label)


def row_of_a_label(d):
    at = layout_rows(d, PHOTO)[3]
    assert d[at + 16] == BLACK and d[at + 34] == 0, 'the photo label is not as expected'
    return d[at : at + ROW]


def data_block(d, start, at, retry):
    pairs = (OPENED, SHOW_OPEN, PRESS, MODE_PRESS, CARD, retry, END, 0)
    out = rows(d) + bytes(4)
    out += struct.pack('<5I', at + NAME, 0, start, 0, 0)  # the record: name, value, open, close, service
    out += struct.pack('<4I', at + WINDOW + 16, at + ROWS, 0, 1) + struct.pack('<8I', *pairs)
    return out + places()[1]


def code(start, data):
    a = Routine('load', {'load': start})
    load(a, data)
    return a.finish(), a.labels


def block(d, start):
    """Everything for the free room, and where the record is."""
    size = len(code(start, start)[0])
    body, labels = code(start, start + size)
    return body + data_block(d, start, start + size, labels['retry']), start + size + RECORD


def room_left():
    """Unused memory for a later addition: (start, end)."""
    start, end = new_look.free_room()
    return start + len(code(start, start)[0]) + NAME + len(places()[1]), end


def patch(d):
    start, room_end = new_look.free_room()
    body, record = block(d, start)
    at, (first, end) = start - BASE, MODE
    old = d[first - BASE : end - BASE]
    assert len(body) <= room_end - start, f'Fun needs {len(body)} bytes, {room_end - start} are free'
    assert not any(d[at : at + len(body)]), 'the place for Fun is in use'
    assert hashlib.sha256(old).hexdigest().startswith(MODE_SHA), 'the Mode routine is not the expected one'
    new = mode_button(record)
    assert len(new) <= len(old), f'the Mode routine is {len(new)} bytes, {len(old)} fit'
    out = bytearray(d)
    out[at : at + len(body)] = body
    out[first - BASE : first - BASE + len(new)] = new
    return bytes(out)


def pack(body, version=VERSION):
    """Put the header in front of a program: mark with the firmware version, size, checksum."""
    total = 0
    for (word,) in struct.iter_unpack('<I', body):
        total = total + word & 0xFFFFFFFF
        total ^= total << 5 & 0xFFFFFFFF
        total ^= total >> 3
    return struct.pack('<3I', mark(version), len(body), total) + body
