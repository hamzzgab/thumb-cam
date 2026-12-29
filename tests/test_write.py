"""Drive write.py against a simulated processor and flash chip, including faults."""

import io

import pytest
from PIL import Image

import build
import filters
import firmware
import icons
import screen_light
import smooth_icons
import write as W
from fake_camera import WritableCamera
from firmware import BLOCK
from smooth_letters import PALETTE, ramps

# What differs between version 10 and this build
LOOK = {0xC000, 0x10000, 0x11000, 0x12000, 0x13000, 0x17000, 0x47000, 0x48000, 0x4C000, 0x84000, 0x85000}
LOOK |= {0x86000, 0xA2000, 0xA3000, 0xB0000, *W.SCREENS}
ALL = {0xA000, 0x6E000, 0x8B000, *W.LIGHT, *W.LAYOUT, *W.WORDS, *W.ICONS, *W.SCREENS}
TEST_AREA = {W.SCRATCH, W.SCRATCH + BLOCK}


class Flash(W.Flash):
    """Big reads are copied directly, only to keep the test quick."""

    def read(self, address, n):
        if n >= 0x10000:
            return bytes(self.bot.image[address : address + n])
        return super().read(address, n)


@pytest.fixture
def go(built, written):
    def run(cam, group, commit=True):
        return W.apply(Flash(cam), *built, written, group, commit)

    return run


def put_back(image, original, *blocks):
    """The image with these blocks as in the original."""
    out = bytearray(image)
    for a in blocks:
        out[a : a + BLOCK] = original[a : a + BLOCK]
    return out


def test_check_only_writes_nothing(go, before):
    cam = WritableCamera(before)
    assert go(cam, 'update', commit=False) is True
    assert not cam.touched


def test_update_gives_exactly_the_planned_firmware(go, before, new):
    cam = WritableCamera(before)
    changed = set(firmware.changed_blocks(before, new))
    assert go(cam, 'update') is True
    assert cam.image == new
    assert cam.touched == changed | TEST_AREA
    assert changed <= ALL
    cam.touched.clear()
    assert go(cam, 'update') is True
    assert not cam.touched, 'running it twice wrote something more'


def test_only_the_expected_blocks_change(before, new):
    assert set(firmware.changed_blocks(before, new)) == LOOK


def test_photo_compression_is_the_original(stock, new):
    assert new[0x6E000:0x6F000] == stock[0x6E000:0x6F000]


def test_restore_gives_exactly_the_original(go, new, stock):
    cam = WritableCamera(new)
    assert go(cam, 'restore') is True
    assert cam.image == stock


@pytest.mark.parametrize(
    ('choice', 'blocks'),
    [
        ('undo-space', [0xA000]),
        ('undo-words', [0xBC000, 0xBD000]),
        ('undo-video', [0x8B000]),
        ('undo-screens', [*W.LAYOUT, *W.LIGHT]),
    ],
)
def test_undo_puts_back_only_its_own_blocks(go, new, stock, choice, blocks):
    cam = WritableCamera(new)
    assert go(cam, choice) is True
    assert cam.image == put_back(new, stock, *blocks)


def test_undo_light_leaves_everything_but_the_light(go, new, before):
    """And both a later update and the undo still know what is on the camera."""
    cam, plain = WritableCamera(new), build.without(screen_light)
    assert go(cam, 'undo-light') is True
    assert cam.image == put_back(new, plain, 0x17000, 0x13000)
    assert cam.touched == {0x17000, 0x13000} | TEST_AREA
    assert go(cam, 'update') is True
    assert cam.image == new
    assert go(cam, 'undo-light') is True
    assert go(cam, 'undo-update') is True
    assert cam.image == before


def test_undo_update_returns_to_the_version_before(go, new, before):
    cam = WritableCamera(new)
    assert go(cam, 'undo-update') is True
    assert cam.image == before


def test_a_trial_version_is_replaced_and_can_be_put_back(built, written, before):
    """The trial also changed blocks that this version leaves alone."""
    trial = bytearray(before)
    for a in (*W.LIGHT, 0x85000):
        trial[a + 8 : a + 12] = b'call'
    trial, order = bytes(trial), []
    cam = WritableCamera(trial)
    cam.touched = type('Order', (set,), {'add': lambda self, a: order.append(a)})()
    assert W.apply(Flash(cam), *built, [*written, trial], 'update', True) is True
    assert cam.image == built[1]
    assert max(map(order.index, W.LIGHT)) < min(map(order.index, W.LAYOUT[1:3]))
    assert W.apply(Flash(cam), *built, [*written, trial], 'undo-update', True) is True
    assert cam.image == trial


def test_undo_quality_and_update_after_it(go, new, stock, written):
    cam = WritableCamera(written[0])
    assert go(cam, 'undo-quality') is True
    assert cam.image == put_back(written[0], stock, 0x6E000)
    assert go(cam, 'update') is True
    assert cam.image == new


def test_new_code_is_written_before_what_points_at_it():
    order, back = W.GROUPS['update'], W.UNDO['undo-screens']
    for letters in (*W.SCREENS, *W.ICONS):
        assert order.index(letters) < min(map(order.index, W.LAYOUT))
    for code in (0x4B000, 0x12000, *W.LIGHT):
        for user in (0x11000, 0x17000, 0x4C000, 0x84000, 0x85000):
            assert order.index(code) < order.index(user)
            assert back.index(user) < back.index(code)


def test_chip_with_big_erases_stops_with_firmware_intact(go, before):
    cam = WritableCamera(before, erase_size=65536)
    with pytest.raises(RuntimeError, match='erase'):
        go(cam, 'update')
    assert cam.image == before


