"""online/service/aether_run.py -- Aether Online on a Mac or a Linux PC, as the Card Manager sets it up in its own
folder (<root>: python, venv, tunnel, helper, logs): what the log-in item runs (a launch agent on a Mac, a user
service or an autostart entry on Linux). It does there what the Card Manager's own supervisor does on Windows
(TunnelSupervisor.cs):

  the helper first (aether_service.py run, which keeps sbhelper.py and the tunnel's files current), then, once it
  answers on port 20011, eaudunord's tunnel.py on the modem port named in <root>/port, dial code 7926 put back in the
  tunnel's settings before every start.

A tunnel update the service put in place (AETHER_PENDING) is taken at the tunnel's next start, which is then on trial:
when it stops within 30 s, AETHER_FAILED asks the service for the previous files and the tunnel starts again once the
service has taken that file. A running tunnel is never restarted for an update.

Unlike on Windows nobody is watching at log-in, so nothing here gives up: a modem that is not plugged in is waited
for, and a part that stops is started again after a wait (5 s, doubling to 60 s). Every line goes to
<root>/logs/aether-netlink.log (5 MB, one older file kept), as on Windows.

  python aether_run.py [--root DIR]      (DIR: the folder above this file's folder)
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aether_service as svc  # noqa: E402

PORT_FILE = "port"              # the modem's device (/dev/ttyACM0, /dev/cu.usbmodem...), written by the Card Manager
PID_FILE = "run.pid"            # LoginItem.PidFile
LOG = os.path.join("logs", "aether-netlink.log")
TRIAL_S = 30                    # a tunnel on updated files that stops within this did not come up
FAIL_WAIT_S = 60                # how long the service's rollback (AETHER_FAILED taken) is waited for
WAIT_S, WAIT_MAX_S = 5, 60      # before a part that stopped is started again
GOOD_RUN_S = 60                 # a run this long puts the wait back to WAIT_S
STOP_S = 10


def listening(port):
    """Something listens on 127.0.0.1:port. No connection is made (the helper would take one for a call): the port
    cannot be bound while it is taken."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        return False
    except OSError:
        return True
    finally:
        s.close()


def usable(device):
    return os.access(device, os.R_OK | os.W_OK)


