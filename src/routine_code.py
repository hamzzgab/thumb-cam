"""What the added screen routines have in common: saving registers, and calling each other by name."""

from assembler import Asm
from smooth_letters import LABEL_LEFT, LABEL_RIGHT, LEFT, LOW, RIGHT, layout, ramps

RAMPS = ('white', 'grey', 'yellow', 'dark', 'red', 'ink')
MORE_RAMPS = ('glass', 'gold', 'field')  # after version 9, in a table of their own
CORNERS = {'row': (LEFT, RIGHT), 'label': (LABEL_LEFT, LABEL_RIGHT)}
ANYWHERE = 0x02004000  # stands for addresses that are not known yet


def shared_data():
    """The ramps, 4 bytes each, then the corner letters, each with an end mark."""
    places = ramps()[1]
    out = b''.join(bytes((*places[name], 0)) for name in RAMPS)
    return out + b''.join(bytes((ord(left), 0, ord(right), 0)) for left, right in CORNERS.values())


def more_shared_data():
    places = ramps()[1]
    return b''.join(bytes((*places[name], 0)) for name in MORE_RAMPS)


class Routine(Asm):
    """One routine. `at` says where the others are, as far as that is known."""

    def __init__(self, name, at):
        super().__init__(at.get(name, ANYWHERE))
        self.at = at

    def begin(self, room, *keep):
        """Save these registers and the return place, and keep `room` bytes on the stack."""
        self.room, self.keep = room + 8 + 4 * len(keep), keep
        self.sw(1, -4, 9)
        self.sw(1, -8, 1)
        for i, register in enumerate(keep):
            self.sw(1, -12 - 4 * i, register)
        self.addi(1, 1, -self.room)

    def end(self):
        self.addi(1, 1, self.room)
        self.lwz(9, 1, -4)
        for i, register in enumerate(self.keep):
            self.lwz(register, 1, -12 - 4 * i)
        self.jr(9)

    def leave_to(self, target):
        """Undo begin() and continue in another routine, which then returns for us."""
        self.addi(1, 1, self.room)
        self.lwz(9, 1, -4)
        for i, register in enumerate(self.keep):
            self.lwz(register, 1, -12 - 4 * i)
        self.go(target)

    def move(self, d, a):
        self.ori(d, a, 0)

    def take(self, *registers):
        """Move the arguments, which come in r3 and up, to these registers."""
        for given, register in enumerate(registers, 3):
            self.move(register, given)

    def const(self, d, v):
        """Always two instructions, so sizes do not depend on addresses."""
        self.movhi(d, v >> 16)
        self.ori(d, d, v & 0xFFFF)

    def address(self, name):
        return self.at.get(name, self.base)

    def our(self, name):
        """Call one of our routines."""
        self.jal(self.address(name))

    def go_on_in(self, name):
        """Continue in one of our routines, which then returns for us."""
        self.go(self.address(name))

    def letters(self, d, kind):
        self.const(d, LOW + layout().tables[kind])

    def ramp(self, d, name):
        table, names = ('ramps', RAMPS) if name in RAMPS else ('more_ramps', MORE_RAMPS)
        self.const(d, self.address(table) + 4 * names.index(name))

    def corners(self, d, kind):
        self.const(d, self.address('ramps') + 4 * len(RAMPS) + 4 * list(CORNERS).index(kind))
