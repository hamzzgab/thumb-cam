#!/usr/bin/env python3
"""Show the screen light at several levels, switched as fast as the firmware would do it. Writes nothing.

The test runs in the camera's temporary memory. Turning the camera off and on clears it.
"""

import os
import struct
import sys
import time

import backup as B
import light_payload as L

SPEED = 250  # times a second the light goes on
SECONDS = 5  # for each level
STEPS = (  # how much of the time the light is on, and how late each switch may be, in thousandths of a second
    (100, 0),
    (50, 0),
    (30, 0),
    (15, 0),
    (8, 0),
    (15, 0.05),
    (100, 0),
)
SAMPLE = 4_000_000  # ticks to let pass when measuring the clock
SLOWEST, FASTEST = 500_000, 200_000_000  # what the clock may reasonably do


def ask(bot, command, first=0, second=0, *data):
    head = struct.pack('<7I', L.MAGIC, 1, command, first, second, 1, 0)
    status = B.run_helper(bot, head + struct.pack('<2I', *(*data, 0, 0)[:2]), timeout=15000)
    if status:
        raise RuntimeError(f'the light helper did not answer (status {status})')


def seconds_for(bot, now, *request):
    began = now()
    ask(bot, *request)
    return now() - began


def clock_rate(bot, now):
    """Ticks a second of the camera's timer, timed by the Mac. The time to ask is taken off."""
    asking = min(seconds_for(bot, now, L.COUNT, 0) for _ in range(5))
    rate = SAMPLE / max(seconds_for(bot, now, L.COUNT, SAMPLE) - asking, 1e-9)
    if not SLOWEST < rate < FASTEST:
        raise RuntimeError(f'the timer runs at an unlikely speed ({rate:.0f} ticks a second)')
    return rate


def mask_for(late, rate):
    """The largest number of ticks, one less than a power of two, that is not later than this."""
    return (1 << int(late / 1000 * rate).bit_length() >> 1) - 1 if late else 0


def show(bot, step, rate, now):
    """Hold one level. It goes in pieces of about a second, so the camera keeps answering the Mac."""
    lit, late = step
    if lit == 100:
        ask(bot, L.STEADY, 0)
        for _ in range(SECONDS):
            ask(bot, L.COUNT, round(rate))
        return 'steady'
    turn = round(rate / SPEED)
    on = round(turn * lit / 100)
    piece = L.SWITCH, on, turn - on, SPEED, mask_for(late, rate)
    took = sum(seconds_for(bot, now, *piece) for _ in range(SECONDS))
    return f'{SPEED * SECONDS / took:.0f} times a second'


def run(bot, now=time.perf_counter):
    B.load_helper(bot, L.build())
    ask(bot, L.STEADY, 0)
    rate = clock_rate(bot, now)
    print(f'Timer: {rate / 1e6:.2f} million ticks a second.')
    print('Watch the screen. It may be white or striped; only brightness and flicker matter.')
    print('A tiny blink once a second belongs to this test, not to the real thing.\n')
    for number, step in enumerate(STEPS, 1):
        rough = ', switched a little unevenly' if step[1] else ''
        print(f'STEP {number}: light on {step[0]}% of the time{rough}', flush=True)
        print(f'   {show(bot, step, rate, now)}', flush=True)
    ask(bot, L.STEADY, 0)


def main():
    if os.geteuid():
        sys.exit('Run this with sudo.')
    B.unmount()
    bot = B.enter_loader()
    run(bot)
    bot.release()
    print('\nTEST DONE. Nothing was written. Unplug the camera, then turn it off and on.')


if __name__ == '__main__':
    try:
        main()
    except (B.USBError, RuntimeError) as e:
        sys.exit(f'\nStopped: {e}\nNothing was written. Turn the camera off and on, and report this text.')
