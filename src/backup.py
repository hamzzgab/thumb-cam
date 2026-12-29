#!/usr/bin/env python3
"""Copy the camera's firmware to the Mac twice and compare. Never writes to the storage chip.

Also holds what write.py and clock.py share: finding the camera, entering its loader and running a helper.
"""

import hashlib
import os
import plistlib
import struct
import subprocess
import sys
import time

import usb.core
import usb.util
from usb.core import USBError

import ro_payload
import usb_link
from firmware import ROOT

ENTRY, REQ, SIZE, STEP = 0x2000, 0x3400, 0x100000, 480
CHIP = bytes.fromhex('5e3214')  # 1 MB chip reported for this board
OUT = ROOT / 'firmware'


def cdb(address, callback):
    return b'\xcb' + struct.pack('<III', usb_link.ROM_FN, address, callback) + b'\xff' * 3


def ram_write(bot, address, data):
    """Write to the camera's memory only; it is lost at power-off."""
    for off in range(0, len(data), 256):
        part = data[off : off + 256]
        bot.tag += 1
        command = cdb(address + off, 0xFFFFFFFF)
        head = struct.pack('<4sIIBBB16s', b'USBC', bot.tag, len(part), 0, 0, 16, command)
        for piece in (head, part):
            if bot.dev.write(bot.ep_out, piece, timeout=2000) != len(piece):
                raise RuntimeError('short USB write')
        answer = bytes(bot.dev.read(bot.ep_in, 13, timeout=2000))
        if struct.unpack('<4sIIB', answer) != (b'USBS', bot.tag, 0, 0):
            raise RuntimeError('bad USB status')


def load_helper(bot, blob):
    assert ENTRY + len(blob) < REQ - 0x200, 'helper overlaps its request area'
    ram_write(bot, ENTRY, blob)
    if bot.rom_read(ENTRY, len(blob)) != blob:
        raise RuntimeError('helper did not load correctly')


def run_helper(bot, request_block, timeout=30000):
    """Run the loaded helper once and return its status; 0 is success."""
    ram_write(bot, REQ, request_block)
    bot.cmd(cdb(REQ, ENTRY), 24, timeout=timeout)
    return struct.unpack('<I', bot.rom_read(REQ + 20, 4))[0]


def request(bot, command, address, n):
    status = run_helper(bot, struct.pack('<7I', ro_payload.MAGIC, 1, command, address, n, 1, 0) + bytes(n))
    if status:
        raise RuntimeError(f'read failed at 0x{address:x} (status {status})')
    return bot.rom_read(REQ + 28, n)


def disk_info(*args):
    return plistlib.loads(subprocess.check_output(['diskutil', *args]))


def unmount():
    disks = [
        d
        for d in disk_info('list', '-plist', 'external', 'physical')['WholeDisks']
        if disk_info('info', '-plist', d).get('MediaName', '').strip() == 'Media-Player'
    ]
    if len(disks) != 1:
        sys.exit(f'Expected one camera disk, found {len(disks)}. Nothing was sent to the camera.')
    subprocess.run(['sync'])
    for force in ([], ['force']):
        if subprocess.run(['diskutil', 'unmountDisk', *force, disks[0]]).returncode == 0:
            return
    sys.exit('Could not unmount the camera. Nothing was sent to it.')


class LoaderSearch:
    """Looks for the loader on USB, printing every change and each new error on the way."""

    def __init__(self):
        self.start = time.monotonic()
        self.ids = None
        self.errors = set()

    def age(self):
        return time.monotonic() - self.start

    def look(self):
        """Return (bot, device, identity) once the loader answers."""
        devices = list(usb.core.find(find_all=True, backend=usb_link.BACKEND))
        ids = sorted(f'{d.idVendor:04x}:{d.idProduct:04x}' for d in devices)
        if ids != self.ids:
            print(f'  {self.age():5.2f}s USB devices: {", ".join(ids) or "none"}')
            self.ids = ids
        loaders = [d for d in devices if (d.idVendor, d.idProduct) == usb_link.LOADER_ID]
        return next(filter(None, map(self.connect, loaders)), None)

    def connect(self, dev):
        try:
            bot = usb_link.Bot(dev)
            ident = bot.inquiry()
        except (USBError, RuntimeError, NotImplementedError) as e:
            if str(e) not in self.errors:
                self.errors.add(str(e))
                print(f'  {self.age():5.2f}s loader found, but: {type(e).__name__}: {e}')
            usb.util.dispose_resources(dev)
            return None
        print(f'  {self.age():5.2f}s loader answered: {ident}')
        return bot, dev, ident


def wait_for_loader(limit=20):
    search = LoaderSearch()
    while search.age() < limit:
        found = search.look()
        if found:
            return found
        time.sleep(0.02)
    sys.exit('Loader did not answer. The firmware was not changed. Report the lines above.')


def enter_loader():
    bot = usb_link.stock_session()  # stops here if this is not the expected camera
    print('Restarting the camera into its loader...')
    try:
        bot.cmd(b'\xda' + b'\xff' * 15)
        print('  restart command acknowledged')
    except USBError as e:  # it usually drops off USB before replying
        print(f'  restart command: {e}')
    bot.release()
    bot, dev, ident = wait_for_loader()
    if ident != ('buildwin', 'video050loader') or not usb_link.is_known_loader(dev):
        sys.exit('This loader is not the known one. Stopped; turn the camera off and on.')
    return bot


def copy_storage(bot, label):
    data = bytearray()
    while len(data) < SIZE:
        data += request(bot, 1, len(data), min(STEP, SIZE - len(data)))
        print(f'\r{label}: {100 * len(data) // SIZE}%', end='', flush=True)
    print()
    return bytes(data)


def give_to_user(*paths):
    """sudo creates files as root; hand them to the person who ran it."""
    uid, gid = int(os.environ.get('SUDO_UID', 0)), int(os.environ.get('SUDO_GID', 0))
    for path in paths:
        os.chown(path, uid, gid)


def save(copies):
    folder = OUT / time.strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    for n, data in enumerate(copies, 1):
        (folder / f'copy{n}.bin').write_bytes(data)
        print(f'copy{n}.bin  sha256 {hashlib.sha256(data).hexdigest()}')
    give_to_user(OUT, folder, *folder.iterdir())
    return folder


def main():
    if os.geteuid():
        sys.exit('Run this with sudo.')
    unmount()
    bot = enter_loader()
    load_helper(bot, ro_payload.build())
    chip = request(bot, 0, 0, 3)
    print(f'Storage chip ID: {chip.hex()}')
    if chip != CHIP:
        sys.exit(f'Expected {CHIP.hex()}. Stopped before copying; turn the camera off and on.')
    copies = [copy_storage(bot, f'Copy {n} of 2') for n in (1, 2)]
    bot.release()
    folder = save(copies)
    good = copies[0] == copies[1] and copies[0][4:8] == b'BLDR'
    print(
        'BACKUP GOOD: both copies match.' if good else 'BACKUP NOT USABLE: the copies differ or look wrong.'
    )
    print(f'Saved in {folder}\nNow unplug the camera and turn it off and on.')
    sys.exit(not good)


if __name__ == '__main__':
    try:
        main()
    except (USBError, RuntimeError) as e:
        sys.exit(f'\nStopped: {e}\nThe firmware was not changed. Unplug the camera and turn it off and on.')
