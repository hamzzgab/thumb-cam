"""Drive clock.py against a simulated processor and clock circuit."""

from datetime import datetime, timedelta

import pytest

import clock as C
from fake_camera import CLOCK_CONTROL, CLOCK_DATA, WATCHDOG, ClockCamera

NOW = datetime(2026, 12, 28, 19, 30, 0)
SHOWN = datetime(2026, 1, 2, 7, 50, 0)


def go(cam, commit=True, now=NOW):
    C.load(cam)

    def sleep(seconds):
        cam.t += seconds

    return C.adjust(cam, commit, lambda: now + timedelta(seconds=cam.t), sleep)


def test_check_only_reads_the_time_and_sets_nothing():
    cam = ClockCamera(SHOWN)
    old, _ = go(cam, commit=False)
    assert abs((old - SHOWN).total_seconds() - cam.t) <= 1.1
    assert not cam.sets


def test_set_gives_the_camera_the_mac_time():
    cam = ClockCamera(SHOWN)
    go(cam)
    assert cam.sets == 1
    assert abs(cam.value() - (NOW - C.EPOCH).total_seconds() - cam.t) <= 1
    assert cam.used == {WATCHDOG, CLOCK_CONTROL, CLOCK_DATA}, 'used more than the clock, or the storage chip'
    assert cam.special[CLOCK_CONTROL] == 0x1034, 'clock control was not put back'


def test_hello_touches_no_clock_register():
    cam = ClockCamera(SHOWN)
    C.load(cam)
    C.ask(cam, C.clock_payload.HELLO)
    assert cam.used == {WATCHDOG}


@pytest.mark.parametrize(
    ('start', 'fault', 'now', 'message'),
    [
        (SHOWN, {'marker': bytes(4)}, NOW, 'marker'),
        (SHOWN, {'ticking': False}, NOW, 'not ticking'),
        (SHOWN, {'dead': True}, NOW, 'did not answer'),
        (datetime(2000, 1, 1), {}, NOW, 'makes no sense'),
        (SHOWN, {}, datetime(2020, 1, 1), 'Mac clock'),
    ],
    ids=['missing marker', 'stopped clock', 'clock not answering', 'nonsense reading', 'wrong Mac clock'],
)
def test_refuses_and_sets_nothing(start, fault, now, message):
    cam = ClockCamera(start, **fault)
    with pytest.raises(RuntimeError, match=message):
        go(cam, now=now)
    assert not cam.sets


def test_time_that_does_not_stick_is_reported():
    with pytest.raises(RuntimeError, match='the new time did not stick'):
        go(ClockCamera(SHOWN, ignore=True))


def test_log_keeps_the_gap_between_the_clocks(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'LOG', tmp_path / 'log.csv')
    monkeypatch.setattr(C.B, 'give_to_user', lambda *paths: None)
    C.log(SHOWN, NOW, True)
    C.log(SHOWN, NOW, False)
    assert C.LOG.read_text().splitlines() == [
        'mac_time,camera_time,was_set',
        '2026-12-28 19:30:00,2026-01-02 07:50:00,True',
        '2026-12-28 19:30:00,2026-01-02 07:50:00,False',
    ]
