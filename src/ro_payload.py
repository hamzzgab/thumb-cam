"""Read-only helper for the storage chip. Commands: 0 = set up and give the chip's ID, 1 = read.

It has no erase or program command at all, so no request can change the storage.
"""

from helper import MAGIC, STATUS, StorageHelper

__all__ = ['MAGIC', 'build']


def build(base=0x2000):
    a = StorageHelper(base)
    a.begin()
    a.arguments()
    a.on_command(0, 'identify')
    a.on_command(1, 'read')
    a.go('ret')

    a.label('identify')
    a.initialise()
    a.send(0x9F)
    a.receive_loop('id', lambda: a.sfgeui(20, 3))
    a.go('done')

    a.label('read')
    a.select()
    a.send(0x03)
    for shift in (16, 8, 0):
        a.srli(3, 18, shift)
        a.send_address_byte()
    a.receive_loop('data', lambda: a.sfgeu(20, 19))
    a.go('done')

    a.label('done')
    a.deselect()
    a.sw(16, STATUS, 8)
    a.end()
    a.byte_routine()
    return a.finish()