def test_write_protected_chip_reports_failure(go, before, capsys):
    cam = WritableCamera(before, locked=ALL)
    assert go(cam, 'update') is False
    assert cam.image == before
    assert 'DO NOT UNPLUG' in capsys.readouterr().out


def test_one_bad_write_is_retried_and_verified(go, before, new, capsys):
    cam = WritableCamera(before, fail_once={0x4C000})
    assert go(cam, 'update') is True
    assert 'retry' in capsys.readouterr().out
    assert cam.image == new


def test_different_firmware_is_refused(go, before):
    image = bytearray(before)
    image[0x5000] ^= 1
    cam = WritableCamera(image)
    with pytest.raises(RuntimeError, match='0x5000'):
        go(cam, 'update')
    assert not cam.touched


def test_different_chip_is_refused(go, stock):
    cam = WritableCamera(stock, chip=b'\x5e\x40\x16')
    with pytest.raises(RuntimeError, match='unexpected storage chip'):
        go(cam, 'update')
    assert not cam.touched


@pytest.fixture
def guarded(stock):
    """A camera whose helper may only write 0xb1000 to 0xb2000."""
    flash = W.Flash(WritableCamera(stock))
    flash.window(0xB1000, 0xB2000)
    return flash


@pytest.mark.parametrize(
    ('command', 'address', 'data'),
    [
        (W.ERASE, 0, b''),
        (W.PROGRAM, 0, b'x' * 256),
        (W.ERASE, 0xB2000, b''),
        (W.ERASE, 0xB1100, b''),
    ],
)
def test_camera_side_guard_blocks_writes_outside_its_window(guarded, command, address, data):
    with pytest.raises(RuntimeError, match=f'command {command} failed'):
        guarded.run(command, address, len(data), data)
    assert not guarded.bot.touched


def test_small_reads_through_the_camera_code(guarded, stock):
    assert guarded.read(0xB1000, 1000) == stock[0xB1000 : 0xB1000 + 1000]


@pytest.mark.parametrize('number', [8, 9])
def test_start_and_end_screens_open_at_the_right_size(new, number):
    at, size = firmware.slot(new, number)
    im = Image.open(io.BytesIO(new[at : at + size]))
    im.load()
    assert im.size == (160, 80)


def test_icon_sizes_and_positions_are_unchanged(new, stock):
    (at, table, colours), (old_at, old, old_colours) = icons.load(new), icons.load(stock)
    assert (at, colours) == (old_at, old_colours)
    assert all(table[n] == old[n] for n in range(icons.COUNT) if n not in smooth_icons.BATTERIES)


def test_only_our_colours_are_added_and_four_menu_colours_changed(new, stock):
    at = firmware.slot(stock, 6)[0]
    changed = [i for i in range(256) if new[at + 4 * i :][:4] != stock[at + 4 * i :][:4]]
    last = PALETTE + len(ramps()[0])
    assert changed == [*range(30, last), *sorted(filters.COLOURS)]
    assert last < 60


# ---- The whole command, with the camera and the Mac's own tools replaced


@pytest.fixture
def saved(monkeypatch, tmp_path):
    """The versions the command keeps for later, in a place of their own."""
    kept = []

    def remember(data):
        kept.append(data)
        return tmp_path / 'written.bin'

    monkeypatch.setattr(W, 'remember', remember)
    monkeypatch.setattr(W.B, 'give_to_user', lambda path: None)
    return kept


@pytest.fixture
def command(monkeypatch, before, saved):
    """Run write.py with a fake camera in place of USB. Gives (exit status, camera)."""
    cam = WritableCamera(before)
    monkeypatch.setattr(W.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(W.B, 'unmount', lambda: None)
    monkeypatch.setattr(W.B, 'enter_loader', lambda: cam)
    monkeypatch.setattr(W, 'Flash', Flash)

    def run(*args):
        monkeypatch.setattr(W.sys, 'argv', ['write.py', *args])
        with pytest.raises(SystemExit) as stop:
            W.main()
        return stop.value.code, cam

    return run


def test_command_checks_only_unless_told_to_write(command, before, saved):
    status, cam = command('update')
    assert (status, cam.image, cam.released) == (False, before, True)
    assert not saved


def test_command_writes_when_told_to_and_keeps_the_version(command, new, saved):
    status, cam = command('update', 'WRITE')
    assert (status, cam.image) == (False, new)
    assert saved == [new]


def test_undo_keeps_nothing(command, before, saved):
    status, cam = command('undo-update', 'WRITE')
    assert (status, cam.image) == (False, before)
    assert not saved


@pytest.mark.parametrize('args', [(), ('nonsense',), ('update', 'write'), ('update', 'WRITE', 'more')])
def test_command_explains_itself_on_anything_else(command, args):
    status, cam = command(*args)
    assert status == W.__doc__
    assert not cam.commands


def test_command_needs_sudo(command, monkeypatch):
    monkeypatch.setattr(W.os, 'geteuid', lambda: 501)
    status, cam = command('update', 'WRITE')
    assert 'sudo' in status
    assert not cam.commands


def test_command_stops_if_the_build_changes_something_unexpected(command, monkeypatch, stock):
    odd = stock[:0x9000] + b'x' + stock[0x9001:]
    monkeypatch.setattr(W.build, 'build', lambda: (stock, odd))
    status, cam = command('update', 'WRITE')
    assert 'Unexpected changes' in status
    assert not cam.commands
