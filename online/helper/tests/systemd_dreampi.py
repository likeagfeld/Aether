"""The inside of systemd_dreampi.sh: a fake DreamPi (dreampi.service, its netlink, its modem on a pty) in a container
whose PID 1 is systemd, and play_modem.sh / dreampi_lab.sh interrupted at every command they run.
  systemd_dreampi.py I N [NAME_REGEX] | live | rebooted
Whatever is killed, what is left must be "good" (dreampi.service active and the modem's only holder, no wrapper, no
control file) or the live unit; `off` then makes it good. The holders are read from /proc/*/fd every 30 ms for the
whole run, not from anything the scripts say."""
import os
import re
import shutil
import subprocess
import sys
import threading
import time

ENV = dict(os.environ, PATH="/usr/sbin:/usr/bin:/sbin:/bin")
W, D = "sb-lab-dreampi.service", "dreampi.service"
PLAY, LAB = "/src/lab/play_modem.sh", "/src/lab/dreampi_lab.sh"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_systemd  # noqa: E402

CTL, END = "/run/sb-lab/ctl.json", "/run/sb-lab/end"
STEP = "/run/step"
LAST, MOST = [], 60
BACK_MAX = 30.0         # the stated time: dreampi.service is good again within this, whatever was interrupted

DREAMPI = '''#!/usr/bin/env python
import logging, logging.handlers, os, signal, subprocess, socket, sys, time
log = logging.getLogger("dreampi")
log.setLevel(logging.INFO)
h = logging.handlers.SysLogHandler(address="/dev/log")
h.setFormatter(logging.Formatter("%(name)s[%(process)d]: %(levelname)s %(message)s"))
log.addHandler(h)
try:
    n = int(open("/run/fault_fail").read())
except (IOError, ValueError):
    n = 0
if n > 0:
    open("/run/fault_fail", "w").write(str(n - 1))
    sys.exit("the port is held")
stop = []
signal.signal(signal.SIGTERM, lambda *a: None if os.path.exists("/run/fault_hang") else stop.append(1))
while not os.path.exists("/run/ttyFAKE"):
    time.sleep(0.2)
fd = os.open("/run/ttyFAKE", os.O_RDWR | os.O_NONBLOCK | os.O_NOCTTY)
time.sleep(0.7)
import netlink


class Serial(object):
    def write(self, b):
        os.write(fd, b)

    def read(self, n=1):
        try:
            return os.read(fd, n)
        except OSError:
            return b""


class Modem(object):
    _serial = Serial()


nl = netlink.Netlink(Modem())
log.info("<LISTENING>")
while not stop:
    time.sleep(0.05)
    if not os.path.exists("/run/fakecall"):
        continue
    kind = open("/run/fakecall").read().strip()
    log.info("Heard: %s" % kind)
    nl.dial_string, keep = kind, None
    if kind == "7926":
        nl.modem_answer()
    elif kind == "child":
        keep = subprocess.Popen(["/home/pi/dcnet.rpi", "1000"])
    while os.path.exists("/run/fakecall") and not stop:
        time.sleep(0.05)
    if keep:
        keep.kill()             # never waited for: a zombie stays, as after netlink.py's own dcnet call
    nl.reset()
    log.info("<LISTENING>")
'''
NETLINK = '''
class Netlink(object):
    def __init__(self, modem):
        self.modem, self.dial_string = modem, ""

    def modem_answer(self):
        return True

    def reset(self):
        pass
'''
SERVICE = """[Unit]
Description=DreamPi Service
After=network.target

[Service]
Type=simple
ExecStart=/usr/local/bin/dreampi --no-daemon

[Install]
WantedBy=multi-user.target
"""
# each command the scripts run: the real one, then a count, and at step $STEP_AT a signal
SHIM = r"""#!/bin/sh
name=${0##*/}
if [ "$name" = systemd-run ]; then
    case " $* " in *" --unit=${FAIL_UNIT:-none}"*) exit 1 ;; esac
fi
"$(PATH=/usr/sbin:/usr/bin:/sbin:/bin command -v "$name")" "$@"
rc=$?
[ -d /run/step ] || exit $rc
PATH=/usr/sbin:/usr/bin:/sbin:/bin
exec 8>>/run/step/lock
flock 8
echo "$name $*" >> /run/step/log
n=$(wc -l < /run/step/log)
exec 8>&-
if [ "$n" = "${STEP_AT:-0}" ]; then
    date +%s.%N > /run/step/at.new
    mv /run/step/at.new /run/step/at
    until [ -e /run/step/go ]; do /bin/sleep 0.02; done         # cut() kills what it wants to
fi
exit $rc
"""
TOOLS = ("systemctl systemd-run timeout flock journalctl pgrep ss cp mv mkdir chmod chown rm id date sleep cat tr "
         "grep tail awk logger python3").split()