class Run:
    def __init__(self, root, python=None, spawn=None, clock=time.time, listening=listening, exists=os.path.exists,
                 usable=usable, say=None, rotate_bytes=5 << 20):
        self.root = os.path.abspath(root)
        self.python = python or sys.executable
        self.spawn = spawn or self._spawn
        self.clock, self.listening, self.exists, self.usable = clock, listening, exists, usable
        self._sink, self.rotate = say, rotate_bytes
        self._lock = threading.Lock()
        self.helper = self.tunnel = None
        self.helper_next = self.tunnel_next = 0.0
        self.tunnel_wait = WAIT_S
        self.tunnel_started = 0.0
        self.tunnel_port = None
        self.trial = False
        self.fail_until = None          # waiting for the service to take AETHER_FAILED
        self.said = None                # the last "waiting" line, said once
        self.stopping = False

    def _p(self, *parts):
        return os.path.join(self.root, *parts)

    # ---- the log ----

    def say(self, line):
        if self._sink is not None:
            self._sink(line)
            return
        path = self._p(LOG)
        with self._lock:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if os.path.isfile(path) and os.path.getsize(path) >= self.rotate:
                    os.replace(path, path + ".1")
                with open(path, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
            except OSError:
                pass

    def once(self, line):
        if self.said != line:
            self.said = line
            self.say(line)

    def _spawn(self, name, cmd, cwd, env):
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
        threading.Thread(target=lambda: [self.say("[%s] %s" % (name, raw.decode("utf-8", "replace").rstrip()))
                                         for raw in iter(p.stdout.readline, b"")], daemon=True).start()
        return p

    def env(self):
        e = dict(os.environ)
        e["PATH"] = os.path.dirname(self.python) + os.pathsep + e.get("PATH", "")
        e["VIRTUAL_ENV"] = self._p("venv")
        e["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        e["PYTHONUNBUFFERED"] = "1"
        return e

    # ---- the two parts ----

    def tick(self):
        if self.stopping:
            return
        self._helper()
        self._tunnel()

    def _helper(self):
        now = self.clock()
        if self.helper is not None:
            code = self.helper.poll()
            if code is None:
                return
            self.say("[aether] helper exited (code %s): starting it again in %d s" % (code, WAIT_S))
            self.helper, self.helper_next = None, now + WAIT_S
        if now < self.helper_next:
            return
        folder = self._p("helper")
        self.helper = self.spawn("helper", [self.python, "-u", os.path.join(folder, "aether_service.py"), "run", "--"]
                                 + list(svc.HELPER_ARGS), folder, self.env())

    def chosen_port(self):
        try:
            with open(self._p(PORT_FILE), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    def _tunnel(self):
        now = self.clock()
        t = lambda name: self._p("tunnel", name)    # noqa: E731
        port = self.chosen_port()
        if self.tunnel is not None:
            code = self.tunnel.poll()
            if code is None:
                if port != self.tunnel_port:
                    self.say("[aether] the modem port is now %s: stopping the tunnel on %s"
                             % (port or "not chosen", self.tunnel_port))
                    self._end(self.tunnel)
                    self.tunnel, self.tunnel_next, self.trial = None, now, False
                return
            ran = now - self.tunnel_started
            self.tunnel = None
            if self.trial and ran < TRIAL_S:
                self.trial = False
                self.say("[aether] tunnel did not come up on its updated files (exit %s): asking for the previous files"
                         % code)
                try:
                    svc.write_file(t(svc.TUNNEL_FAILED), ("exit %s\n" % code).encode())
                except OSError as e:
                    self.say("[aether] could not write %s: %s" % (t(svc.TUNNEL_FAILED), e))
                self.fail_until = now + FAIL_WAIT_S
                return
            self.trial = False
            self.tunnel_wait = WAIT_S if ran >= GOOD_RUN_S else self.tunnel_wait
            self.say("[aether] tunnel exited (code %s): starting it again in %d s" % (code, self.tunnel_wait))
            self.tunnel_next = now + self.tunnel_wait
            self.tunnel_wait = min(WAIT_MAX_S, self.tunnel_wait * 2)
            return
        if self.fail_until is not None:
            if not os.path.exists(t(svc.TUNNEL_FAILED)):
                self.say("[aether] tunnel: the previous files are back: starting it again")
            elif now >= self.fail_until:
                self.say("[aether] tunnel: the previous files did not come back: trying it again")
            else:
                return
            self.fail_until, self.tunnel_next = None, now
        if now < self.tunnel_next or not self.listening(svc.PORT):
            return
        if not port:
            self.once("[aether] no modem port is chosen: choose it in the Card Manager (the Online helper's gear)")
            return
        if not self.exists(port):
            self.once("[aether] waiting for the modem at %s" % port)
            return
        if not self.usable(port):
            self.once("[aether] this user may not open %s: the Card Manager's Set up Aether Online names the one "
                      "command that allows it" % port)
            return
        self.said = None
        try:
            if svc.add_dial_code(t("netlink_config.ini")):
                self.say("[aether] dial code 7926 put back in netlink_config.ini")
        except (OSError, ValueError) as e:
            self.say("[aether] netlink_config.ini could not be checked: %s" % e)
        if os.path.exists(t(svc.TUNNEL_PENDING)):
            try:
                os.remove(t(svc.TUNNEL_PENDING))
                self.trial = True
                self.say("[aether] tunnel: starting on its updated files")
            except OSError:
                pass
        self.tunnel = self.spawn("tunnel", [self.python, "-u", "tunnel.py", "--com", port, "--noupdate"],
                                 self._p("tunnel"), self.env())
        self.tunnel_started, self.tunnel_port = now, port

    @staticmethod
    def _end(p):
        if p is None or p.poll() is not None:
            return
        p.terminate()
        try:
            p.wait(timeout=STOP_S)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=STOP_S)

    def write_pid(self):
        """<root>/run.pid: how the Card Manager finds this runner where no launchd or systemd holds it."""
        svc.write_file(self._p(PID_FILE), ("%d\n" % os.getpid()).encode())

    def stop(self):
        """The tunnel, then the helper (the reverse of their start)."""
        self.stopping = True
        self._end(self.tunnel)
        self._end(self.helper)
        self.tunnel = self.helper = None
        if (svc.read_file(self._p(PID_FILE)) or b"").strip() == b"%d" % os.getpid():
            svc._remove(self._p(PID_FILE))
        self.say("[aether] stopped")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Aether Online on this computer: the helper and the NetLink tunnel")
    ap.add_argument("--root", default=os.path.dirname(HERE))
    a = ap.parse_args(argv)
    r = Run(a.root)
    stop = []
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.append(1))
    r.write_pid()
    r.say("[aether] starting")
    try:
        while not stop:
            r.tick()
            time.sleep(1)
    finally:
        r.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
