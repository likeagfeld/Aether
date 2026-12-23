"""A DreamPi's systemd as stand-ins on PATH, for lab/dreampi_lab.sh and lab/play_modem.sh on any machine. systemd-run
starts a small unit manager (unit(), its own session: what PID 1 is to the scripts) that honours ExecStartPre,
ExecStopPost and RuntimeMaxSec in the order systemd 241's service.c does; units are files with their ActiveState, and
every call that changes something is logged. The real systemd's part is systemd_dreampi.sh's to prove."""
import atexit
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.join(os.path.dirname(HERE), "lab")
W, D = "sb-lab-dreampi.service", "dreampi.service"

SYSTEMCTL = r'''
state() { read -r st 2>/dev/null < "$S/$1" || st=inactive; echo "$st"; }
case "$1" in
--version) echo "systemd ${SYSTEMD:-241} (x)"; exit 0 ;;
is-active)
    shift; [ "$1" != --quiet ] || shift
    [ "$(state "${1%.service}.service")" = active ] && { echo active; exit 0; }
    echo inactive; exit 3 ;;
show)
    u=$5 what=$3
    case $what in
    ActiveState)
        state $u
        if [ $u = dreampi.service ] && [ -e "$S/dying" ]; then
            read -r n < "$S/dying"
            if [ "$n" = 0 ]; then rm "$S/dying"; echo failed > "$S/$u"; else echo $((n - 1)) > "$S/dying"; fi
        fi ;;
    MainPID) if [ "$(state $u)" = active ]; then cat "$S/$u.pid" 2>/dev/null || echo 100; else echo 0; fi ;;
    ControlGroup)
        echo /system.slice/$u
        for f in "$SB_LAB_ROOT"/sys/fs/cgroup/*/system.slice/$u/cgroup.procs \
                 "$SB_LAB_ROOT"/sys/fs/cgroup/system.slice/$u/cgroup.procs; do
            [ ! -e "$f" ] || [ -n "$NO_MAIN" ] || { cat "$S/$u.pid" 2>/dev/null || echo 100; } >> "$f"
        done ;;
    LoadState) echo "${LOADSTATE:-loaded}" ;;
    Environment) echo "$UNIT_ENV" ;;
    esac; exit 0 ;;
esac
echo "systemctl $*" >> "$LOG"
case "$1 $2" in "stop $HANG") [ -e "$S/killed" ] || exec /bin/sleep 30 ;; esac
case "$*" in
kill*) : > "$S/killed" ;;
"stop sb-lab-dreampi.service")
    case "$(state $2)" in inactive|failed) exit 0 ;; esac
    : > "$S/stop"
    while case "$(state $2)" in inactive|failed) false ;; esac; do /bin/sleep 0.02; done ;;
stop*) echo inactive > "$S/$2" ;;
"--no-block start dreampi.service")
    n=0; read -r n 2>/dev/null < "$S/fails" || n=0
    if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$S/fails"; echo failed > "$S/$3"; exit 0; fi
    [ "$(state $3)" = active ] && exit 0
    [ ! -e "$S/main" ] || echo "BOTH" >> "$LOG"
    echo $$ > "$S/$3.pid"; echo active > "$S/$3"
    [ ! -e "$S/dies" ] || /bin/mv "$S/dies" "$S/dying" ;;
esac
exit 0
'''
# after a command of the script under test: count it, and at STEP_AT kill -9 the script (top) or all it started (group)
STEP = r'''
[ -n "${STEP_LOG:-}" ] || exit $rc
echo "${0##*/} $*" >> "$STEP_LOG"
[ "$(($(/usr/bin/wc -l < "$STEP_LOG")))" = "${STEP_AT:-0}" ] || exit $rc
read -r top < "$STEP_LOG.pid"
if [ "$STEP_HOW" = group ]; then /bin/kill -9 "-$top"; else /bin/kill -9 "$top"; fi
exit $rc
'''
REAL = "cp mv rm mkdir chmod cat date tr grep tail awk python3".split()