def sh(*args, **kw):
    p = subprocess.run(args, env=dict(ENV, **kw.pop("env", {})), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, timeout=300)
    return p.returncode, p.stdout


def put(path, text, mode=0o644):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def states():
    out = sh("systemctl", "show", "-p", "ActiveState", "--value", W, D)[1].split()
    return tuple(out) if len(out) == 2 else ("?", "?")


def main_pid(unit):
    return int(sh("systemctl", "show", "-p", "MainPID", "--value", unit)[1] or 0)


def holders():
    """{unit: pids} of whatever has the modem open."""
    out = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            if any(os.readlink("/proc/%s/fd/%s" % (p, f)) == TTY for f in os.listdir("/proc/%s/fd" % p)):
                with open("/proc/%s/cgroup" % p) as f:
                    unit = f.read().strip().rsplit("/", 1)[-1]
                if unit != "fakemodem.service":
                    out.setdefault(unit, []).append(int(p))
        except OSError:
            pass
    return out


class Watch(threading.Thread):
    """Notes every moment two DreamPis hold the modem."""
    daemon, both, looks = True, 0, 0

    def run(self):
        while True:
            self.looks += 1
            if len(holders()) > 1:
                self.both += 1
            time.sleep(0.03)


def good():
    return states() == ("inactive", "active") and list(holders()) == [D] and not os.path.exists(CTL)


def wait(cond, most):
    t0 = time.time()
    while time.time() - t0 < most:
        if cond():
            return time.time() - t0
        time.sleep(0.1)
    return None


def modem():
    """The fake modem (its own unit): answers what comes on the pty, and writes every command down."""
    import pty
    import tty
    m, s = pty.openpty()
    tty.setraw(s)
    if os.path.lexists("/run/ttyFAKE"):
        os.remove("/run/ttyFAKE")
    os.symlink(os.ttyname(s), "/run/ttyFAKE")
    buf = b""
    while True:
        buf += os.read(m, 100)
        while b"\r\n" in buf:
            cmd, buf = buf.split(b"\r\n", 1)
            with open("/run/modem.log", "ab") as f:
                f.write(cmd + b"\n")
            os.write(m, b"\r\nCONNECT 57600/V32B/LAPM/NONE/14400\r\n" if cmd == b"ATA" else b"\r\nOK\r\n")


def setup():
    os.makedirs("/home/pi/dreampi", exist_ok=True)
    put("/home/pi/dreampi/dreampi.py", DREAMPI, 0o755)
    put("/home/pi/dreampi/netlink.py", NETLINK)
    if not os.path.lexists("/usr/local/bin/dreampi"):
        os.symlink("/home/pi/dreampi/dreampi.py", "/usr/local/bin/dreampi")
    put("/etc/systemd/system/dreampi.service", SERVICE)
    put("/etc/systemd/system/fakemodem.service", "[Service]\nExecStart=/usr/bin/python3 -B "
        "/src/tests/systemd_dreampi.py modem\n[Install]\nWantedBy=multi-user.target\n[Unit]\nBefore=dreampi.service\n")
    os.makedirs("/shim", exist_ok=True)
    for t in TOOLS:
        put("/shim/" + t, SHIM, 0o755)
    shutil.copy("/bin/sleep", "/home/pi/dcnet.rpi")
    sh("systemctl", "daemon-reload")
    sh("systemctl", "enable", "fakemodem", "dreampi")
    sh("systemctl", "start", "fakemodem")
    wait(lambda: os.path.exists("/run/ttyFAKE"), 10)
    sh("systemctl", "start", "dreampi")


def reset():
    """A clean start: nothing of the lab's left, dreampi.service listening."""
    if LAST and LAST[0].poll() is None:
        fake_systemd.kill_tree(LAST[0])
    for f in ("/run/fault_fail", "/run/fault_hang", "/run/fakecall"):
        if os.path.exists(f):
            os.remove(f)
    sh("systemctl", "stop", W)
    if states()[1] != "active":
        sh("systemctl", "reset-failed", D)
        sh("systemctl", "start", D)
    for d in ("/run/sb-lab", STEP, "/run/sbtest"):
        shutil.rmtree(d, True)
    assert wait(good, 20) is not None, (states(), holders())
    pid = main_pid(D)
    assert wait(lambda: "<LISTENING>" in sh("journalctl", "_PID=%d" % pid, "-o", "cat")[1], 20) is not None


