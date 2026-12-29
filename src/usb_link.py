"""USB connection to the camera and to its loader (Buildwin/AppoTech, USB 0219:3280).

Before the restart command the camera's USB description must match the known one, and before any memory
command the loader's must. Derived from tbelbek/luxorparts-kdc030d-re (MIT, see LICENSE-usb); protocol from
github.com/matu6968/Action_Digital_Kids_Camera_DOOM. macOS needs sudo to take over the disk driver.
"""

import contextlib
import struct
import sys
from ctypes.util import find_library
from pathlib import Path

import usb.backend.libusb1
import usb.core
import usb.util

LIBUSB = [  # where Homebrew puts it, on newer and on older Macs
    path
    for path in ('/opt/homebrew/lib/libusb-1.0.dylib', '/usr/local/lib/libusb-1.0.dylib')
    if Path(path).exists()
]
BACKEND = usb.backend.libusb1.get_backend(
    find_library=lambda name: LIBUSB[0] if LIBUSB else find_library(name)
)
STOCK_IDS = ((0x0219, 0x3280), (0x1908, 0x3283))
LOADER_ID = (0x1908, 0x3319)
ROM_FN = 0x00102620  # the loader's own memory helper, used by command 0xCB
STOCK_DEVICE = bytes.fromhex('120110010000004019028032000101020001')
STOCK_CONFIG = bytes.fromhex('0902200001010080320904040002080650000705810200020107050102000201')
STOCK_STAMP = '20160418V1.000'
LOADER_NAMES = {'BUILDWIN', 'BLDR v1.00'}
LOADER_DEVICES = {
    bytes.fromhex('120100020000004008191933000101020001'),
    bytes.fromhex('120110010000004008191933000101020001'),
}
LOADER_CONFIGS = {
    bytes.fromhex('0902200001010080300904000002080650000705810240000007050102400000'),
    bytes.fromhex('0902200001010080300904000002080650000705810200020007050102000200'),
}


class Bot:
    """The disk interface of a USB device ('bulk-only transport')."""

    def __init__(self, dev):
        self.dev, self.tag = dev, 0x4B440000
        interface = usb.util.find_descriptor(dev.get_active_configuration(), bInterfaceClass=8)
        if interface is None or (interface.bInterfaceSubClass, interface.bInterfaceProtocol) != (6, 0x50):
            raise RuntimeError('no SCSI/BOT mass-storage interface')
        self.iface = interface.bInterfaceNumber
        bulk = usb.util.ENDPOINT_TYPE_BULK
        ends = [e.bEndpointAddress for e in interface if usb.util.endpoint_type(e.bmAttributes) == bulk]
        self.ep_in = next(e for e in ends if e & 0x80)
        self.ep_out = next(e for e in ends if not e & 0x80)
        if dev.is_kernel_driver_active(self.iface):
            dev.detach_kernel_driver(self.iface)
        usb.util.claim_interface(dev, self.iface)

    def cmd(self, cdb, length=0, timeout=1500):
        self.tag += 1
        direction = 0x80 if length else 0
        head = struct.pack('<4sIIBBB16s', b'USBC', self.tag, length, direction, 0, len(cdb), cdb)
        if self.dev.write(self.ep_out, head, timeout=timeout) != len(head):
            raise RuntimeError('short command')
        data = bytes(self.dev.read(self.ep_in, length, timeout=timeout)) if length else b''
        status = bytes(self.dev.read(self.ep_in, 13, timeout=timeout))
        good = len(status) == 13 and struct.unpack('<4sIIB', status) == (b'USBS', self.tag, 0, 0)
        if not good or len(data) != length:
            raise RuntimeError(f'bad reply: status={status.hex()} data={len(data)}/{length}')
        return data

    def inquiry(self):
        d = self.cmd(b'\x12\x00\x00\x00\x24\x00', 36)
        return plain(d[8:16]), plain(d[16:32])

    def rom_read(self, address, length):
        return self.cmd(b'\xcb' + struct.pack('<III', ROM_FN, address, 0xFFFFFFFF) + b'\xff' * 3, length)

    def release(self):
        with contextlib.suppress(usb.core.USBError):
            usb.util.release_interface(self.dev, self.iface)
        usb.util.dispose_resources(self.dev)


def plain(name):
    return ''.join(c for c in name.decode(errors='replace').casefold() if c.isalnum())


def descriptors(dev):
    """The device's own description of itself: device (18 bytes) and full configuration."""
    device = bytes(dev.ctrl_transfer(0x80, 6, 0x0100, 0, 18))
    total = int.from_bytes(bytes(dev.ctrl_transfer(0x80, 6, 0x0200, 0, 9))[2:4], 'little')
    return device, bytes(dev.ctrl_transfer(0x80, 6, 0x0200, 0, total))


def is_known_loader(dev):
    device, config = descriptors(dev)
    names = {usb.util.get_string(dev, 1), usb.util.get_string(dev, 2)}
    return names == LOADER_NAMES and device in LOADER_DEVICES and config in LOADER_CONFIGS


def find_camera():
    found = [
        d
        for vendor, product in STOCK_IDS
        for d in usb.core.find(find_all=True, idVendor=vendor, idProduct=product, backend=BACKEND)
    ]
    if len(found) > 1:
        sys.exit('more than one camera connected; stop')
    if not found:
        sys.exit('camera not found in disk mode (0219:3280 / 1908:3283)')
    return found[0]


def stock_session():
    """Connect to the camera in its normal disk mode, only if it is exactly the known one."""
    dev = find_camera()
    print(f'stock device {dev.idVendor:04x}:{dev.idProduct:04x}')
    if descriptors(dev) != (STOCK_DEVICE, STOCK_CONFIG) or usb.util.get_string(dev, 3) != STOCK_STAMP:
        sys.exit('stock USB descriptors differ from the reference SDK build; stop')
    bot = Bot(dev)
    ident = bot.inquiry()
    print(f'INQUIRY: {ident}')
    if ident != ('buildwin', 'mediaplayer'):
        sys.exit('not Buildwin Media-Player; stop')
    return bot
