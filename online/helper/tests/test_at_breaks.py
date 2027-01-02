#!/usr/bin/env python3
"""At breaks: a raise waits for play to pause, and what is put off is what the consoles asked for, no more.
/usr/bin/python3 -m unittest -v test_at_breaks"""

import types
import unittest

import test_delay_live

sb = test_delay_live.sb


class PutOff(unittest.TestCase):
    def delays(self, made):
        """The delay after each of 20 runs on which both consoles waited, asking for 0.15 s; made: a raise comes at once."""
        s = test_delay_live.Session(6)
        d, r, out = s.ls.host_delay, s.ls.relay, []
        s.ls.src, s.ls.feed = None, types.SimpleNamespace(rate=60.0, fps=60.0)
        d.chosen = lambda: (sb.DM_ADAPTIVE if made else sb.DM_BREAKS, 0)
        for i in range(20):
            r.next = r.pnext = 10 + i
            d.links_of = {k: dict(queue=sb.LS_QUEUE2, need=9, ask=0.15, waits=i + 1, wait_run=r.next, held=None, held_from=0)
                          for k in (0, 1)}
            d.adapt()
            if made and r.repeat:
                r.shift, r.repeat, r.changed = r.shift + r.repeat, 0, r.next
            out.append(r.delay_now())
        return out, d._need(d.links_of[0])

    def test_waits_before_the_raise_is_made_ask_for_nothing_more(self):
        delays, ask = self.delays(made=False)
        self.assertEqual(delays, [ask] * 20)

    def test_waits_after_a_raise_was_made_do(self):
        delays, ask = self.delays(made=True)
        self.assertEqual(delays[0], ask)
        self.assertGreater(delays[-1], ask)


if __name__ == "__main__":
    unittest.main()