def spawn(args, at=0, env=None):
    """The script, its output through a cat (what an SSH session is to it)."""
    os.makedirs(STEP, exist_ok=True)
    out = open(STEP + "/out", "wb")
    cat = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=out)
    e = dict(ENV, PATH="/shim:" + ENV["PATH"], SB_PLAY_PYTHON="/shim/python3", STEP_AT=str(at), **(env or {}))
    p = subprocess.Popen(["/bin/sh"] + args, env=e, stdin=subprocess.DEVNULL, stdout=cat.stdin, stderr=cat.stdin)
    cat.stdin.close()
    LAST[:] = [p]
    return p, cat


def said():
    with open(STEP + "/out", errors="replace") as f:
        return f.read()


def steps(args):
    """The commands it runs."""
    reset()
    p, cat = spawn(args)
    assert p.wait(120) == 0, said()
    with open(STEP + "/log") as f:
        return f.read().splitlines()


def cut(args, at, how):
    """The script interrupted after its at-th command, and what is left; then `off`. (the seconds off took, a note)"""
    reset()
    pid = main_pid(D)
    p, cat = spawn(args, at)
    assert wait(lambda: p.poll() is not None or os.path.exists(STEP + "/at"), 120) is not None, "never got there"
    if os.path.exists(STEP + "/at"):
        {"group": lambda: fake_systemd.kill_tree(p), "top": p.kill, "term": p.terminate, "closed": cat.kill}[how]()
    put(STEP + "/go", "")
    # its output (cat) ends once every orphan of it has
    assert wait(lambda: p.poll() is not None and cat.poll() is not None, 120) is not None, "never ended"
    assert wait(lambda: states()[0] in ("active", "inactive"), 100) is not None, states()
    note = "" if os.path.exists(STEP + "/at") else "(this run had fewer commands) "
    if states()[0] == "active":
        assert wait(lambda: list(holders()) == [W], 10) is not None, holders()
        assert states()[1] == "inactive" and os.path.exists(END), states()
        assert os.path.exists(CTL) == (args[0] == PLAY), "the setting that was asked for"
        note += "the unit owns it"
    else:
        assert good() and main_pid(D) == pid, "touched, and no unit: %s %s" % (states(), holders())
        note += "nothing was changed"
    t0 = time.time()
    rc, out = sh("sh", PLAY, "off")
    assert rc == 0 and good(), "off: %d %s %s" % (rc, states(), out)
    took = time.time() - t0
    time.sleep(3)
    assert good(), "came back, then went again: %s %s" % (states(), holders())
    return took, note


def start(*args, **env):
    p, cat = spawn([PLAY] + list(args), env=env)
    rc = p.wait(200)
    cat.wait(5)
    return rc, said()


def go_live(*args, **env):
    rc, out = start(*(args or ("comp_off", "600")), **env)
    assert rc == 0 and live(), "no live setting: exit %d, %s %s\n%s" % (rc, states(), holders(), out)


def live():
    return states() == ("active", "inactive") and list(holders()) == [W] and os.path.exists(CTL)


def back(why, most=BACK_MAX):
    t = wait(good, most)
    assert t is not None, "%s: not back in %d s: %s %s" % (why, most, states(), holders())
    return t


def kill(unit):
    rc, out = sh("systemctl", "kill", "-s", "KILL", "--kill-who=main", unit)        # systemd knows whose it is
    assert rc == 0, out


def case_wrapper_killed():
    go_live()
    kill(W)
    return back("wrapper killed")


def case_wrapper_dies_at_import():
    put("/home/pi/dreampi/netlink.py", "class Netlink(object):\n    def __init__(self, modem): pass\n"
                                       "    def modem_answer(self, x): pass\n    def reset(self): pass\n")
    try:
        rc, out = start("comp_off", "600")
    finally:
        put("/home/pi/dreampi/netlink.py", NETLINK)
    assert rc != 0 and "takes (self, x)" in out, (rc, out)
    assert good(), (states(), holders())
    assert "no setting is live" in sh("sh", PLAY, "status")[1]
    return 0.0


def case_wrapper_unit_refused():
    rc, out = start("comp_off", "600", FAIL_UNIT="sb-lab-dreampi")
    assert rc != 0 and good(), (rc, out)
    return 0.0


def case_dreampi_fails_its_first_three_starts():
    go_live()
    put("/run/fault_fail", "3")
    kill(W)
    t = back("port held")
    time.sleep(6)
    assert good(), "came back, then went again: %s %s" % (states(), holders())
    return t


