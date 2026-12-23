"""quiet.py: the session's quiet-window check, on scripted counters."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import quiet    # noqa: E402

GB = 1 << 30


class Box:
    """A machine: each sample of `secs` is `cpu` percent busy with `free` GB free, from the lists in turn."""

    def __init__(self, cpu, free):
        self.cpu, self.free_gb, self.i, self.idle, self.total, self.t, self.said = cpu, free, 0, 0, 0, 0.0, []

    def now(self):
        return min(self.i, len(self.cpu) - 1)

    def times(self):
        return self.idle, self.total

    def free(self):
        return int(self.free_gb[min(self.i, len(self.free_gb) - 1)] * GB)

    def sleep(self, secs):
        ticks = int(secs * 1000)
        self.total += ticks
        self.idle += int(ticks * (100 - self.cpu[self.now()]) / 100.0)
        self.t += secs
        self.i += 1

    def check(self, **kw):
        return quiet.check(times=self.times, free=self.free, sleep=self.sleep, clock=lambda: self.t,
                           say=self.said.append, **kw)


class Quiet(unittest.TestCase):
    def test_an_idle_pc_is_quiet_and_the_line_has_the_numbers(self):
        b = Box([8], [11.5])
        self.assertTrue(b.check())
        self.assertEqual(b.said, ["quiet: CPU 8 % (limit 25 %), 11.5 GB free (at least 6 GB)"])

    def test_todays_pc_is_refused_for_both_reasons(self):
        b = Box([100], [1.3])
        self.assertFalse(b.check())
        self.assertEqual(b.said, ["NOT QUIET: CPU 100 % is above 25 %; 1.3 GB free is under 6 GB"])

    def test_each_limit_refuses_alone_and_the_limits_themselves_pass(self):
        self.assertFalse(Box([26], [12]).check())
        self.assertFalse(Box([5], [5.9]).check())
        self.assertTrue(Box([25], [6.0]).check())

    def test_memory_that_drops_during_the_sample_counts(self):
        self.assertFalse(Box([5], [8.0, 4.0]).check())

    def test_the_limits_can_be_given(self):
        self.assertTrue(Box([40], [3.0]).check(cpu_max=50, free_min=2))

    def test_wait_samples_again_until_quiet(self):
        b = Box([90, 60, 10], [9])
        self.assertTrue(b.check(wait=60))
        self.assertEqual(len(b.said), 3)
        self.assertTrue(b.said[-1].startswith("quiet:"))

    def test_wait_gives_up_at_its_time_and_without_wait_there_is_one_sample(self):
        b = Box([90], [9])
        self.assertFalse(b.check(wait=35, secs=10))
        self.assertEqual(len(b.said), 4)                # at 10, 20, 30 and 40 s
        b = Box([90, 5], [9])
        self.assertFalse(b.check())
        self.assertEqual(len(b.said), 1)

    def test_counters_that_do_not_advance_are_an_error_not_a_pass(self):
        with self.assertRaises(OSError):
            quiet.measure(1, times=lambda: (5, 5), free=lambda: 9 * GB, sleep=lambda s: None)

    def test_the_command_exits_0_1_and_2(self):
        real = quiet.check
        try:
            quiet.check = lambda *a, **k: True
            self.assertEqual(quiet.main([]), 0)
            quiet.check = lambda *a, **k: False
            self.assertEqual(quiet.main([]), 1)

            def broken(*a, **k):
                raise OSError("no counters")
            quiet.check = broken
            self.assertEqual(quiet.main([]), 2)
        finally:
            quiet.check = real

    def test_this_machine_can_be_measured(self):
        cpu, free = quiet.measure(1.0)
        self.assertTrue(0.0 <= cpu <= 100.0)
        self.assertGreater(free, 0.0)


if __name__ == "__main__":
    unittest.main()
