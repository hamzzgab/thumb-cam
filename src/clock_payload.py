"""Helper that talks only to the camera's clock. It has no code for the storage chip.

Commands: 0 = do nothing (checks the helper runs), 0xE0 = read the clock, 0x52 = read the 4-byte
'clock is valid' marker, 0xF0 = set the clock.
"""

from helper import DATA, MAGIC, STATUS, Helper

__all__ = ['MAGIC', 'build']

CONTROL, VALUE = 0x88E0, 0x88EC
HELLO, MARKER, READ, SET = 0, 0x52, 0xE0, 0xF0


class ClockHelper(Helper):
    def exchange(self):
        self.jall('byte')
        self.nop()
        self.sfnei(8, 0)
        self.go_if('done')

    def send(self, value):
        self.addi(3, 0, value)
        self.exchange()

    def choose_command(self):
        self.begin()
        self.on_command(HELLO, 'hello')
        # Same access as the camera's boot code (0x01ffe1d0). Bit 0x200 must stay off: it turns on the
        # once-a-second interrupt, which the USB loader probably cannot handle (first try dropped off USB).
        self.mfspr(14, 0, CONTROL)
        self.updspr(CONTROL, 0x140, 0x140)
        self.on_command(READ, 'read')
        self.on_command(MARKER, 'marker')
        self.on_command(SET, 'set')
        self.addi(8, 0, 3)
        self.go('done')

    def reading(self):
        self.label('marker')
        self.send(MARKER)
        self.send(4)
        self.go('receive')
        self.label('read')
        self.send(READ)
        self.label('receive')
        for i in range(4):
            self.send(0)
            self.sb(16, DATA + i, 11)
        self.go('done')

    def setting(self):
        self.label('set')
        self.send(SET)
        for i in range(4):
            self.lbz(3, 16, DATA + i)
            self.exchange()
        self.go('done')

    def finish_up(self):
        self.label('hello')
        self.sw(16, STATUS, 0)
        self.go('ret')
        self.label('done')  # r8 = 0 when all went well
        self.updspr(CONTROL, 0x100, 0)
        self.mtspr(0, 14, CONTROL)
        self.sw(16, STATUS, 8)
        self.end()

    def byte_routine(self):
        """Send r3; the reply is in r11, r8 = error."""
        self.label('byte')
        self.mtspr(0, 3, VALUE)
        self.const(7, 0x8000)
        self.label('poll')
        self.mfspr(5, 0, CONTROL)
        self.andi(5, 5, 8)
        self.sfeqi(5, 0)
        self.go_if('got')
        self.addi(7, 7, -1)
        self.sfnei(7, 0)
        self.go_if('poll')
        self.addi(8, 0, 2)
        self.jr(9)
        self.nop()
        self.label('got')
        self.mfspr(11, 0, VALUE)
        self.andi(11, 11, 0xFF)
        self.addi(8, 0, 0)
        self.jr(9)
        self.nop()


def build(base=0x2000):
    a = ClockHelper(base)
    a.choose_command()
    a.reading()
    a.setting()
    a.finish_up()
    a.byte_routine()
    return a.finish()