def case_off_while_dreampi_fails_its_first_three_starts():
    go_live()
    put("/run/fault_fail", "3")
    t0 = time.time()
    rc, out = sh("sh", PLAY, "off")
    assert rc == 0 and good(), (rc, out)
    return time.time() - t0


def case_off_when_dreampi_cannot_start_is_loud_and_works_again_later():
    go_live()
    put("/run/fault_fail", "9999")
    rc, out = sh("sh", PLAY, "off")
    assert rc != 0 and "sudo systemctl start dreampi.service" in out, (rc, out)
    os.remove("/run/fault_fail")
    assert sh("sh", PLAY, "off")[0] == 0 and good()
    return 0.0


def case_the_stoppost_itself_killed_then_off():
    """The weak point: both ExecStopPost commands' work lost (dreampi.service cannot start, the retry is killed)."""
    go_live()
    put("/run/fault_fail", "9999")
    kill(W)
    time.sleep(2)                       # the first ExecStopPost is over at once; the second tries for 25 s
    rc, out = sh("systemctl", "kill", "-s", "KILL", "--kill-who=control", W)
    assert rc == 0, out
    assert wait(lambda: states()[0] in ("inactive", "failed"), 60) is not None, states()
    assert states()[1] != "active", "nothing was broken"
    os.remove("/run/fault_fail")
    t0 = time.time()
    rc, out = sh("sh", PLAY, "off")
    assert rc == 0 and good(), (rc, out)
    return time.time() - t0


def case_startpre_fails():
    pid = main_pid(D)
    rc, out = sh("sh", LAB, "start", "600", env=dict(SB_LAB_NEXT="/nowhere/ctl.json"))
    assert rc != 0, out
    t = back("ExecStartPre failed")
    assert main_pid(D) == pid
    return t


def case_off_while_startpre_stops_dreampi():
    sh("systemctl", "stop", D)
    put("/run/fault_hang", "")
    sh("systemctl", "start", D)
    time.sleep(2)
    p, cat = spawn([PLAY, "comp_off", "600"], env=dict(SB_LAB_STOP_S="8"))
    assert wait(lambda: states()[0] == "activating", 20) is not None, states()
    p.kill()
    t0 = time.time()
    rc, out = sh("sh", PLAY, "off")
    assert rc == 0 and good(), (rc, states(), out)
    return time.time() - t0


def case_off_with_dreampi_stopped_by_hand_and_nothing_else_running():
    sh("systemctl", "stop", D)
    t0 = time.time()
    rc, out = sh("sh", PLAY, "off")
    assert rc == 0 and good(), (rc, out)
    return time.time() - t0


def case_a_dreampi_that_ignores_stop():
    sh("systemctl", "stop", D)
    put("/run/fault_hang", "")
    sh("systemctl", "start", D)
    time.sleep(2)
    p, cat = spawn([PLAY, "comp_off", "600"], env=dict(SB_LAB_STOP_S="4"))
    time.sleep(3)
    fake_systemd.kill_tree(p)               # with dreampi.service still "deactivating"
    assert wait(live, 60) is not None, states()
    os.remove("/run/fault_hang")
    assert sh("sh", PLAY, "off")[0] == 0 and good()
    return 0.0