STUBS = {
    "systemctl": SYSTEMCTL,
    "systemd-run": 'exec "%s" -B "%s" systemd-run "$@"\n' % (sys.executable, os.path.abspath(__file__)),
    "timeout": 'exec perl -e \'alarm shift; exec @ARGV or exit 127\' "$@"\n',
    "flock": "exec perl -e 'use Fcntl \":flock\"; open(F, \">&=9\") or exit 1; $n = $ARGV[0] eq \"-n\" ? 0 : "
             "$ARGV[1]; for (;;) { exit 0 if flock(F, LOCK_EX | LOCK_NB); exit 1 if $n-- <= 0; "
             "select(undef, undef, undef, 0.1) }' -- \"$@\"\n",
    "chown": "exit 0\n",
    "sleep": 'read -r u x < "$SB_LAB_ROOT/proc/uptime"; echo "$((u + $1)) 0" > "$SB_LAB_ROOT/proc/uptime.$$"\n'
             '/bin/mv "$SB_LAB_ROOT/proc/uptime.$$" "$SB_LAB_ROOT/proc/uptime"; /bin/sleep 0.01\n',
    "id": 'if [ "$1 $2" = "-u pi" ]; then echo "$PI_UID"; else echo "$MY_UID"; fi\n',
    "logger": 'echo "logger $*" >> "$LOG"\n',
    "pgrep": 'exit "$PGREP_RC"\n',
    "ss": 'case "$*" in $SS_FAILS) exit 1 ;; *"sport = "*) echo "$SS_HELPER" ;; *-Hunap*) echo "$SS_UDP" ;; '
          '*) echo "$SS_TCP" ;; esac\n',
    "journalctl": 'printf "%s\\n" "$MARKS"\nexit "$JOURNAL_RC"\n',
}
for _t in REAL:
    STUBS[_t] = 'exec "%s" "$@"\n' % (sys.executable if _t == "python3" else shutil.which(_t))


def stub_dir(made=[]):
    """The stand-ins, written once a process: macOS checks every new executable, one after the other."""
    if not made:
        made.append(tempfile.mkdtemp())
        atexit.register(shutil.rmtree, made[0], True)
        for tool, body in STUBS.items():
            p = os.path.join(made[0], tool)
            with open(p, "w") as f:
                f.write("#!/bin/sh\n(\n%s)\nrc=$?\n%s" % (body, STEP))
            os.chmod(p, 0o755)
    return made[0]


def unit(argv):
    """The manager: one transient unit from systemd-run's arguments, to its end."""
    s, props, env, cmd = os.environ["S"], [], {}, []
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "-p":
            props.append(args.pop(0).split("=", 1))
        elif a.startswith("--setenv="):
            k, v = a[9:].split("=", 1)
            env[k] = v
        elif not a.startswith("--"):
            cmd = [a] + args
            break
    e = {k: v for k, v in os.environ.items() if not k.startswith("STEP_")}
    e.update(env)
    log = open(os.path.join(s, "journal"), "a")

    def put(state):
        with open(os.path.join(s, W + ".new"), "w") as f:
            f.write(state + "\n")
        os.rename(os.path.join(s, W + ".new"), os.path.join(s, W))

    def lines(which, **more):
        """That property's commands in turn; the first to fail ends them, unless it is marked "-"."""
        for k, v in props:
            if k == which:
                rc = subprocess.call(shlex.split(v.lstrip("-").replace("/bin/systemctl", "systemctl")),
                                     env=dict(e, **more), stdout=log, stderr=log)
                if rc and not v.startswith("-"):
                    return False
        return True
    main, stop, result = os.path.join(s, "main"), os.path.join(s, "stop"), "success"
    with open(os.environ["LOG"], "a") as f:
        f.write("accepted\n")
    if lines("ExecStartPre"):
        with open(os.path.join(s, D)) as f:
            if f.read().strip() == "active":
                with open(os.environ["LOG"], "a") as g:
                    g.write("BOTH\n")
        p = subprocess.Popen(["/bin/sleep", os.environ.get("MAIN_S", "1000")])
        with open(main, "w") as f:
            f.write("%d" % p.pid)
        with open(os.path.join(s, "cmd"), "w") as f:
            f.write(" ".join(cmd))
        put("active")
        end = time.time() + float(dict(props).get("RuntimeMaxSec", 1e9))
        life = time.time() + 600        # a test that was itself killed leaves nothing for long
        while p.poll() is None and not os.path.exists(stop):
            if time.time() > life:
                p.kill()
            if time.time() > end:
                result = "timeout"
                break
            time.sleep(0.02)
        put("deactivating")
        if p.poll() is None:
            p.kill()
        p.wait()
        os.remove(main)
    else:
        result = "exit-code"
        put("deactivating")
    lines("ExecStopPost", SERVICE_RESULT=result)
    if os.path.exists(stop):
        os.remove(stop)
    put("inactive")
    os._exit(0)


