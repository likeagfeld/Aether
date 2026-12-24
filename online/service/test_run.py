"""online/service/test_run.py -- aether_run.py, what a Mac's launch agent or a Linux PC's user service runs: the helper,
then eaudunord's tunnel on the chosen modem port, with the same rules as the Card Manager's own supervisor on Windows.
Fake processes and a fake clock (never a real process or a modem).
python -m unittest discover -s online/service"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aether_run as ar  # noqa: E402
import aether_service as svc  # noqa: E402


class Proc:
    def __init__(self, cmd, cwd, env):
        self.cmd, self.cwd, self.env = cmd, cwd, env
        self.code = None
        self.asked = []

    def poll(self):
        return self.code

    def terminate(self):
        self.asked.append("terminate")
        self.code = -15

    def kill(self):
        self.asked.append("kill")
        self.code = -9

    def wait(self, timeout=None):
        return self.code


class Base(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="aether-run-")
        self.root = os.path.join(self.base, "aether netlink")      # a space, as a Mac's Application Support has
        for d in ("helper", "tunnel", "venv/bin", "logs"):
            os.makedirs(os.path.join(self.root, d))
        self.now = 1000.0
        self.procs = []
        self.up = False                 # the helper answers on 20011
        self.devices = {"/dev/ttyACM0"}
        self.denied = set()
        self.lines = []
        self.r = ar.Run(self.root, python="/p/venv/bin/python", spawn=self.spawn, clock=lambda: self.now,
                        listening=lambda port: self.up, exists=lambda p: p in self.devices,
                        usable=lambda p: p not in self.denied, say=self.lines.append)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def spawn(self, name, cmd, cwd, env):
        p = Proc(cmd, cwd, env)
        p.name = name
        self.procs.append(p)
        return p

    def port(self, text):
        with open(os.path.join(self.root, "port"), "w") as f:
            f.write(text)

    def t(self, name):
        return os.path.join(self.root, "tunnel", name)

    def named(self, name):
        return [p for p in self.procs if p.name == name]

    def tick(self, seconds=0.0):
        self.now += seconds
        self.r.tick()

    def said(self, part):
        return [line for line in self.lines if part in line]


class Start(Base):
    def test_the_helper_starts_first_exactly_as_the_Card_Manager_starts_it(self):
        self.tick()
        (h,) = self.procs
        self.assertEqual(h.cmd, ["/p/venv/bin/python", "-u", os.path.join(self.root, "helper", "aether_service.py"), "run",
                                 "--"] + svc.HELPER_ARGS)
        self.assertEqual(h.cwd, os.path.join(self.root, "helper"))

    def test_the_tunnel_waits_until_the_helper_answers(self):
        self.port("/dev/ttyACM0\n")
        self.tick()
        self.tick(2)
        self.assertEqual(self.named("tunnel"), [])
        self.up = True
        self.tick(2)
        (t,) = self.named("tunnel")
        self.assertEqual(t.cmd, ["/p/venv/bin/python", "-u", "tunnel.py", "--com", "/dev/ttyACM0", "--noupdate"])
        self.assertEqual(t.cwd, os.path.join(self.root, "tunnel"))
        self.assertTrue(t.env["PATH"].startswith("/p/venv/bin" + os.pathsep))
        self.assertEqual(t.env["VIRTUAL_ENV"], os.path.join(self.root, "venv"))

    def test_no_port_chosen_runs_the_helper_alone_and_says_so_once(self):
        self.up = True
        for _ in range(5):
            self.tick(5)
        self.assertEqual(self.named("tunnel"), [])
        self.assertEqual(len(self.said("no modem port is chosen")), 1)

    def test_a_modem_that_is_not_plugged_in_is_waited_for_and_never_crash_loops(self):
        self.up = True
        self.port("/dev/ttyACM7")
        for _ in range(20):
            self.tick(5)
        self.assertEqual(self.named("tunnel"), [])
        self.assertEqual(len(self.said("waiting for the modem at /dev/ttyACM7")), 1)
        self.devices.add("/dev/ttyACM7")
        self.tick(5)
        self.assertEqual(len(self.named("tunnel")), 1)

    def test_a_port_this_user_may_not_open_is_said_once_with_the_reason_and_not_started(self):
        self.up = True
        self.port("/dev/ttyACM0")
        self.denied.add("/dev/ttyACM0")
        for _ in range(4):
            self.tick(5)
        self.assertEqual(self.named("tunnel"), [])
        self.assertEqual(len(self.said("may not open /dev/ttyACM0")), 1)

    def test_the_dial_code_is_put_back_before_every_tunnel_start(self):
        self.up = True
        self.port("/dev/ttyACM0")
        with open(self.t("netlink_config.ini"), "w") as f:
            f.write("[Metadata]\nversion = 1\n")
        self.tick()
        self.tick()
        with open(self.t("netlink_config.ini")) as f:
            text = f.read()
        self.assertIn("[server:7926]", text)
        self.assertIn("port = 20011", text)
        self.assertEqual(len(self.said("dial code 7926 put back")), 1)


class Exits(Base):
    def setUp(self):
        super().setUp()
        self.up = True
        self.port("/dev/ttyACM0")

    def running(self):
        self.tick()
        self.tick()
        return self.named("tunnel")[-1]

    def test_a_tunnel_that_stops_is_started_again_after_a_wait_that_doubles_up_to_a_minute(self):
        t = self.running()
        waits = []
        for _ in range(6):
            t.code = 1
            self.tick(1)
            n, start = len(self.named("tunnel")), self.now
            while len(self.named("tunnel")) == n:
                self.tick(1)
            waits.append(round(self.now - start))
            t = self.named("tunnel")[-1]
        self.assertEqual(waits, [5, 10, 20, 40, 60, 60])

    def test_a_tunnel_that_ran_a_minute_starts_again_after_the_short_wait(self):
        t = self.running()
        t.code = 1
        self.tick(1)
        self.tick(5)
        t = self.named("tunnel")[-1]
        self.tick(61)
        t.code = 1
        self.tick(1)
        n = len(self.named("tunnel"))
        self.tick(5)
        self.assertEqual(len(self.named("tunnel")), n + 1)

    def test_a_helper_that_stops_is_started_again_and_the_tunnel_is_left_running(self):
        t = self.running()
        self.named("helper")[0].code = 3
        self.tick(1)
        self.tick(5)
        self.assertEqual(len(self.named("helper")), 2)
        self.assertEqual(self.named("tunnel"), [t])
        self.assertEqual(t.asked, [])

    def test_a_changed_port_file_restarts_the_tunnel_on_the_new_port(self):
        t = self.running()
        self.devices.add("/dev/ttyUSB0")
        self.port("/dev/ttyUSB0")
        self.tick(2)
        self.assertEqual(t.asked, ["terminate"])
        self.tick(2)
        self.assertEqual(self.named("tunnel")[-1].cmd[4], "/dev/ttyUSB0")

    def test_stop_ends_the_tunnel_then_the_helper_and_starts_nothing_more(self):
        t = self.running()
        order = []
        h = self.named("helper")[0]
        t.terminate = lambda: (order.append("tunnel"), setattr(t, "code", 0))
        h.terminate = lambda: (order.append("helper"), setattr(h, "code", 0))
        self.r.stop()
        self.assertEqual(order, ["tunnel", "helper"])
        self.tick(100)
        self.assertEqual(len(self.procs), 2)


class Trial(Base):
    """The helper service's tunnel update (aether_service.py TunnelUpdater): AETHER_PENDING is taken at the next start,
    which is then on trial; a stop within 30 s writes AETHER_FAILED and waits for the service to take it."""

    def setUp(self):
        super().setUp()
        self.up = True
        self.port("/dev/ttyACM0")
        with open(self.t(svc.TUNNEL_PENDING), "w") as f:
            f.write("c0ffee\n")
        self.tick()
        self.tick()
        (self.tun,) = self.named("tunnel")

    def test_the_marker_is_taken_at_the_start(self):
        self.assertFalse(os.path.exists(self.t(svc.TUNNEL_PENDING)))
        self.assertEqual(len(self.said("starting on its updated files")), 1)

    def test_a_stop_within_the_trial_asks_for_the_previous_files_and_starts_again_once_they_are_back(self):
        self.tun.code = 1
        self.tick(10)
        with open(self.t(svc.TUNNEL_FAILED)) as f:
            self.assertEqual(f.read(), "exit 1\n")
        self.tick(20)
        self.assertEqual(len(self.named("tunnel")), 1)           # not started while the service has not answered
        os.remove(self.t(svc.TUNNEL_FAILED))
        self.tick(2)
        self.assertEqual(len(self.named("tunnel")), 2)
        self.assertEqual(len(self.said("the previous files are back")), 1)

    def test_previous_files_that_never_come_back_are_said_and_the_tunnel_tried_again_each_minute(self):
        self.tun.code = 1
        self.tick(10)
        self.tick(59)
        self.assertEqual(len(self.named("tunnel")), 1)
        self.tick(2)
        self.assertEqual(len(self.said("the previous files did not come back")), 1)
        self.assertEqual(len(self.named("tunnel")), 2)

    def test_a_stop_after_the_trial_is_an_ordinary_stop(self):
        self.tick(31)
        self.tun.code = 1
        self.tick(1)
        self.assertFalse(os.path.exists(self.t(svc.TUNNEL_FAILED)))


class Log(Base):
    def test_lines_go_to_the_same_log_file_as_on_Windows_and_it_is_rotated(self):
        r = ar.Run(self.root, python="/p/python", spawn=self.spawn, clock=lambda: self.now, listening=lambda p: False,
                   rotate_bytes=200)
        for i in range(10):
            r.say("[helper] line %d %s" % (i, "x" * 30))
        log = os.path.join(self.root, "logs", "aether-netlink.log")
        with open(log) as f:
            last = f.read()
        self.assertRegex(last.splitlines()[-1], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[helper\] line 9 x+$")
        self.assertTrue(os.path.isfile(log + ".1"))
        self.assertLess(os.path.getsize(log), 400)


class Pid(Base):
    def test_the_runner_leaves_its_pid_for_the_Card_Manager_and_takes_it_away_when_it_stops(self):
        pid = os.path.join(self.root, "run.pid")
        self.r.write_pid()
        with open(pid) as f:
            self.assertEqual(f.read(), "%d\n" % os.getpid())
        self.r.stop()
        self.assertFalse(os.path.exists(pid))

    def test_a_stop_leaves_another_runners_pid_alone(self):
        pid = os.path.join(self.root, "run.pid")
        with open(pid, "w") as f:
            f.write("1\n")
        self.r.stop()
        self.assertTrue(os.path.exists(pid))


if __name__ == "__main__":
    unittest.main()