def case_two_starts_at_once():
    names = ("comp_off", "ec_off", "default")
    ps = [subprocess.Popen(["sh", PLAY, n, "600"], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
          for n in names]
    rcs = [p.wait(200) for p in ps]
    outs = [p.stdout.read().decode() for p in ps]
    assert sorted(rcs) == [0, 1, 1], (rcs, outs)
    assert live(), (states(), holders())
    with open(CTL) as f:
        assert '"setup": "%s"' % names[rcs.index(0)] in f.read()
    t0 = time.time()
    assert sh("sh", PLAY, "off")[0] == 0 and good()
    return time.time() - t0


def case_off_races_a_start():
    p, cat = spawn([PLAY, "comp_off", "600"])
    time.sleep(1.5)
    rc, out = sh("sh", PLAY, "off")
    p.wait(200)
    assert rc == 0 and good(), (rc, out, said())
    return 0.0


def call(kind):
    put("/run/fakecall.new", kind)
    os.rename("/run/fakecall.new", "/run/fakecall")
    time.sleep(1.5)


def case_the_limit_lets_a_call_finish():
    go_live("comp_off", "15")
    call("7926")
    time.sleep(22)
    assert states()[0] == "active", "the limit cut the call"
    rc, out = sh("sh", PLAY, "off")
    assert rc != 0 and "a call is up" in out and states()[0] == "active", (rc, out)
    os.remove("/run/fakecall")
    return back("the call ended")


def case_the_hard_end_ends_even_a_call():
    go_live("comp_off", "10", SB_LAB_GRACE_S="25")
    call("7926")
    back("the hard end", 60)
    return 0.0


def case_a_call_is_seen_and_never_cut():
    pid = main_pid(D)
    for kind, why in (("7926", "answered a call"), ("child", "DreamPi runs dcnet.rpi")):
        call(kind)
        rc, out = start("comp_off", "600")
        assert rc != 0 and why in out and main_pid(D) == pid, (kind, rc, out)
        os.remove("/run/fakecall")
        time.sleep(1)
    rc, out = sh("sh", LAB, "busy")                     # the zombie the dcnet call left is no call
    assert rc == 3, out
    call("7926")
    go_live("comp_off", "600", SB_PLAY_FORCE="1")
    return 0.0


def case_what_a_call_gets_and_what_calls_says():
    if os.path.exists("/run/modem.log"):
        os.remove("/run/modem.log")
    go_live()
    call("7926")
    os.remove("/run/fakecall")
    time.sleep(2)
    with open("/run/modem.log") as f:
        sent = f.read().split()
    assert sent[:7] == ["AT+MR=2", "AT+ER=1", "AT+DR=1", "AT\\V1", "AT%C0", "AT+MS=V32B", "ATA"], sent
    os.remove(CTL)
    call("7926")
    os.remove("/run/fakecall")
    time.sleep(1)
    status = sh("sh", PLAY, "status")[1]
    assert sh("sh", PLAY, "off")[0] == 0
    out = sh("sh", PLAY, "calls")[1]
    for want in ("comp_off        ec lapm  comp none  CONNECT 57600/V32B/LAPM/NONE/14400  [%C0 OK, +MS=V32B OK]",
                 "  no setting  ", "wrapper started", "wrapper ended (success)", "The wrapper is not running"):
        assert want in out, (want, out)
    assert "no setting is live" in status, status
    return 0.0


def main(argv):
    global TTY
    with open("/proc/1/environ", "rb") as f:
        if b"container=docker" not in f.read().split(b"\0") or not os.path.isdir("/run/systemd/system"):
            sys.exit("this runs only as PID 1 systemd's guest in systemd_dreampi.sh's container")
    if argv == ["modem"]:
        return modem()
    if argv == ["rebooted"]:
        ok = wait(lambda: os.path.exists("/run/ttyFAKE"), 30) is not None
        TTY = os.readlink("/run/ttyFAKE") if ok else ""
        ok = ok and wait(good, 30) is not None
        print("the power goes with the wrapper live: %s" % ("back" if ok else "FAIL"))
        return 0 if ok else 1
    setup() if argv != ["live"] else None
    TTY = os.readlink("/run/ttyFAKE")
    if argv == ["live"]:
        reset()
        go_live()
        return 0
    me, of, only = int(argv[0]) - 1, int(argv[1]), argv[2] if len(argv) > 2 else ""
    watch = Watch()
    watch.start()
    jobs = []
    play, lab = [PLAY, "comp_off", "600"], [LAB, "start", "600"]
    for name, args, hows in (("play_modem.sh", play, ("group", "top", "term", "closed")),
                             ("dreampi_lab.sh", lab, ("group", "top"))):
        log = steps(args)
        assert len(log) <= MOST, len(log)
        for how in hows:
            for k in range(1, MOST + 1):        # as many in every container, however many commands it counted
                cmd = log[k - 1] if k <= len(log) else None
                jobs.append(cmd and ("%s %s after %02d %s" % (name, how, k, cmd[:46]),
                             lambda a=args, k=k, h=how: cut(a, k, h)))
    for n, f in sorted(globals().items()):
        if n.startswith("case_"):
            jobs.append((n[5:].replace("_", " "), lambda f=f: (f(), "")))
    worst = 0.0
    for i, item in enumerate(jobs):
        if i % of != me or not item or not re.search(only, item[0]):
            continue
        name, job = item
        both = watch.both
        try:
            reset()
            secs, note = job()
            worst = max(worst, secs)
            res = "%5.1f s  %s" % (secs, note)
        except Exception as e:          # noqa: BLE001 - every case is run and named
            res = "FAIL  %r" % e
        if watch.both != both:
            res += "  FAIL: two DreamPis on the modem (%d looks)" % (watch.both - both)
        print("%-88s | %s" % (name, res), flush=True)
    reset()
    print("~ container %d: worst %.1f s, %d looks at the modem, two DreamPis on it in %d" % (me + 1, worst, watch.looks,
                                                                                               watch.both))
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
