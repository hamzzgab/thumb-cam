"""The Mac's side of the USB link, against a fake device: only the known camera is ever sent anything."""

import plistlib
import struct
from copy import copy

import pytest

import backup as B
import fake_usb
import usb_link
from fake_camera import FakeCamera, Loader
from fake_usb import LOADER, STOCK, Bus

RESTART, MEMORY = 0xDA, 0xCB


def changed(kind, **parts):
    other = copy(kind)
    vars(other).update(parts)
    return other


def commands(bus):
    """Every command byte sent, in order, with the product number of the device it went to."""
    sent = [entry for entry in bus.log if len(entry) == 3 and entry[2][:4] == b'USBC']
    return [(product, struct.unpack_from('<15x16s', data)[0][0]) for product, _, data in sent]


@pytest.fixture
def plug_in(monkeypatch):
    return lambda camera=None, **kinds: Bus(camera or Loader(), **kinds).install(monkeypatch)


def test_the_known_camera_is_taken_into_its_loader(plug_in):
    bus = plug_in()
    bot = B.enter_loader()
    assert bot.dev.idProduct == 0x3319
    assert commands(bus) == [(0x3280, 0x12), (0x3280, RESTART), (0x3319, 0x12)]
    assert bus.log[0] == ('detach', STOCK.config[11])


@pytest.mark.parametrize(
    'difference',
    [
        {'device': b'\x12' + bytes(17)},
        {'config': STOCK.config[:-1] + b'\0'},
        {'strings': {3: '20200101V1.000'}},
        {'inquiry': b'\0' * 8 + b'Generic ' + b'Flash Disk      ' + b'1.00'},
    ],
)
def test_another_camera_is_never_restarted(plug_in, difference):
    bus = plug_in(stock=changed(STOCK, **difference))
    with pytest.raises(SystemExit):
        B.enter_loader()
    assert {command for _, command in commands(bus)} <= {0x12}


def test_no_camera_and_two_cameras_are_refused(plug_in):
    bus = plug_in()
    bus.devices *= 2
    with pytest.raises(SystemExit, match='more than one'):
        usb_link.stock_session()
    bus.devices = []
    with pytest.raises(SystemExit, match='not found'):
        usb_link.stock_session()


@pytest.mark.parametrize(
    'difference',
    [
        {'device': LOADER.device[:-1] + b'\2'},
        {'config': LOADER.config[:-1] + b'\1'},
        {'strings': {1: 'BUILDWIN', 2: 'BLDR v2.00'}},
        {'inquiry': LOADER.inquiry.replace(b'050', b'060')},
    ],
)
def test_an_unknown_loader_gets_no_memory_command(plug_in, difference):
    bus = plug_in(loader=changed(LOADER, **difference))
    with pytest.raises(SystemExit, match='not the known one'):
        B.enter_loader()
    assert MEMORY not in {command for _, command in commands(bus)}


def test_a_loader_that_never_comes_is_reported(plug_in, capsys):
    plug_in(loader=None).restart()
    with pytest.raises(SystemExit, match='did not answer'):
        B.wait_for_loader(limit=0.05)
    assert 'USB devices: none' in capsys.readouterr().out


def test_a_loader_that_fails_at_first_is_tried_again(plug_in, monkeypatch, capsys):
    bus = plug_in()
    bus.restart()
    failures = [NotImplementedError('busy')] * 2
    answer = usb_link.Bot.inquiry

    def inquiry(bot):
        if failures:
            raise failures.pop()
        return answer(bot)

    monkeypatch.setattr(usb_link.Bot, 'inquiry', inquiry)
    assert B.wait_for_loader()[2] == ('buildwin', 'video050loader')
    assert capsys.readouterr().out.count('loader found, but') == 1  # the same error is printed once


# ---- Finding and unmounting the disk


@pytest.fixture
def mac(monkeypatch):
    """Pretend disks, by name. Gives the list of commands that were run."""

    def disks(*names, refuse=0):
        ran = []

        def output(command):
            if command[1] == 'list':
                return plistlib.dumps({'WholeDisks': [f'disk{i}' for i in range(len(names))]})
            return plistlib.dumps({'MediaName': names[int(command[-1][4:])]})

        def run(command):
            ran.append(command)
            failed = command[0] == 'diskutil' and len(ran) - 1 <= refuse
            return type('Done', (), {'returncode': int(failed)})

        monkeypatch.setattr(B.subprocess, 'check_output', output)
        monkeypatch.setattr(B.subprocess, 'run', run)
        return ran

    return disks


UNMOUNT, FORCE = ['diskutil', 'unmountDisk'], ['diskutil', 'unmountDisk', 'force']


def test_only_the_camera_is_unmounted(mac):
    ran = mac('Holiday Backup', 'Media-Player ')
    B.unmount()
    assert ran == [['sync'], [*UNMOUNT, 'disk1']]


def test_unmounting_is_forced_only_if_needed(mac):
    ran = mac('Media-Player', refuse=1)
    B.unmount()
    assert ran == [['sync'], [*UNMOUNT, 'disk0'], [*FORCE, 'disk0']]


def test_a_disk_that_stays_mounted_stops_everything(mac):
    mac('Media-Player', refuse=2)
    with pytest.raises(SystemExit, match='Could not unmount'):
        B.unmount()


@pytest.mark.parametrize('names', [(), ('Holiday Backup',), ('Media-Player', 'Media-Player')])
def test_anything_but_one_camera_disk_is_refused(mac, names):
    ran = mac(*names)
    with pytest.raises(SystemExit, match='Expected one camera disk'):
        B.unmount()
    assert not ran


# ---- The whole backup command


@pytest.fixture
def back_up(plug_in, mac, monkeypatch, tmp_path):
    def run(camera):
        plug_in(camera)
        mac('Media-Player')
        monkeypatch.setattr(B.os, 'geteuid', lambda: 0)
        monkeypatch.setattr(B.os, 'chown', lambda *args: None)
        monkeypatch.setattr(B, 'OUT', tmp_path)
        monkeypatch.setattr(B, 'SIZE', 5000)  # a small piece, to keep this quick
        with pytest.raises(SystemExit) as stop:
            B.main()
        return stop.value.code

    return run


def test_backup_saves_two_equal_copies(back_up, stock, tmp_path):
    assert back_up(FakeCamera(stock)) == 0
    assert [p.read_bytes() for p in sorted(tmp_path.glob('*/copy*.bin'))] == [stock[:5000]] * 2


def test_backup_of_something_else_is_called_unusable(back_up, stock, capsys):
    assert back_up(FakeCamera(bytes(8) + stock[8:])) == 1
    assert 'NOT USABLE' in capsys.readouterr().out


def test_backup_stops_at_an_unknown_chip(back_up, stock, tmp_path):
    assert 'Stopped before copying' in back_up(FakeCamera(stock, chip=b'\x5e\x40\x16'))
    assert not list(tmp_path.iterdir())


def test_fake_device_refuses_memory_commands_outside_the_loader(plug_in):
    """The tests above rely on this."""
    plug_in()
    bot = usb_link.stock_session()
    with pytest.raises(AssertionError, match='outside the loader'):
        bot.rom_read(0, 4)
    assert fake_usb.STOCK.config[11] == 4
