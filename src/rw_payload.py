"""Helper that can change the storage chip, but only inside a window fixed when it is built.

Commands: 0 = set up and give the chip's ID, 1 = read, 2 = program up to 256 bytes, 3 = erase 4 KB.
Anything outside the window, across a page or not on a 4 KB edge is refused by the helper itself.
"""

from helper import DATA, MAGIC, STATUS, StorageHelper

__all__ = ['MAGIC', 'build']

READ_STATUS, ALLOW_WRITING, READ, PROGRAM, ERASE, IDENTIFY = 0x05, 0x06, 0x03, 0x02, 0x20, 0x9F
TRIES = 0x100000


class WritingHelper(StorageHelper):
    def __init__(self, base, window):
        super().__init__(base)
        self.window = window
        self.waits = 0

    def reject_if(self):
        self.go_if('refused')

    def read_status(self):
        self.select()
        self.send(READ_STATUS)
        self.receive()
        self.deselect()

    def wait_until_ready(self):
        self.waits += 1
        name = f'busy {self.waits}'
        self.const(14, TRIES)
        self.label(name)
        self.read_status()
        self.andi(5, 11, 1)
        self.sfeqi(5, 0)
        self.go_if(name + ' end')
        self.addi(14, 14, -1)
        self.sfeqi(14, 0)
        self.reject_if()
        self.go(name)
        self.label(name + ' end')

    def allow_writing(self):
        """Ask the chip to accept one change, and make sure it agreed."""
        self.select()
        self.send(ALLOW_WRITING)
        self.deselect()
        self.read_status()
        self.andi(5, 11, 2)
        self.sfeqi(5, 0)
        self.reject_if()

    def check_window(self):
        low, high = self.window
        self.const(7, low)
        self.sfgeu(18, 7)
        self.bnf('refused')
        self.nop()
        self.const(7, high)
        self.sfgeu(18, 7)
        self.reject_if()

    def send_with_address(self, command):
        self.send(command)
        for shift in (16, 8):
            self.srli(3, 18, shift)
            self.send_address_byte()
        self.ori(3, 18, 0)
        self.send_address_byte()

    def succeed(self):
        self.deselect()
        self.wait_until_ready()
        self.addi(8, 0, 0)
        self.go('done')

    def choose_command(self):
        self.begin()
        self.arguments()
        for number, label in enumerate(('identify', 'read', 'program', 'erase')):
            self.on_command(number, label)
        self.go('ret')

    def identify(self):
        self.label('identify')
        self.initialise()
        self.send(IDENTIFY)
        self.receive_loop('id', lambda: self.sfgeui(20, 3))
        self.deselect()
        self.go('done')

    def read(self):
        self.label('read')
        self.select()
        self.send_with_address(READ)
        self.receive_loop('data', lambda: self.sfgeu(20, 19))
        self.deselect()
        self.go('done')

    def erase(self):
        self.label('erase')
        self.check_window()
        self.andi(5, 18, 0xFFF)  # must start on a 4 KB edge
        self.sfnei(5, 0)
        self.reject_if()
        self.wait_until_ready()
        self.allow_writing()
        self.select()
        self.send_with_address(ERASE)
        self.succeed()

    def program(self):
        self.label('program')
        self.check_window()
        self.check_length()
        self.wait_until_ready()
        self.allow_writing()
        self.select()
        self.send_with_address(PROGRAM)
        self.addi(20, 0, 0)
        self.label('send')
        self.sfgeu(20, 19)
        self.go_if('sent')
        self.add(6, 16, 20)
        self.lbz(3, 6, DATA)
        self.send_address_byte()
        self.addi(20, 20, 1)
        self.go('send')
        self.label('sent')
        self.succeed()

    def check_length(self):
        self.sfeqi(19, 0)
        self.reject_if()
        self.sfgeui(19, 257)
        self.reject_if()
        self.andi(5, 18, 0xFF)  # must stay inside one 256-byte page
        self.add(5, 5, 19)
        self.sfgeui(5, 257)
        self.reject_if()

    def finish_up(self):
        self.label('refused')
        self.deselect()
        self.addi(8, 0, 1)
        self.go('done')
        self.label('done')
        self.deselect()
        self.sw(16, STATUS, 8)
        self.end()


def build(base=0x2000, window=(0x9000, 0xA000)):
    a = WritingHelper(base, window)
    a.choose_command()
    a.identify()
    a.read()
    a.erase()
    a.program()
    a.finish_up()
    a.byte_routine()
    return a.finish()
