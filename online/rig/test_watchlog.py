#!/usr/bin/env python3
"""watchlog.py on the host, with a stand-in for the core's log.

  python3 -m unittest -v test_watchlog      (from online/rig)"""

import struct
import unittest

import watchlog as W


def rec(pc, at, cpu, v=0, pr=0x06001000, size=4):
    return struct.pack("<7I", pc, pr, at, v, cpu, size, 0)


class Core:
    """The watch as the core keeps it: records land only inside the range set, the log empties when it is set."""

    def __init__(self, stores):
        self.stores, self.lo, self.hi, self.log, self.sets = stores, 0, 0, b"", []

    def run_field(self):
        for r in self.stores:
            at = struct.unpack_from("<I", r, 8)[0]
            if self.lo <= at < self.hi and len(self.log) < W.LOG_MAX * W.REC:
                self.log += r

    def take(self):
        return self.log

    def set_range(self, lo, hi):
        self.lo, self.hi, self.log = lo, hi, b""
        self.sets.append((lo, hi))


class Rows(unittest.TestCase):
    def test_a_record_decodes_to_its_row(self):
        raw = rec(0x0604D3A6, 0x060FFF34, 1, 0x4E801A7F, 0x0602E14E)
        self.assertEqual(W.decode(raw, 646, 2200),
                         [[646, 2200, "0604D3A6", "0602E14E", "060FFF34", "4E801A7F", 1, 4]])
        self.assertEqual(W.decode(raw + raw[:27], 1, 2), W.decode(raw, 1, 2))      # a short tail is no record

    def test_rows_are_counted_per_cpu_and_caller(self):
        rows = W.decode(rec(0x10, 0x100, 0, pr=0xA) + rec(0x10, 0x100, 1, pr=0xB) + rec(0x10, 0x100, 1, pr=0xB), 0, 0)
        self.assertEqual(W.by_cpu(rows), {0: {("00000010", "0000000A"): 1}, 1: {("00000010", "0000000B"): 2}})


class Plain(unittest.TestCase):
    def test_every_record_of_the_fields_it_was_on_is_kept_with_its_run(self):
        c = Core([rec(0x20, 0x060FFF34, 0), rec(0x24, 0x060FFF34, 1), rec(0x28, 0x06000000, 1)])
        w = W.Watch("060FFF34:060FFF38", c.take, c.set_range)
        w.field(-1, 0, False)               # not armed: the range stays off
        c.run_field()
        w.field(0, 1, True)                 # on from here: nothing was logged yet
        c.run_field()
        w.field(1, 2, True)
        c.run_field()
        w.field(2, 3, False)                # the last field's records still count; then off
        c.run_field()
        w.field(3, 4, False)
        self.assertEqual([(r[0], r[1], r[6]) for r in w.result()], [(1, 2, 0), (1, 2, 1), (2, 3, 0), (2, 3, 1)])
        self.assertEqual(c.sets, [(0, 0), (0x060FFF34, 0x060FFF38), (0x060FFF34, 0x060FFF38), (0, 0), (0, 0)])


class Sweep(unittest.TestCase):
    def sweep(self, stores, fields, runs=None):
        c = Core(stores)
        w = W.Watch("06000000:06000030:10", c.take, c.set_range)
        for f in range(fields):
            w.field(runs[f] if runs else f, f, True)
            c.run_field()
        w.field(fields, fields, False)
        return w.result(), c

    def test_each_chunk_gets_its_turn(self):
        r, c = self.sweep([], 7)
        self.assertEqual(c.sets[:4], [(0x06000000, 0x06000010), (0x06000010, 0x06000020), (0x06000020, 0x06000030),
                                      (0x06000000, 0x06000010)])
        self.assertEqual((r["chunks_seen"], r["fields_per_chunk"]), (3, [2, 3]))
        self.assertEqual(r["both"], [])

    def test_a_word_both_cpus_store_is_listed_with_a_pc_of_each(self):
        stores = [rec(0x100, 0x06000004, 0), rec(0x200, 0x06000006, 1), rec(0x300, 0x06000014, 0),
                  rec(0x400, 0x06000028, 1)]
        r, _ = self.sweep(stores, 6)
        self.assertEqual(r["both"], [["06000004", 2, 2, "00000100", "00000200", 2]])
        self.assertEqual((r["words"], r["slave_words"]), (3, 2))

    def test_both_in_one_run_is_counted_apart_from_both_in_the_session(self):
        # the same run over two visits of the chunk counts once
        r, _ = self.sweep([rec(0x100, 0x06000004, 0), rec(0x200, 0x06000004, 1)], 6, runs=[5, 5, 5, 5, 5, 5])
        self.assertEqual(r["both"][0][5], 1)

    def test_a_full_log_is_reported(self):
        r, _ = self.sweep([rec(0x100, 0x06000004, 0)] * (W.LOG_MAX + 5), 3)
        self.assertEqual(r["full_fields"], 1)


if __name__ == "__main__":
    unittest.main()
