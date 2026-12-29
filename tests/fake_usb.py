"""A stand-in for the USB library: the camera as a disk that restarts into its loader when told to."""

import struct
from types import SimpleNamespace

import usb.core
import usb.util

STOCK = SimpleNamespace(
    ids=(0x0219, 0x3280),
    device=bytes.fromhex('120110010000004019028032000101020001'),
    config=bytes.fromhex('0902200001010080320904040002080650000705810200020107050102000201'),
    strings={3: '20160418V1.000'},
    inquiry=b'\0' * 8 + b'Buildwin' + b'Media-Player    ' + b'1.00',
)
LOADER = SimpleNamespace(
    ids=(0x1908, 0x3319),
    device=bytes.fromhex('120100020000004008191933000101020001'),
    config=bytes.fromhex('0902200001010080300904000002080650000705810240000007050102400000'),
    strings={1: 'BUILDWIN', 2: 'BLDR v1.00'},
    inquiry=bytes.fromhex('008002022c0000004275696c6457696e566964656f3035304c6f616465722020312e3030'),
)
READ_MEMORY = 0xFFFFFFFF  # no routine to call afterwards


class Interface(list):
    """The disk interface with its two bulk ends."""

    bInterfaceSubClass, bInterfaceProtocol = 6, 0x50

    def __init__(self, config):
        super().__init__(SimpleNamespace(bEndpointAddress=e, bmAttributes=2) for e in (0x81, 0x01))
        self.bInterfaceNumber = config[11]


class Device:
    """One USB device. `camera` is a fake loader that holds the memory and runs the helpers."""

    def __init__(self, bus, kind):
        self.bus, self.kind = bus, kind
        self.idVendor, self.idProduct = kind.ids
        self.replies, self.waiting = [], None

    def get_active_configuration(self):
        return self

    def is_kernel_driver_active(self, interface):
        return True

    def detach_kernel_driver(self, interface):
        self.bus.log.append(('detach', interface))

    def ctrl_transfer(self, kind, request, value, index, length):
        return (self.kind.device if value == 0x0100 else self.kind.config)[:length]

    def write(self, end, data, timeout=0):
        self.bus.log.append((self.idProduct, end, bytes(data)))
        if self.waiting is not None:
            tag, address = self.waiting
            self.waiting = None
            self.bus.camera.fill(address, data)
            self.finish(tag)
            return len(data)
        _, tag, length, direction, _, size, command = struct.unpack('<4sIIBBB16s', data)
        self.obey(command[:size], tag, length, direction)
        return len(data)

    def finish(self, tag, data=b''):
        self.replies += [data] if data else []
        self.replies.append(struct.pack('<4sIIB', b'USBS', tag, 0, 0))

    def obey(self, command, tag, length, direction):
        if command[0] == 0x12:
            self.finish(tag, self.kind.inquiry)
        elif command[0] == 0xDA:
            self.bus.restart()
        elif command[0] == 0xCB:
            assert self.kind.ids == LOADER.ids, 'memory command sent outside the loader'
            _, address, routine = struct.unpack('<III', command[1:13])
            if not direction:
                self.waiting = tag, address
                return
            if routine != READ_MEMORY:
                self.bus.camera.cmd(command, length)
            self.finish(tag, self.bus.camera.rom_read(address, length))
        else:
            raise AssertionError(f'unknown command {command.hex()}')

    def read(self, end, length, timeout=0):
        if not self.replies:
            raise usb.core.USBError('No such device (it may have been disconnected)')
        return self.replies.pop(0)


class Bus:
    """What is plugged in. `loader` is what appears after the restart command; None for nothing."""

    def __init__(self, camera, stock=STOCK, loader=LOADER):
        self.camera, self.loader, self.log = camera, loader, []
        self.devices = [Device(self, stock)]

    def restart(self):
        self.devices = [Device(self, self.loader)] if self.loader else []

    def find(self, find_all=True, idVendor=None, idProduct=None, backend=None):
        wanted = (idVendor, idProduct)
        return [d for d in self.devices if idVendor is None or (d.idVendor, d.idProduct) == wanted]

    def install(self, monkeypatch):
        monkeypatch.setattr(usb.core, 'find', self.find)
        monkeypatch.setattr(usb.util, 'find_descriptor', lambda d, **_: Interface(d.kind.config))
        monkeypatch.setattr(usb.util, 'claim_interface', lambda d, i: self.log.append(('claim', i)))
        monkeypatch.setattr(usb.util, 'release_interface', lambda d, i: self.log.append(('release', i)))
        monkeypatch.setattr(usb.util, 'dispose_resources', lambda d: None)
        monkeypatch.setattr(usb.util, 'get_string', lambda d, n: d.kind.strings.get(n))
        return self
