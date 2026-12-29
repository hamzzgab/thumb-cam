"""The light test switches the light as asked, and touches only its pin and a timer, never the storage."""

from itertools import pairwise

import pytest

import light_payload as L
import light_test
from fake_camera import WATCHDOG, FakeCamera

OTHER = 0x0001_0500  # bits of other pins and parts, which must stay as they are
RATE = 1_125_000
MINE = {L.PINS, L.DIRECTION, L.TIMER_CLOCKS, L.STATE, L.COUNTER, L.LENGTH, WATCHDOG}


class LightCamera(FakeCamera):
    """Its timer moves a few ticks at every look. Notes when the pin changes."""

    step = 7

    def __init__(self):
        super().__init__(b'')
        self.used, self.time, self.began, self.moves = set(), 0, 0, []
        for register in (L.PINS, L.DIRECTION, L.TIMER_CLOCKS):
            self.special[register] = OTHER

    def now(self):
        return self.time / RATE

    def cmd(self, command, n, timeout=0):
        self.time += RATE // 1000  # USB takes about a millisecond
        super().cmd(command, n, timeout)

    def set_special(self, number, value):
        self.used.add(number)
        if number == L.PINS and (value ^ self.special[number]) & L.PIN:
            self.moves.append((self.time, value >> 9 & 1))
        if number == L.COUNTER:
            self.began = self.time - value
        super().set_special(number, value)

    def get_special(self, number):
        if number == L.COUNTER and self.special.get(L.STATE) == L.COUNTING:
            assert not self.special[L.TIMER_CLOCKS] >> 13 & 1, 'the timer has no clock'
            self.time += self.step
            return (self.time - self.began) % (self.special[L.LENGTH] + 1)
        return super().get_special(number)


@pytest.fixture
def camera(monkeypatch):
    monkeypatch.setattr(light_test, 'SAMPLE', RATE // 10)
    monkeypatch.setattr(light_test, 'SECONDS', 1)
    monkeypatch.setattr(light_test, 'SPEED', 50)
    cam = LightCamera()
    light_test.B.load_helper(cam, L.build())
    return cam


def pulses(moves):
    """(ticks lit, ticks from one start to the next) of every full turn."""
    starts = [(at, end) for (at, high), (end, _) in pairwise(moves) if not high]
    return [(end - at, after - at) for (at, end), (after, _) in pairwise(starts)]


def test_steady_light_on_and_off(camera):
    for dark in (1, 0):
        light_test.ask(camera, L.STEADY, dark)
        assert camera.special[L.PINS] == OTHER | dark * L.PIN


@pytest.mark.parametrize(('lit', 'dark'), [(360, 4140), (2250, 2250), (5760, 66240), (70000, 70000)])
def test_every_turn_has_the_right_length(camera, lit, dark):
    """Also when one part is longer than the counter can count."""
    light_test.ask(camera, L.STEADY, 1)
    camera.moves.clear()
    light_test.ask(camera, L.SWITCH, lit, dark, 20, 0)
    found = pulses(camera.moves)
    assert len(found) == 19
    for on, turn in found:
        assert on == pytest.approx(lit, abs=3 * camera.step)
        assert turn == pytest.approx(lit + dark, abs=3 * camera.step)
    assert found and sum(turn for _, turn in found) == pytest.approx(19 * (lit + dark), abs=3 * camera.step)
    assert camera.special[L.PINS] & L.PIN, 'must end dark, so a gap makes no flash'


def test_uneven_switching_stays_within_its_limit(camera):
    light_test.ask(camera, L.STEADY, 1)
    camera.moves.clear()
    light_test.ask(camera, L.SWITCH, 675, 3825, 60, 63)
    found = [on for on, _ in pulses(camera.moves)]
    assert max(found) - min(found) > 30
    assert all(abs(on - 675) <= 63 + 3 * camera.step for on in found)


def test_the_clock_is_measured(camera):
    assert light_test.clock_rate(camera, camera.now) == pytest.approx(RATE, rel=0.01)


def test_a_timer_that_is_much_too_slow_is_reported(camera):
    with pytest.raises(RuntimeError, match='unlikely speed'):
        light_test.clock_rate(camera, lambda: camera.now() * 100)


def test_lateness_is_rounded_down():
    assert light_test.mask_for(0, RATE) == 0
    assert light_test.mask_for(0.05, RATE) == 31  # 56 ticks
    assert light_test.mask_for(0.05, 18_000_000) == 511  # 900 ticks


def test_the_whole_test_leaves_everything_else_alone(camera, capsys):
    light_test.run(camera, camera.now)
    out = capsys.readouterr().out
    assert out.count('STEP') == len(light_test.STEPS)
    assert out.count('50 times a second') == 5
    assert 'Timer: 1.1' in out
    assert camera.used <= MINE
    assert not camera.commands  # nothing was ever said to the storage chip
    assert camera.special[L.STATE] == 0
    assert camera.special[L.PINS] == camera.special[L.DIRECTION] == OTHER


def test_an_unknown_command_is_refused(camera):
    with pytest.raises(RuntimeError, match='status 3'):
        light_test.ask(camera, 9)
