"""Turns a small part of Python into the camera's machine code, so the card program can be short functions.

The result runs at any address. What a program may use:
  NAME = 5                            a number known in advance
  name = firmware(address, fixed=6)   one of the camera's own routines; values after `fixed` go on the stack
  name = word(0), name = room(20)     memory of our own: one number, or the address of some bytes
  def if while for..range() return break continue global, and sums on 32-bit whole numbers
  u8 s8 u16 s16 u32 (address), put8 put16 put32 (address, value), shr(a, n), call(address, ...)
  below(a, b)                         compares without sign
  'text' and the name of a function, of a room() or of data given to Program stand for its address
"""

import ast
import operator
import struct

from assembler import Asm

KEPT = (
    2,
    14,
    16,
    18,
    20,
    22,
    24,
    26,
    28,
)  # a routine must hand these back unchanged: our variables live here
HOME = 30  # address of our own data, in routines that need it
WORK = (13, 15, 17, 19, 21, 23, 25, 27)  # half-done sums
FIRST, RESULT = 3, 11
SUMS = {
    'Add': 0,
    'Sub': 2,
    'BitAnd': 3,
    'BitOr': 4,
    'BitXor': 5,
    'Mult': 0x306,
    'FloorDiv': 0x309,
    'LShift': 8,
    'RShift': 0x88,
}
TESTS = {'Eq': 0, 'NotEq': 1, 'Gt': 10, 'GtE': 11, 'Lt': 12, 'LtE': 13}
READS = {'u8': 0x23, 's8': 0x24, 'u16': 0x25, 's16': 0x26, 'u32': 0x21}
WRITES = {'put8': 0x36, 'put16': 0x37, 'put32': 0x35}
OTHER = {'shr': 0x48}
SIGNS = {ast.USub: operator.neg, ast.Invert: operator.invert}
EARLY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
}


def sum_of(a, d, x, y, kind):
    a.emit(0x38 << 26 | d << 21 | x << 16 | y << 11 | kind)


class Program:
    def __init__(self, source, data=(), numbers=()):
        self.consts, self.firmware, self.functions = dict(numbers), {}, {}
        self.data, self.places = bytearray(), {}
        for name, value in dict(data).items():
            self.keep(name, value)
        for node in ast.parse(source).body:
            self.top(node)
        self.words = {n for n, k in self.places.items() if k[1]}

    def keep(self, name, value, is_word=False):
        self.data += bytes(-len(self.data) % 4)
        self.places[name] = len(self.data), is_word
        self.data += value

    def top(self, node):
        if isinstance(node, ast.FunctionDef):
            self.functions[node.name] = node
        elif isinstance(node, ast.Assign):
            self.define_all(node.targets[0], node.value)
        else:
            assert isinstance(node, (ast.Expr, ast.ImportFrom)), ast.dump(node)

    def define_all(self, target, value):
        if isinstance(target, ast.Tuple):
            for t, v in zip(target.elts, value.elts, strict=True):
                self.define(t.id, v)
        else:
            self.define(target.id, value)

    def define(self, name, value):
        maker = value.func.id if isinstance(value, ast.Call) else None
        given = [self.known(a) for a in value.args] if maker else []
        if maker == 'firmware':
            fixed = [self.known(k.value) for k in value.keywords]
            self.firmware[name] = given[0], (fixed or [6])[0]
        elif maker == 'word':
            self.keep(name, struct.pack('<I', (given or [0])[0] & 0xFFFFFFFF), True)
        elif maker == 'room':
            self.keep(name, bytes(given[0]))
        else:
            self.consts[name] = self.known(value)
            assert self.consts[name] is not None, name

    def known(self, node):
        """The value of a sum of numbers known in advance, or None."""
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, int) else None
        if isinstance(node, ast.Name):
            return self.consts.get(node.id)
        if isinstance(node, ast.UnaryOp) and type(node.op) in SIGNS:
            x = self.known(node.operand)
            return None if x is None else SIGNS[type(node.op)](x)
        if isinstance(node, ast.BinOp):
            x, y = self.known(node.left), self.known(node.right)
            return None if x is None or y is None else EARLY[type(node.op)](x, y)
        return None

    def text(self, value):
        name = 'text ' + value
        if name not in self.places:
            self.keep(name, value.encode() + b'\0')
        return name

    def build(self, first=None):
        """The machine code, then the data, and where each function starts. `first` comes first."""
        a = Asm(0)
        a.homes, a.adds = [], []
        for name, node in sorted(self.functions.items(), key=lambda f: f[0] != first):
            a.label(name)
            Function(self, a, node).make()
        home = 4 * len(a.w)
        for at in a.homes:  # the distance from an instruction to our data
            a.w[at] |= home - 4 * at >> 16
            a.w[at + 1] |= home - 4 * at & 0xFFFF
        a.labels['home'] = home
        for index, name in a.adds:
            a.w[index] |= a.labels[name] - home & 0xFFFF
        body = a.finish() + bytes(self.data)
        return body + bytes(-len(body) % 4), {k: v for k, v in a.labels.items() if k in self.functions}


