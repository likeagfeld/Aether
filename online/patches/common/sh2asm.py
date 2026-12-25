"""A small SH-2 assembler for the few routines a mk script writes into a game's program: assemble(address, source).

One instruction a line, `label:` before it, `;` comments. `mov.l =value,rN` takes a long from the pool that `.pool` or the end
writes; a value is a number or a label. Only the instructions these routines use."""

import re

TWO = {"cmp/eq": 0x3000, "cmp/hs": 0x3002, "cmp/ge": 0x3003, "cmp/hi": 0x3006, "cmp/gt": 0x3007, "sub": 0x3008, "add": 0x300C,
       "tst": 0x2008, "and": 0x2009, "xor": 0x200A, "or": 0x200B, "mov": 0x6003, "extu.b": 0x600C, "extu.w": 0x600D,
       "exts.w": 0x600F}
ONE = {"shll": 0x4000, "shlr": 0x4001, "dt": 0x4010, "cmp/pz": 0x4011, "cmp/pl": 0x4015, "shll2": 0x4008, "shll8": 0x4018,
       "shll16": 0x4028}
NONE = {"rts": 0x000B, "nop": 0x0009}
BRANCH = {"bra": (0xA000, 12), "bsr": (0xB000, 12), "bt": (0x8900, 8), "bf": (0x8B00, 8), "bt/s": (0x8D00, 8), "bf/s": (0x8F00, 8)}
SIZE = {"mov.b": 0, "mov.w": 1, "mov.l": 2}


def reg(s):
    if not re.fullmatch(r"r(\d|1[0-5])", s):
        raise ValueError(s)
    return int(s[1:])


def fit(v, bits, signed=True):
    lo, hi = (-(1 << bits - 1), 1 << bits - 1) if signed else (0, 1 << bits)
    if not lo <= v < hi:
        raise ValueError("%d does not fit" % v)
    return v & (1 << bits) - 1


def move(size, a, b):
    """mov.b/w/l with one register and one place in memory."""
    load = not re.fullmatch(r"r\d+", a)
    m, r = (a, reg(b)) if load else (b, reg(a))
    if re.fullmatch(r"@r\d+", m):
        return 0x6000 + size | r << 8 | reg(m[1:]) << 4 if load else 0x2000 + size | reg(m[1:]) << 8 | r << 4
    if load and re.fullmatch(r"@r\d+\+", m):
        return 0x6004 + size | r << 8 | reg(m[1:-1]) << 4
    if not load and m.startswith("@-"):
        return 0x2004 + size | reg(m[2:]) << 8 | r << 4
    off, base = re.fullmatch(r"@\((\w+),(\w+)\)", m).groups()
    if off == "r0":
        return 0x000C + size | r << 8 | reg(base) << 4 if load else 0x0004 + size | reg(base) << 8 | r << 4
    d = int(off, 0) >> size
    if d << size != int(off, 0):
        raise ValueError(m)
    if base == "gbr" and not r:
        return (0xC400 if load else 0xC000) + (size << 8) | fit(d, 8, False)
    if size == 2:
        return (0x5000 | r << 8 | reg(base) << 4 if load else 0x1000 | reg(base) << 8 | r << 4) | fit(d, 4, False)
    if r:
        raise ValueError(m)
    return (0x8400 if load else 0x8000) + (size << 8) | reg(base) << 4 | fit(d, 4, False)


def word(op, a, pc, at):
    """The instruction; at(value): a number, a label's address, or a =value's place in its pool."""
    if op in NONE:
        return NONE[op]
    if op in BRANCH:
        base, bits = BRANCH[op]
        return base | fit((at(a[0]) - pc - 4) // 2, bits)
    if op in ("jsr", "jmp"):
        return (0x400B if op == "jsr" else 0x402B) | reg(a[0][1:]) << 8
    if op == "sts.l":
        return 0x4022 | reg(a[1][2:]) << 8
    if op == "lds.l":
        return 0x4026 | reg(a[0][1:-1]) << 8
    if a[0][0] == "#" and op in ("mov", "add"):
        return (0xE000 if op == "mov" else 0x7000) | reg(a[1]) << 8 | fit(int(a[0][1:], 0), 8)
    if a[0][0] == "#" and op == "tst" and a[1] == "r0":
        return 0xC800 | fit(int(a[0][1:], 0), 8, False)
    if a[0][0] == "=":
        return 0xD000 | reg(a[1]) << 8 | fit((at(a[0]) - (pc & ~3) - 4) // 4, 8, False)
    if op in SIZE:
        return move(SIZE[op], *a)
    return TWO[op] | reg(a[1]) << 8 | reg(a[0]) << 4 if op in TWO else ONE[op] | reg(a[0]) << 8


def assemble(address, source):
    """(the bytes, {label: address})."""
    lines = []
    for line in source.split("\n") + [".pool"]:
        line = line.split(";")[0].strip()
        while re.match(r"\w+:", line):
            label, line = line.split(":", 1)
            lines.append((label, None))
            line = line.strip()
        if line:
            op, _, rest = line.partition(" ")
            lines.append((op, re.split(r",(?![^(]*\))", rest.replace(" ", "")) if rest else []))
    labels = {}
    for last in (False, True):                          # first the addresses, then the words
        def at(v):
            return labels.get(v, address) if not last else labels[v] if v in labels else int(v, 0)
        pc, out, pool, n = address, bytearray(), [], 0
        for op, a in lines:
            if a is None:
                labels[op] = pc
                continue
            if op == ".pool":
                out += b"\0\x09" if pool and pc & 2 else b""
                for v in pool:
                    labels["=%d %s" % (n, v)] = address + len(out)
                    out += (at(v) & 0xFFFFFFFF).to_bytes(4, "big")
                pool, n = [], n + 1
            else:
                if a and a[0][0] == "=":
                    if a[0][1:] not in pool:
                        pool.append(a[0][1:])
                    a = ["=%d %s" % (n, a[0][1:]), a[1]]
                out += (word(op, a, pc, at) if last else 0).to_bytes(2, "big")
            pc = address + len(out)
    return bytes(out), {k: v for k, v in labels.items() if k[0] != "="}
