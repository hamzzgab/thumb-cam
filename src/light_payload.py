"""Helper that dims the screen's light by switching its pin. It has no code for the storage chip.

Commands: 1 = steady (address: 0 lit, 1 dark), 2 = count (address: how many ticks of the fourth timer to let
pass), 3 = switch (address: ticks lit, length: ticks dark, then in the data: how many times, and how late each
switch may be; the lateness is random, below a power of two).
The fourth timer only serves as a clock here. It cannot reach the pin by itself on this camera.
"""

from helper import DATA, MAGIC, STATUS, Helper

__all__ = ['MAGIC', 'build']

PIN = 1 << 9  # of port 0; low is lit
PINS, DIRECTION, TIMER_CLOCKS = 0x8000, 0x8040, 0x8840
STATE, COUNTER, LENGTH = 0x9830, 0x9834, 0x9838
COUNTING = 0x1802  # one of the modes in which the timer was seen counting on the camera
STEADY, COUNT, SWITCH = 1, 2, 3


class LightHelper(Helper):
    """r18, r19 = the two numbers, r20 = rounds left, r17 = random, r10 = its mask.

    The clock: r14 = the counter at the last look, r13 = full turns before it, r15 = when to go on.
    """

    def set_pin(self, high):
        self.updspr(PINS, PIN, PIN if high else 0)

    def start_clock(self):
        self.updspr(TIMER_CLOCKS, 0x2000, 0)
        self.wrspr(STATE, 0)
        self.wrspr(LENGTH, 0xFFFF)
        self.wrspr(COUNTER, 0)
        self.wrspr(STATE, COUNTING)
        self.addi(13, 0, 0)
        self.addi(14, 0, 0)
        self.addi(15, 0, 0)

    def pass_time(self, ticks):
        """Wait until this long after the last moment waited for, so lost time does not add up."""
        self.add(15, 15, ticks)
        self.ori(3, 15, 0)
        self.jall('wait until')
        self.nop()

    def steady(self):
        self.label('steady')
        self.sfeqi(18, 0)
        self.go_if('lit')
        self.set_pin(True)
        self.go('done')
        self.label('lit')
        self.set_pin(False)
        self.go('done')

    def count(self):
        self.label('count')
        self.start_clock()
        self.pass_time(18)
        self.go('stop clock')

    def switch(self):
        self.label('switch')
        self.lwz(20, 16, DATA)
        self.lwz(10, 16, DATA + 4)
        self.addi(17, 0, 1)
        self.start_clock()
        self.label('round')
        for high, ticks in ((False, 19), (True, 18)):  # lit after the dark time, dark after the lit time
            self.pass_time(ticks)
            self.be_late()
            self.set_pin(high)
        self.addi(20, 20, -1)
        self.sfnei(20, 0)
        self.go_if('round')
        self.label('stop clock')
        self.wrspr(STATE, 0)
        self.go('done')

    def be_late(self):
        """Wait a little more, as an interrupt would while another one is being served."""
        self.add(5, 17, 17)
        self.add(5, 5, 5)
        self.add(17, 17, 5)
        self.addi(17, 17, 12345)
        self.srli(3, 17, 12)
        self.and_(3, 3, 10)
        self.add(3, 3, 15)
        self.jall('wait until')
        self.nop()

    def wait_until(self):
        """Return once the clock is at r3 or later. The counter starts again after 0xFFFF."""
        self.label('wait until')
        self.mfspr(5, 0, COUNTER)
        self.sfgeu(5, 14)
        self.go_if('same turn')
        self.const(6, 0x10000)
        self.add(13, 13, 6)
        self.label('same turn')
        self.ori(14, 5, 0)
        self.add(5, 5, 13)
        self.sfgeu(5, 3)
        self.go_if('waited')
        self.go('wait until')
        self.label('waited')
        self.jr(9)
        self.nop()


def build(base=0x2000):
    a = LightHelper(base)
    a.begin()
    a.updspr(DIRECTION, PIN, 0)
    a.lwz(18, 16, 12)
    a.lwz(19, 16, 16)
    a.addi(8, 0, 0)
    for number, label in ((STEADY, 'steady'), (COUNT, 'count'), (SWITCH, 'switch')):
        a.on_command(number, label)
    a.addi(8, 0, 3)
    a.go('done')
    a.steady()
    a.count()
    a.switch()
    a.wait_until()
    a.label('done')
    a.sw(16, STATUS, 8)
    a.end()
    return a.finish()