class Function:
    def __init__(self, program, a, node):
        self.p, self.a, self.node = program, a, node
        self.args = [x.arg for x in node.args.args]
        self.shared = {n for s in ast.walk(node) if isinstance(s, ast.Global) for n in s.names}
        self.loops, self.count = [], 0
        self.places = self.choose()
        self.needs_home = self.uses_home()
        self.calls = any(
            isinstance(n, ast.Call) and n.func.id not in {*READS, *WRITES, *OTHER, 'below'}
            for n in ast.walk(node)
        )

    def choose(self):
        """Give the most used variables a register, and the others a place on the stack."""
        uses = dict.fromkeys(self.args, 1)

        def look(node, weight):
            ours = isinstance(node, ast.Name) and self.local(node.id)
            if ours and (isinstance(node.ctx, ast.Store) or node.id in uses):
                uses[node.id] = uses.get(node.id, 0) + weight
            inside = weight * 8 if isinstance(node, (ast.While, ast.For)) else weight
            for child in ast.iter_child_nodes(node):
                look(child, inside)

        look(self.node, 1)
        order = sorted(uses, key=uses.get, reverse=True)
        self.outer = self.stack_values()
        self.spill = 4 * self.outer
        self.slots = {n: self.spill + 4 * (len(WORK) + i) for i, n in enumerate(order[len(KEPT) :])}
        return dict(zip(order, KEPT, strict=False))

    def local(self, name):
        p = self.p
        return name not in self.shared and not (
            name in p.consts or name in p.firmware or name in p.functions or name in p.places
        )

    def stack_values(self):
        most = 0
        for n in ast.walk(self.node):
            if isinstance(n, ast.Call) and n.func.id in self.p.firmware:
                most = max(most, len(n.args) - self.p.firmware[n.func.id][1])
        return most

    def uses_home(self):
        for n in ast.walk(self.node):
            if (
                isinstance(n, ast.Name)
                and (n.id in self.p.places or n.id in self.p.functions)
                and not self.called(n)
            ):
                return True
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                return True
        return False

    def called(self, name):
        return any(isinstance(n, ast.Call) and n.func is name for n in ast.walk(self.node))

    # ---- one routine
    def make(self):
        a, used = self.a, list(self.places.values())
        saved = [*([9] if self.calls or self.needs_home else []), *used, *([HOME] if self.needs_home else [])]
        self.saved = saved
        self.frame = self.spill + 4 * (len(WORK) + len(self.slots) + len(saved))
        for i, r in enumerate(saved):
            a.sw(1, -4 - 4 * i, r)
        a.addi(1, 1, -self.frame)
        if self.needs_home:
            self.find_home()
        assert len(self.args) <= 6, self.node.name
        for i, name in enumerate(self.args):
            self.store(name, FIRST + i)
        self.body(self.node.body)
        a.label(self.tag('end'))
        a.addi(1, 1, self.frame)
        for i, r in enumerate(saved):
            a.lwz(r, 1, -4 - 4 * i)
        a.jr(9)

    def find_home(self):
        """A call to the next instruction tells where we are."""
        a = self.a
        a.emit(1 << 26 | 1)
        a.homes.append(len(a.w))
        a.movhi(HOME, 0)
        a.ori(HOME, HOME, 0)
        a.add(HOME, HOME, 9)

    def tag(self, name):
        return f'{self.node.name} {name}'

    def fresh(self, name):
        self.count += 1
        return self.tag(f'{name} {self.count}')

    def store(self, name, reg):
        if name in self.places:
            if self.places[name] != reg:
                self.a.ori(self.places[name], reg, 0)
        elif name in self.slots:
            self.a.sw(1, self.slots[name], reg)
        else:
            assert name in self.p.words, f'{self.node.name}: cannot set {name}'
            self.a.sw(*self.near(name), reg)

    def near(self, name):
        at = self.p.places[name][0]
        assert at < 0x8000, f'{name} is too far'
        return HOME, at

    # ---- statements
    def body(self, statements):
        for s in statements:
            getattr(self, 'do_' + type(s).__name__)(s)

    def do_Global(self, s):
        pass

    def do_Pass(self, s):
        pass

    def do_Expr(self, s):
        if not isinstance(s.value, ast.Constant):
            self.value(s.value, 0)

    def do_Assign(self, s):
        name = s.targets[0].id
        self.store(name, self.value(s.value, 0, self.places.get(name)))

    def do_AugAssign(self, s):
        name = s.target.id
        sum_ = ast.BinOp(ast.Name(name, ast.Load()), s.op, s.value)
        self.store(name, self.value(sum_, 0, self.places.get(name)))

    def do_Return(self, s):
        if s.value is not None:
            r = self.value(s.value, 0, RESULT)
            if r != RESULT:
                self.a.ori(RESULT, r, 0)
        self.a.j(self.tag('end'))

    def do_If(self, s):
        other, end = self.fresh('else'), self.fresh('after')
        self.test(s.test, other, False)
        self.body(s.body)
        if s.orelse:
            self.a.j(end)
        self.a.label(other)
        self.body(s.orelse)
        self.a.label(end)

    def do_While(self, s):
        again, end = self.fresh('again'), self.fresh('done')
        self.a.label(again)
        self.test(s.test, end, False)
        self.loops.append((again, end))
        self.body(s.body)
        self.loops.pop()
        self.a.j(again)
        self.a.label(end)

    def do_For(self, s):
        """for i in range(first, last): `last` is worked out again on every round."""
        name, given = s.target.id, s.iter.args
        first, last = (ast.Constant(0), given[0]) if len(given) == 1 else given
        top, again, end = self.fresh('top'), self.fresh('next'), self.fresh('done')
        self.store(name, self.value(first, 0, self.places.get(name)))
        self.a.label(top)
        self.test(ast.Compare(ast.Name(name, ast.Load()), [ast.Lt()], [last]), end, False)
        self.loops.append((again, end))
        self.body(s.body)
        self.loops.pop()
        self.a.label(again)
        self.do_AugAssign(ast.AugAssign(ast.Name(name, ast.Store()), ast.Add(), ast.Constant(1)))
        self.a.j(top)
        self.a.label(end)

    def do_Break(self, s):
        self.a.j(self.loops[-1][1])

    def do_Continue(self, s):
        self.a.j(self.loops[-1][0])

    # ---- yes or no
    def test(self, node, to, when, depth=0):
        """Go to `to` if the answer is `when`; otherwise carry on."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self.test(node.operand, to, not when, depth)
        if isinstance(node, ast.BoolOp):
            return self.test_many(node, to, when, depth)
        known = self.p.known(node)
        if known is not None:
            return self.a.j(to) if bool(known) == when else None
        self.flag(node, depth)
        (self.a.bf if when else self.a.bnf)(to)
        return None

    def test_many(self, node, to, when, depth):
        stops = isinstance(node.op, ast.Or)  # the answer that settles it at once
        if when == stops:
            for v in node.values:
                self.test(v, to, when, depth)
            return
        out = self.fresh('settled')
        for v in node.values[:-1]:
            self.test(v, out, stops, depth)
        self.test(node.values[-1], to, when, depth)
        self.a.label(out)

    def flag(self, node, depth):
        a = self.a
        if isinstance(node, ast.Compare):
            assert len(node.ops) == 1
            kind, left, right = TESTS[type(node.ops[0]).__name__], node.left, node.comparators[0]
        elif isinstance(node, ast.Call) and node.func.id == 'below':
            kind, (left, right) = 4, node.args
        else:
            kind, left, right = 1, node, ast.Constant(0)
        x = self.value(left, depth)
        k = self.p.known(right)
        if k is not None and -0x8000 <= k < 0x8000 and kind != 4:
            a.emit(0x2F << 26 | kind << 21 | x << 16 | k & 0xFFFF)
        else:
            y = self.value(right, depth + (x == WORK[depth]))
            a.emit(0x39 << 26 | kind << 21 | x << 16 | y << 11)

    # ---- sums: each returns the register that holds the value
    def value(self, node, depth, want=None):
        to = WORK[depth] if want is None else want
        k = self.p.known(node)
        if k is not None:
            return self.number(k & 0xFFFFFFFF, to)
        return getattr(self, 'get_' + type(node).__name__)(node, depth, to)

    def number(self, k, to):
        if k == 0:
            return 0
        if k < 0x8000 or k >= 0xFFFF8000:
            self.a.addi(to, 0, k)
        else:
            self.a.const(to, k)
        return to

    def get_Constant(self, node, depth, to):
        return self.address(self.p.text(node.value), to)

    def address(self, name, to):
        if name in self.p.functions:
            self.a.adds.append((len(self.a.w), name))
            self.a.addi(to, HOME, 0)
        else:
            at = self.p.places[name][0]
            if at < 0x8000:
                self.a.addi(to, HOME, at)
            else:
                self.a.const(to, at)
                self.a.add(to, to, HOME)
        return to

    def get_Name(self, node, depth, to):
        name = node.id
        if name in self.places:
            return self.places[name]
        if name in self.slots:
            self.a.lwz(to, 1, self.slots[name])
        elif name in self.p.words:
            self.a.lwz(to, *self.near(name))
        else:
            assert name in self.p.places or name in self.p.functions, f'{self.node.name}: unknown {name}'
            self.address(name, to)
        return to

    def get_UnaryOp(self, node, depth, to):
        if isinstance(node.op, ast.Not):
            return self.yes_no(node, depth, to)
        x = self.value(node.operand, depth)
        if isinstance(node.op, ast.USub):
            self.a.sub(to, 0, x)
        else:
            self.a.emit(0x2B << 26 | to << 21 | x << 16 | 0xFFFF)
        return to

    def yes_no(self, node, depth, to):
        """1 or 0. The register is set last, because the question may use it."""
        no, end = self.fresh('no'), self.fresh('known')
        self.test(node, no, False, depth)
        self.a.addi(to, 0, 1)
        self.a.j(end)
        self.a.label(no)
        self.a.addi(to, 0, 0)
        self.a.label(end)
        return to

    get_Compare = get_BoolOp = yes_no

    def get_BinOp(self, node, depth, to):
        op, k = type(node.op).__name__, self.p.known(node.right)
        if op == 'Mod':
            return self.rest(node, depth, to)
        x = self.value(node.left, depth)
        if k is not None and self.with_number(op, x, k, to):
            return to
        y = self.value(node.right, depth + (x == WORK[depth]))
        sum_of(self.a, to, x, y, SUMS[op])
        return to

    def with_number(self, op, x, k, to):
        a = self.a
        if op == 'Sub':
            op, k = 'Add', -k
        if op == 'Add' and -0x8000 <= k < 0x8000:
            a.addi(to, x, k)
        elif op == 'BitAnd' and 0 <= k < 0x10000:
            a.andi(to, x, k)
        elif op == 'BitOr' and 0 <= k < 0x10000:
            a.ori(to, x, k)
        elif op == 'LShift' or (op == 'Mult' and k > 0 and k & k - 1 == 0):
            a.slli(to, x, k if op == 'LShift' else k.bit_length() - 1)
        elif op == 'RShift':
            a.emit(0x2E << 26 | to << 21 | x << 16 | 2 << 6 | k)
        else:
            return False
        return True

    def rest(self, node, depth, to):
        x = self.value(node.left, depth)
        next_ = depth + (x == WORK[depth])
        y = self.value(node.right, next_)
        spare = WORK[next_ + (y == WORK[next_])]
        sum_of(self.a, spare, x, y, SUMS['FloorDiv'])
        self.a.mul(spare, spare, y)
        self.a.sub(to, x, spare)
        return to

    def get_IfExp(self, node, depth, to):
        other, end, slot = self.fresh('other'), self.fresh('chosen'), WORK[depth]
        self.test(node.test, other, False, depth)
        for part, label in ((node.body, other), (node.orelse, end)):
            r = self.value(part, depth, slot)
            if r != slot:
                self.a.ori(slot, r, 0)
            if label == other:
                self.a.j(end)
            self.a.label(label)
        return slot

    def get_Call(self, node, depth, to):
        name, given = node.func.id, node.args
        if name in READS:
            base, off = self.split(given[0], depth)
            self.a.emit(READS[name] << 26 | to << 21 | base << 16 | off & 0xFFFF)
            return to
        if name in WRITES:
            return self.write(name, given, depth)
        if name in OTHER:
            return self.shift(given, depth, to)
        if name == 'below':
            return self.yes_no(node, depth, to)
        return self.run(name, given, depth, to)

    def shift(self, given, depth, to):
        x, k = self.value(given[0], depth), self.p.known(given[1])
        if k is not None:
            self.a.srli(to, x, k)
        else:
            sum_of(self.a, to, x, self.value(given[1], depth + (x == WORK[depth])), OTHER['shr'])
        return to

    def split(self, node, depth):
        """An address as a register and a small distance."""
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            k = self.p.known(node.right)
            if k is not None and -0x8000 <= k < 0x8000:
                return self.value(node.left, depth), k
        return self.value(node, depth), 0

    def write(self, name, given, depth):
        base, off = self.split(given[0], depth)
        v = self.value(given[1], depth + (base == WORK[depth]))
        self.a.emit(WRITES[name] << 26 | (off >> 11 & 31) << 21 | base << 16 | v << 11 | off & 0x7FF)
        return 0

    def run(self, name, given, depth, to):
        a, p = self.a, self.p
        start = depth
        fixed = p.firmware[name][1] if name in p.firmware else 6
        if name in p.functions:
            assert len(given) == len(p.functions[name].args.args), (
                f'{self.node.name}: {name} takes other values'
            )
        held = []
        for g in given:
            r = self.value(g, depth)
            held.append(r)
            depth += r == WORK[depth]
        for i in range(start):  # half-done sums must survive the call
            a.sw(1, self.spill + 4 * i, WORK[i])
        to_call = held.pop(0) if name == 'call' else None
        for i, r in enumerate(held[fixed:]):
            a.sw(1, 4 * i, r)
        for i, r in enumerate(held[:fixed]):
            a.ori(FIRST + i, r, 0)
        if name in p.functions:
            a.jall(name)
        else:
            if to_call is None:
                assert name in p.firmware, f'{self.node.name}: unknown {name}'
                to_call = 12
                a.const(12, p.firmware[name][0])
            a.emit(0x12 << 26 | to_call << 11)
        for i in range(start):
            a.lwz(WORK[i], 1, self.spill + 4 * i)
        if to != RESULT:
            a.ori(to, RESULT, 0)
        return to
