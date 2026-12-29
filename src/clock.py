#!/usr/bin/env python3
"""Read the camera's clock, or set it to this Mac's time. Never touches the camera's software.

clock.py        show the camera's clock, change nothing
clock.py SET    set it to the Mac's date and time
"""

import os
import struct
import sys
import time
from datetime import datetime, timedelta

import backup as B
import clock_payload
from firmware import ROOT

EPOCH = datetime(2000, 1, 1)
VALID = b'RTC\0'
LOG = ROOT / 'clock-log.csv'


def load(bot):
    B.load_helper(bot, clock_payload.build())


def ask(bot, command, data=bytes(4)):
    head = struct.pack('<7I', clock_payload.MAGIC, 1, command, 0, 4, 1, 0)
    status = B.run_helper(bot, head + data, timeout=10000)
    if status:
        raise RuntimeError(f'clock did not answer (status {status})')
    return bot.rom_read(B.REQ + 28, 4)


def read(bot):
    return EPOCH + timedelta(seconds=struct.unpack('>I', ask(bot, clock_payload.READ))[0])


def watch(bot, seconds, sleep):
    """Keep reading the clock. Never leave the loader idle: it seems to restart itself after a pause."""
    for _ in range(round(seconds / 0.1)):
        sleep(0.1)
        latest = read(bot)
    return latest


def check_reading(first, old, passed, mac):
    """Stop if the camera's clock or the Mac's looks wrong."""
    if abs((old - first).total_seconds() - passed) > 1.5:
        raise RuntimeError('the clock is not ticking normally; nothing changed')
    if not datetime(2025, 1, 1) <= old < datetime(2100, 1, 1):
        raise RuntimeError('the clock reading makes no sense; nothing changed')
    if mac < datetime(2026, 12, 27):
        raise RuntimeError('the Mac clock looks wrong; nothing changed')


def set_time(bot, now, sleep):
    seconds = round((now() - EPOCH).total_seconds())
    ask(bot, clock_payload.SET, struct.pack('>I', seconds))
    print('  new time sent')
    new = watch(bot, 2, sleep)
    print(f'Camera clock is now: {new}')
    if abs((new - now()).total_seconds()) > 3:
        raise RuntimeError('the new time did not stick')
    if ask(bot, clock_payload.MARKER) != VALID:
        raise RuntimeError('the clock marker changed')


def adjust(bot, commit, now=datetime.now, sleep=time.sleep):
    """Check the clock, set it if asked, and return what the camera and the Mac showed before."""
    ask(bot, clock_payload.HELLO)
    print('  helper is running')
    if ask(bot, clock_payload.MARKER) != VALID:
        raise RuntimeError('the clock marker is not the expected one; nothing changed')
    print('  clock circuit answered')
    first, began = read(bot), now()
    print(f'  first reading: {first}')
    old, mac = watch(bot, 3, sleep), now()
    print(f'Camera clock: {old}\nMac clock:    {mac:%Y-%m-%d %H:%M:%S}')
    check_reading(first, old, (mac - began).total_seconds(), mac)
    if commit:
        set_time(bot, now, sleep)
    else:
        print('CHECK ONLY: nothing was changed.')
    return old, mac


def log(old, mac, was_set):
    """Keep the gap between the clocks, so older photo dates can be corrected later."""
    fresh = not LOG.exists()
    with LOG.open('a') as f:
        if fresh:
            f.write('mac_time,camera_time,was_set\n')
        f.write(f'{mac:%Y-%m-%d %H:%M:%S},{old},{was_set}\n')
    B.give_to_user(LOG)


def main():
    if sys.argv[1:] not in ([], ['SET']):
        sys.exit(__doc__)
    if os.geteuid():
        sys.exit('Run this with sudo.')
    was_set = sys.argv[1:] == ['SET']
    B.unmount()
    bot = B.enter_loader()
    load(bot)
    print('  helper loaded')
    log(*adjust(bot, was_set), was_set)
    bot.release()
    print('FINISHED OK. Unplug the camera, then turn it off and on.')


if __name__ == '__main__':
    try:
        main()
    except (B.USBError, RuntimeError) as e:
        sys.exit(
            f'\nStopped: {e}\nThe camera software was not touched. '
            'Unplug it, turn it off and on, and report this text.'
        )
