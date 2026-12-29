"""Which firmware files are accepted: any owner's own backup, if its program is the one we know."""

import pytest

import firmware


@pytest.fixture
def files(tmp_path, monkeypatch):
    """An empty place for backups and versions."""
    monkeypatch.setattr(firmware, 'BACKUPS', tmp_path / 'firmware')
    monkeypatch.setattr(firmware, 'VERSIONS', tmp_path / 'new-firmware')
    return tmp_path


def back_up(folder, first, second=None):
    place = folder / 'firmware/20260101-000000'
    place.mkdir(parents=True)
    (place / 'copy1.bin').write_bytes(first)
    (place / 'copy2.bin').write_bytes(first if second is None else second)


def changed(data, at):
    return data[:at] + bytes([data[at] ^ 1]) + data[at + 1 :]


def test_no_backup(files):
    with pytest.raises(firmware.NoBackup, match='No backup'):
        firmware.original()


def test_another_owners_settings_are_fine(files, stock):
    theirs = changed(stock, firmware.PROGRAM + 100)
    back_up(files, theirs)
    assert firmware.original() == theirs


def test_other_firmware_is_refused(files, stock):
    back_up(files, changed(stock, firmware.PROGRAM - 1))
    with pytest.raises(firmware.NoBackup, match='different firmware'):
        firmware.original()


def test_copies_that_differ_are_refused(files, stock):
    back_up(files, stock, changed(stock, firmware.PROGRAM + 100))
    with pytest.raises(firmware.NoBackup, match='differ'):
        firmware.original()


def test_written_versions_are_remembered_once_and_in_order(files):
    assert firmware.written() == []
    assert firmware.remember(b'first').exists()
    assert firmware.remember(b'second').exists()
    assert firmware.remember(b'first') is None
    assert firmware.written() == [b'first', b'second']


def test_a_damaged_saved_version_is_noticed(files):
    firmware.remember(b'first').write_bytes(b'other')
    with pytest.raises(AssertionError, match='has changed'):
        firmware.written()
