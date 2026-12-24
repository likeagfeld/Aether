#!/usr/bin/env python3
"""The Beetle core's store and load watches (patches/burning-rangers/probe/beetle-watch.patch), read out by field for
twocon.py: which SH-2 touched which address, from which PC and PR.

A watch logs at most LOG_MAX records a field. Over a small range (a random-number state) every record is kept:
rows of [run, field, pc, pr, address, value, cpu, size], cpu 0 the master SH-2 and 1 the slave. Over a large range
(a game's work RAM) LO:HI:CHUNK watches one CHUNK of it a field, in turn, and keeps per long word only what a census
needs: how many stores each CPU made, one PC of each, and in how many runs both CPUs stored there."""

import ctypes
import struct

REC = 28                        # pc, pr, address, value, cpu, size, frame: 7 little-endian longs
LOG_MAX = 65536                 # the core's log; a field that fills it lost records


def decode(raw, run, field):
    """The core's records as rows [run, field, pc, pr, address, value, cpu, size]."""
    rows = []
    for i in range(len(raw) // REC):
        pc, pr, at, v, cpu, size, _ = struct.unpack_from("<7I", raw, i * REC)
        rows.append([run, field, "%08X" % pc, "%08X" % pr, "%08X" % at, "%X" % v, cpu, size])
    return rows


def by_cpu(rows):
    """{cpu: {(pc, pr): count}} of decoded rows: who touches the watched range, split by SH-2."""
    out = {}
    for row in rows:
        k = (row[2], row[3])
        d = out.setdefault(row[6], {})
        d[k] = d.get(k, 0) + 1
    return out


def core_fns(core, kind):
    """(count, bytes, set) of the core's write or read watch."""
    cnt, log, setf = {"write": ("watch_count", "watch_log", "watch_set"),
                      "read": ("watch_rcount", "watch_rlog", "watch_rset")}[kind]
    getattr(core, cnt).restype = ctypes.c_uint32
    getattr(core, log).restype = ctypes.c_void_p

    def take():
        n = getattr(core, cnt)()
        return ctypes.string_at(getattr(core, log)(), n * REC) if n else b""

    return take, lambda lo, hi: getattr(core, setf)(ctypes.c_uint32(lo), ctypes.c_uint32(hi))


class Watch:
    """One watch over a session. spec: LO:HI (every record kept) or LO:HI:CHUNK (a sweep, summed per long word).
    Call field(run, field, on) once a field, after the core ran it; result() is what goes to the json file."""

    def __init__(self, spec, take, set_range):
        p = [int(x, 16) for x in spec.split(":")]
        self.lo, self.hi, self.chunk = p[0], p[1], (p[2] if len(p) > 2 else 0)
        self.take, self.set_range = take, set_range
        self.rows, self.words, self.seen, self.full, self.at, self.cur = [], {}, {}, 0, self.lo, None

    def field(self, run, field, on):
        raw = self.take()
        if self.cur is not None:
            if len(raw) >= LOG_MAX * REC:
                self.full += 1
            if self.chunk:
                self.seen[self.cur] = self.seen.get(self.cur, 0) + 1
                for i in range(len(raw) // REC):
                    pc, _, at, _, cpu, _, _ = struct.unpack_from("<7I", raw, i * REC)
                    w = self.words.setdefault(at & ~3, [0, 0, None, None, -1, 0, 0])   # n0, n1, pc0, pc1, run, cpus, both
                    w[cpu & 1] += 1
                    if w[2 + (cpu & 1)] is None:
                        w[2 + (cpu & 1)] = pc
                    if w[4] != run:
                        w[4], w[5] = run, 0
                    if w[5] != 3:
                        w[5] |= 1 << (cpu & 1)
                        w[6] += w[5] == 3
            else:
                self.rows += decode(raw, run, field)
        if not on:
            self.cur = None
            self.set_range(0, 0)
        elif self.chunk:
            self.cur = self.at
            self.set_range(self.at, min(self.at + self.chunk, self.hi))
            self.at = self.at + self.chunk if self.at + self.chunk < self.hi else self.lo
        else:
            self.cur = self.lo
            self.set_range(self.lo, self.hi)

    def result(self):
        if not self.chunk:
            return self.rows
        both = [["%08X" % a, w[0], w[1], "%08X" % w[2], "%08X" % w[3], w[6]]
                for a, w in sorted(self.words.items()) if w[0] and w[1]]
        return dict(lo="%08X" % self.lo, hi="%08X" % self.hi, chunk=self.chunk, full_fields=self.full,
                    fields_per_chunk=[min(self.seen.values() or [0]), max(self.seen.values() or [0])],
                    chunks_seen=len(self.seen), words=len(self.words),
                    slave_words=sum(1 for w in self.words.values() if w[1]),
                    both=both)      # [address, master stores, slave stores, a master PC, a slave PC, runs with both]
