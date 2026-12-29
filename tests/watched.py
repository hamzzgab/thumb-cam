"""A simulated camera that also notes how deep the stack gets and stops on writes to unexpected places."""

import new_look
from openrisc import Stuck
from simulator import FB, NEXT, SETTINGS, STACK, Camera, H, W

DEEPEST = STACK - 0x4000
COUNT, CHOSEN = 352, 356  # places inside a list


class Watched(Camera):
    def __init__(self, image, **options):
        self.low = STACK
        start = new_look.addresses()['read']
        self.reader = range(start, start + len(new_look.assemble({})['read']))
        super().__init__(image, **options)

    def store(self, address, value, size):
        """A write by the camera's program."""
        if FB + W * H <= address < DEEPEST:
            raise Stuck(f'write past the screen {address:x}')
        if DEEPEST <= address < STACK:
            self.low = min(self.low, address)
        super().store(address, value, size)

    def flash(self, c, r):
        if r[9] in self.reader:
            assert 0 < r[5] <= 15, 'read too long for a small buffer'
        assert r[5] < 0x20000
        Camera.flash(c, r)

    @property
    def stack_used(self):
        return STACK - self.low

    # The list in front

    def list(self):
        return (self.item(0) or self.item(1) or self.item(2))['at']

    def row(self):
        return self.get(self.list() + CHOSEN, 4)

    def rows(self):
        return self.get(self.list() + COUNT, 4)

    def press_all(self, *buttons):
        for button in buttons:
            self.press(button)
        return self


def settings(image, row=0, **options):
    """The settings list, with this row chosen."""
    camera = Watched(image, **options).start('photo').open('settings', SETTINGS)
    return camera.press_all(*[NEXT] * row)