def systemd_run(argv):
    s = os.environ["S"]
    with open(os.environ["LOG"], "a") as f:
        f.write("systemd-run %s\n" % " ".join(argv))
    if os.environ.get("NO_WRAPPER"):
        return 1
    with open(os.path.join(s, W), "w") as f:
        f.write("activating\n")
    if os.fork() == 0:                          # PID 1's side: nothing that kills the caller reaches it
        os.setsid()
        for fd in range(3, 20):
            try:
                os.close(fd)
            except OSError:
                pass
        null = os.open(os.devnull, os.O_RDWR)
        for fd in range(3):
            os.dup2(null, fd)
        unit(argv)
    while True:
        with open(os.path.join(s, W)) as f:
            st = f.read().strip()
        if st not in ("activating", ""):
            return 0 if os.path.exists(os.path.join(s, "main")) or st == "active" else 1
        time.sleep(0.02)


class Pi(object):
    """opts: active (the wrapper runs), dreampi (its state), env (dreampi's Environment), left/hard (the wrapper's
    limits, s from now), ss_helper, ss_tcp, ss_udp (ss output), ss_fails (a pattern), procs {pid: command line, ""
    for a zombie}, marks (journal lines), uid, locked, hang (a unit whose stop hangs), ctl (a live setting), fails
    (dreampi.service's starts that fail), dies (its first start ends after 3 looks), and any variable of the stand-ins above (NO_WRAPPER, MAIN_S ...)."""

    def __init__(self, case, **o):
        self.d = d = tempfile.mkdtemp()
        self.dir, self.log = os.path.join(d, "lab"), os.path.join(d, "calls")
        self.s, self.root, self.bin = os.path.join(d, "units"), os.path.join(d, "root"), stub_dir()
        for p in (self.s, self.root):
            os.mkdir(p)
        case.addCleanup(shutil.rmtree, d, True)
        case.addCleanup(self.end)
        open(self.log, "w").close()
        self.put(self.root + "/proc/uptime", "1000 2000\n")
        self.put(os.path.join(self.s, "fails"), "%s\n" % o.get("fails", 0))
        if o.get("dies"):
            self.put(os.path.join(self.s, "dies"), "2\n")
        w = bool(o.get("active"))
        self.put(os.path.join(self.s, W), "inactive\n")
        self.put(os.path.join(self.s, D), "%s\n" % o.get("dreampi", "active"))
        procs = o.get("procs") or {}
        for u in (W, D):
            self.put(self.root + "/sys/fs/cgroup/%s/system.slice/%s/cgroup.procs" % (o.get("cgroup", "."), u),
                     "".join("%d\n" % p for p in sorted(procs)))
        for p, cmd in procs.items():
            self.put(self.root + "/proc/%d/stat" % p, "%d (a b) %s 1 100 100 0\n" % (p, "S" if cmd else "Z"))
            self.put(self.root + "/proc/%d/cmdline" % p, "\0".join(cmd.split()) + ("\0" if cmd else ""))
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], S=self.s, LOG=self.log,
                        SB_LAB_DIR=self.dir, SB_LAB_STOP_S="1", SB_LAB_ROOT=self.root, PYTHONDONTWRITEBYTECODE="1",
                        SB_PLAY_PYTHON=os.path.join(self.bin, "python3"), UNIT_ENV=o.get("env", ""),
                        HANG=o.get("hang", "none"), PI_UID=str(os.getuid()), MY_UID=str(o.get("uid", 0)),
                        PGREP_RC=str(o.get("pgrep", 1)), SS_FAILS=o.get("ss_fails", "none"),
                        SS_HELPER=o.get("ss_helper", ""), SS_UDP=o.get("ss_udp", ""), SS_TCP=o.get("ss_tcp", ""),
                        MARKS="\n".join(o.get("marks", ["INFO <LISTENING>"])), JOURNAL_RC=str(o.get("journal_rc", 0)))
        self.env.update({k: str(v) for k, v in o.items() if k.isupper()})
        self.lock = None
        if o.get("locked"):
            import fcntl
            self.lock = open(self.dir + ".lock", "w")
            fcntl.flock(self.lock, fcntl.LOCK_EX)
        if w:
            hang, self.env["HANG"] = self.env["HANG"], "none"
            rc, _ = self.run("dreampi_lab.sh", "start", "600")
            assert rc == 0, self.out
            self.env["HANG"] = hang
            up = int(self.read(self.root + "/proc/uptime").split()[0])
            self.put(self.dir + "/end", "%d %d\n" % (up + o.get("left", 600), up + o.get("hard", 2400)))
        if o.get("ctl"):
            import play_modem
            if not os.path.isdir(self.dir):
                os.mkdir(self.dir)
            play_modem.write(os.path.join(self.dir, "ctl.json"), play_modem.ctl(o["ctl"], time.time() + 60))

    def end(self):
        if self.lock:
            self.lock.close()
        if self.state(W) not in ("inactive", "failed"):
            self.put(os.path.join(self.s, "stop"), "")
        self.wait(lambda: self.state(W) in ("inactive", "failed"))

    def broken(self, tool, how, when="*"):
        """tool fails from now on, for the arguments that match when: an exit code, "killed", "parent" (it takes the
        shell that runs it along), or "empty" (exit 0, says nothing)."""
        b = os.path.join(self.d, "broken")
        self.put(os.path.join(b, tool), "#!/bin/sh\ncase \"$*\" in %s) %s ;; esac\nexec %s \"$@\"\n" % (
            when, {"killed": "kill -9 $$", "parent": "kill -9 $PPID; exit 1", "empty": "exit 0"}.get(
                how, "exit %s" % how), os.path.join(self.bin, tool)))
        os.chmod(os.path.join(b, tool), 0o755)
        self.env["PATH"] = b + os.pathsep + self.env["PATH"]

    def put(self, path, text):
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            f.write(text)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def calls(self):
        got = self.read(self.log).splitlines()
        open(self.log, "w").close()
        return got

    def wait(self, cond, most=20):
        end = time.time() + most
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.02)
        return False

    def run(self, script, *args, **env):
        """(exit code, the logged calls); the output in self.out."""
        with tempfile.TemporaryFile("w+") as out:
            p = subprocess.Popen(["sh", os.path.join(LAB, script)] + list(args), env=dict(self.env, **env), stdout=out,
                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            rc = p.wait(90)
            out.seek(0)
            self.out = out.read()
        return rc, self.calls()

    def step(self, at, how, script, *args):
        """The script killed with -9 after its at-th command (0: never); the commands counted."""
        steps = os.path.join(self.d, "steps")
        for p in (steps, steps + ".pid"):
            if os.path.exists(p):
                os.remove(p)
        self.put(steps, "")
        with open(os.path.join(self.d, "step.out"), "w") as out:
            p = subprocess.Popen(["/bin/sh", "-c", 'while [ ! -s "$STEP_LOG.pid" ]; do :; done; exec /bin/sh "$@"', "x",
                                  os.path.join(LAB, script)] + list(args),
                                 env=dict(self.env, STEP_LOG=steps, STEP_AT=str(at), STEP_HOW=how), stdout=out,
                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
            self.put(steps + ".tmp", "%d\n" % p.pid)
            os.rename(steps + ".tmp", steps + ".pid")
            p.wait(90)

        def over():                             # an orphan of the script may still be at work
            try:
                os.killpg(p.pid, 0)
            except OSError:
                return self.state(W) in ("active", "inactive", "failed")
            return False
        assert self.wait(over), "an orphan never ended"
        self.out = self.read(os.path.join(self.d, "step.out"))
        return self.read(steps).splitlines()

    def state(self, u):
        return self.read(os.path.join(self.s, u)).strip()

    def kill_main(self):
        os.kill(int(self.read(os.path.join(self.s, "main"))), signal.SIGKILL)

    def ctl(self):
        try:
            return json.loads(self.read(os.path.join(self.dir, "ctl.json")))
        except (OSError, IOError):
            return None


if __name__ == "__main__":
    sys.exit(systemd_run(sys.argv[2:]))
