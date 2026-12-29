"""Parts shared by the small helpers that run in the camera's memory while it is in its USB loader.

The loader calls a helper with r3 = its request: magic(0) sequence(4) command(8) address(12) length(16)
status(20) flags(24) data(28). The storage helpers are derived from tbelbek/luxorparts-kdc030d-re (MIT).
"""

from assembler import Asm

MAGIC = 0x52585041
STATUS, DATA = 20, 28  # places in the request
KEPT = (1, 2, 9, 10, 14, 16, 18, 20)  # registers the loader relies on; losing one breaks its USB link
WATCHDOG = 0x880C
CONTROL, START, STATE, BYTE = 0x9000, 0x9244, 0x9248, 0x9250  # the storage chip's connection
SELECT = 0x4000  # in CONTROL; 0 = chip selected
READ_BACK = 0x80  # in CONTROL; the byte travels from the chip
INIT_UPDATES = [
    (0x8850, 0xF0000000, 0x30000000),
    (0x8844, 0x8, 0),
    (0x8840, 0x100000, 0),
    (0x8344, 0x300000, 0x100000),
    (0x8100, 0xD00, 0xD00),
    (0x8040, 0xD00, 0),
    (0x8000, 0x400, 0x400),
]
INIT_WRITES = [
    (0x9000, 0x01115005),
    (0x9004, 0),
    (0x9008, 0),
    (0x900C, 0),
    (0x9244, 0x03FF0000),
    (0x9248, 0),
    (0x924C, 5),
    *((register, 0) for register in range(0x9250, 0x9280, 4)),
    (0x9260, 0xFFFF),
    (0x9264, 0xFFFFFFFF),
    (0x926C, 0x0FFFFFFF),
    (0x9270, 0x0FFFFFFF),
]


class Helper(Asm):
    """Start, finish and command choice, the same in every helper. r16 = request, r8 = error."""

    def go(self, label):
        self.j(label)
        self.nop()

    def go_if(self, label):
        self.bf(label)
        self.nop()

    def begin(self):
        """Save registers, stop the watchdog, mark the request 'not done', check its magic number."""
        self.addi(11, 3, -0x100)
        for i, register in enumerate(KEPT):
            self.sw(11, 4 * i, register)
        self.addi(1, 3, -0x110)
        self.ori(16, 3, 0)
        self.const(2, 0x5500)
        self.mtspr(0, 2, WATCHDOG)
        self.const(2, 1)
        self.sw(16, STATUS, 2)
        self.lwz(5, 16, 0)
        self.const(6, MAGIC)
        self.sfne(5, 6)
        self.go_if('ret')
        self.lwz(17, 16, 8)

    def on_command(self, number, label):
        self.sfeqi(17, number)
        self.go_if(label)

    def end(self):
        self.label('ret')
        self.addi(11, 1, 0x10)
        for i, register in enumerate(KEPT):
            self.lwz(register, 11, 4 * i)
        self.jr(9)
        self.nop()


class StorageHelper(Helper):
    """Talks to the storage chip. r18 = address, r19 = length, r20 = counter."""

    def arguments(self):
        self.lwz(18, 16, 12)
        self.lwz(19, 16, 16)

    def select(self):
        self.updspr(CONTROL, SELECT, 0)

    def deselect(self):
        self.updspr(CONTROL, SELECT, SELECT)

    def exchange(self):
        """Send r3 in the direction in r4; the reply is in r11. Gives up on an error."""
        self.jall('byte')
        self.nop()
        self.sfnei(8, 0)
        self.go_if('done')

    def send(self, value):
        self.addi(3, 0, value)
        self.addi(4, 0, 0)
        self.exchange()

    def receive(self):
        self.addi(3, 0, 0xFF)
        self.addi(4, 0, READ_BACK)
        self.exchange()

    def send_address_byte(self):
        self.andi(3, 3, 0xFF)
        self.addi(4, 0, 0)
        self.exchange()

    def initialise(self):
        for register, mask, value in INIT_UPDATES:
            self.updspr(register, mask, value)
        for register, value in INIT_WRITES:
            self.wrspr(register, value)
        self.deselect()
        self.select()

    def receive_loop(self, name, at_end):
        """Fill the request's data; at_end() sets the flag when the counter reaches the end."""
        self.addi(20, 0, 0)
        self.label(name)
        at_end()
        self.go_if(name + ' end')
        self.receive()
        self.add(6, 16, 20)
        self.sb(6, DATA, 11)
        self.addi(20, 20, 1)
        self.go(name)
        self.label(name + ' end')

    def byte_routine(self):
        """r3 = value, r4 = direction -> r11 = received, r8 = error. Feeds the watchdog while waiting."""
        self.label('byte')
        self.mfspr(5, 0, CONTROL)
        self.const(2, 0xFFFFFFFF ^ READ_BACK)
        self.and_(5, 5, 2)
        self.or_(5, 5, 4)
        self.mtspr(0, 5, CONTROL)
        self.mtspr(0, 3, BYTE)
        self.addi(6, 0, 1)
        self.mtspr(0, 6, START)
        self.const(7, 0x00080000)
        self.label('poll')
        self.mfspr(2, 0, WATCHDOG)
        self.sfeqi(2, 0)
        self.go_if('no watchdog')
        self.const(2, 0x0005001D)
        self.mtspr(0, 2, WATCHDOG)
        self.label('no watchdog')
        self.mfspr(5, 0, STATE)
        self.andi(5, 5, 1)
        self.sfnei(5, 0)
        self.go_if('got')
        self.addi(7, 7, -1)
        self.sfeqi(7, 0)
        self.go_if('timeout')
        self.go('poll')
        self.label('got')
        self.mfspr(11, 0, BYTE)
        self.return_with(0)
        self.label('timeout')
        self.return_with(2)

    def return_with(self, error):
        self.addi(8, 0, error)
        self.jr(9)
        self.nop()
