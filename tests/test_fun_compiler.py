"""The small compiler: the same sums in Python and as machine code, at two addresses."""

import random

import pytest

from fun_compiler import Program
from openrisc import signed as s32
from simulator import MEMORY, Machine

SOURCE = """
SIZE = 3 * 7
total = word(5)
box = room(16)
memcpy = firmware(0x02067FF8)
def sums(a, b): return (a + b * 3 - (a ^ b)) // 7 + a % 13 + (b >> 3) + shr(b, 5) - (~a & 0xff) + SIZE
def pick(a, b):
    if a < b and not a == 5 or b > 100: return 1 if a > 0 else 2
    elif below(a, b): return 3
    return -4
def loop(n):
    s = 0
    for i in range(1, n):
        if i == 4: continue
        if i > 90: break
        s += i * i
    while s > 1000: s -= 7
    return s
def many(a, b):
    c = a + 1; d = b + 2; e = c + d; f = e + 3; g = f + 4; h = g * 2; i = h - a; j = i + b
    k = j ^ c; l = k + d
    return a + b * (sums(c, d) + e * sums(f, g)) + h + i + j + k + l + loop(l & 15)
def store(a):
    global total
    total = total + a
    put16(box + 2, a); put8(box + 5, a); put32(box + 8, total)
    memcpy(box + 12, box + 8, 4)
    return u16(box + 2) + s8(box + 5) + u32(box + 12) + (u8('xyz') == 120) + (a > 3 and a < 9)
def through(a): return call(sums, a, 9) + 1
"""


def python():
    # the same program run by Python itself; its own division rounds down, the camera's towards zero
    def div(a, b):
        return abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)

    M = 0xFFFFFFFF

    def w(v):
        return s32(v & M)

    def sums(a, b):
        return w(
            div(w(a + b * 3 - (a ^ b)), 7) + a - div(a, 13) * 13 + (b >> 3) + ((b & M) >> 5) - (~a & 255) + 21
        )

    def pick(a, b):
        return (1 if a > 0 else 2) if (a < b and a != 5) or b > 100 else 3 if a & M < b & M else -4

    def loop(n):
        s = sum(i * i for i in range(1, n) if i != 4 and i <= 90)
        while s > 1000:
            s -= 7
        return s

    def many(a, b):
        c, d = a + 1, b + 2
        e = c + d
        f, g = e + 3, e + 7
        h = g * 2
        i = h - a
        j = i + b
        k = j ^ c
        m = k + d
        return w(a + b * (sums(c, d) + e * sums(f, g)) + h + i + j + k + m + loop(m & 15))

    return {'sums': sums, 'pick': pick, 'many': many}, loop


@pytest.fixture(params=(0x02100040, 0x02155540))
def program(request, new):
    body, at = Program(SOURCE).build()
    camera, base = Machine(new), request.param
    camera.m[base - MEMORY : base - MEMORY + len(body)] = body
    return lambda name, *values: camera.call(base + at[name], *values)


def test_same_answers_as_python(program):
    two, loop = python()
    rng = random.Random(3)
    for name, f in two.items():
        for _ in range(60):
            most = rng.choice((9, 300, 10**6))
            a, b = rng.randint(-most, most), rng.randint(-most, most)
            assert s32(program(name, a, b)) == f(a, b), (name, a, b)
    for n in (0, 1, 5, 12, 200):
        assert program('loop', n) == loop(n), n


def test_memory_and_calls(program):
    assert program('store', 6) == 6 + 6 + 11 + 1 + 1
    assert s32(program('through', 50)) == python()[0]['sums'](50, 9) + 1
