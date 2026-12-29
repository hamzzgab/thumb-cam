"""A simulated camera whose fourth timer runs, to see how much of the time the screen is lit.

The camera's own interrupt dispatcher, timer and pin routines run. Only the chip's registers and the passing
of time are pretended.
"""

from openrisc import STOP
from screen_light import COUNTER, LENGTH, PIN, PINS, STATE
from watched import Watched

# The driver's first instruction, which saves a register, is at ...cdc
DRIVER, SWITCH, READ = 0x02014CDC, 0x20000004, 0x20000013
READ_WORD, WRITE_WORD = 0x02002CF4, 0x02002CB8
DISPATCH = 0x0201FBD8  # what the interrupt entry in the start-up code calls
WANTED, WHICH, ENDED = (
    0x4800,
    0x480C,
    0x98B4,
)  # registers: interrupts let through, the one that came, timer's end
OURS = 3  # number of the interrupt
STATE_WHEN_ON = 0x3809  # counts at 144 MHz / 128, and interrupts at the end of each round


class Ticking:
    """What any simulated camera needs for a running timer."""

    inject = None  # after how many more instructions an interrupt comes

    def set_special(self, number, value):
        super().set_special(number, value)
        if number == COUNTER:
            self.waited = 0

    waited = 0

    @property
    def dark(self):
        return bool(self.special.get(PINS, 0) & PIN)

    @property
    def ticking(self):
        """Does the timer interrupt us?"""
        chip = self.special
        on = chip.get(STATE, 0) & 9 == 9 and bool(chip.get(WANTED, 0) >> OURS & 1)
        assert not on or chip[STATE] == STATE_WHEN_ON
        assert not (on and chip.get(0x8840, 0) >> 13 & 1), 'the timer has no clock'
        return on

    def interrupt(self):
        self.special[WHICH] = OURS
        self.special[ENDED] = 0
        self.call(DISPATCH)
        assert self.special[ENDED] & 0x20, 'the timer was not answered'

    def watch(self, turns, late=lambda: 0):
        """[(lit?, ticks)] of the next phases. `late` says how many ticks each interrupt has to wait."""
        phases = []
        for _ in range(2 * turns):
            assert self.ticking
            phases.append((not self.dark, self.special[LENGTH] + 1 + late()))
            self.interrupt()
        return phases

    def brightness(self, turns=20, late=lambda: 0):
        """Percent of the time the light is on."""
        if not self.ticking:
            return 100 * (not self.dark)
        self.watch(2)  # the first times are not those of the level yet
        phases = self.watch(turns, late)
        return 100 * sum(t for lit, t in phases if lit) / sum(t for _, t in phases)

    def switch(self, on):
        """What the camera does on wake-up, at start-up, for screen-off and at power-off."""
        self.call(DRIVER, 0, SWITCH, on)
        self.call(DRIVER, 0, READ, 0x02390000)
        assert self.get(0x02390000, 4) == on
        return self.brightness()

    def choose(self, word):
        self.call(WRITE_WORD, 29, word)
        return self

    def saved(self):
        return self.call(READ_WORD, 29)

    def remember(self):
        """A function that puts the camera back as it is now."""
        memory, special = bytes(self.m), dict(self.special)

        def back():
            self.m[:], self.special = memory, dict(special)

        return back

    def run(self, entry, limit):
        """As always, but with an interrupt after a given number of instructions, if the timer is on then."""
        if self.inject is None:
            return super().run(entry, limit)
        pc, steps = entry, 0
        while pc != STOP:
            assert steps < limit
            if self.inject == 0:
                self.inject = None
                if self.ticking:
                    kept = self.r[:], self.flag
                    self.interrupt()  # the entry code saves and restores all registers and the flag
                    assert (self.r, self.flag) == kept
                return steps + super().run(pc, limit)
            self.inject -= 1
            if pc in self.stubs:
                self.run_stub(self.stubs[pc])
                pc = self.r[9]
            else:
                pc = self.steps[pc](self, pc)
                self.r[0] = 0
            steps += 1
        return steps


class Lit(Ticking, Watched):
    pass
