#!/usr/bin/env python3
"""rig/hw/hwswitch.sh against a stand-in DreamPi: a folder tree with the helper's unit, its drop-ins, the helper's
folder and a /proc, and stand-ins for systemctl, systemd-run, journalctl, sudo, python3 and id, first in PATH.

The stand-in systemctl goes by the tree as systemd would: a drop-in counts only after daemon-reload, drop-ins are read
in name order, an empty ExecStart= resets. Its restart "starts" what the loaded unit says: the updater's line starts
the normal helper, any other line the file it names; the helper it started is a /proc entry, a status file and, only
when the loaded unit has the remote pad's setting, a ctl socket. So a drop-in that would not work is seen by the tests.
Nothing here has run on a DreamPi. HWSWITCH_SCRIPT names another copy of the script (mutation checks)."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get("HWSWITCH_SCRIPT") or os.path.join(os.path.dirname(HERE), "hwswitch.sh")
BASH = shutil.which("bash")
UNIT = "aether-sbhelper"
ARGS = "--host 127.0.0.1 --port 20011 --udp-port 20011 --room -1 --web-port 7926 --web-host auto --keep-line 60"
RUNTIME = ("proc/", "home/pi/aether-sbhelper/sbhelper_status.json", "home/pi/aether-sbhelper/sbhelper_ctl.sock")
CHANGING = ("daemon-reload", "restart", "stop", "start", "reset-failed", "systemd-run", "enable", "disable", "mask")

SHIMS = {
    "systemctl": r'''#!/bin/sh
S=$SHIM_DIR; R=$HWSWITCH_ROOT; D=$R/home/pi/aether-sbhelper; UD=$R/etc/systemd/system
echo "systemctl $*" >> "$S/log"
quiet=0; [ "$1" != is-active ] || [ "$2" != --quiet ] || { quiet=1; set -- is-active "$3"; }
loaded() {     # the unit as systemd would read it now: base file, then drop-ins by name
    u=$1; exec_=""; env_=""
    for f in "$UD/$u.service" "$UD/$u.service.d"/*.conf; do
        [ -f "$f" ] || continue
        while IFS= read -r line; do
            case "$line" in
                ExecStart=) exec_="" ;;
                ExecStart=*) exec_=${line#ExecStart=} ;;
                Environment=*) env_="$env_ ${line#Environment=}" ;;
            esac
        done < "$f"
    done
    printf '%s\n' "$exec_" > "$S/loaded.$u.exec"; printf '%s\n' "$env_" > "$S/loaded.$u.env"
}
kill_helper() { [ ! -f "$S/pid" ] || rm -rf "$R/proc/$(cat "$S/pid")"; rm -f "$S/pid" "$D/sbhelper_ctl.sock"; }
start_helper() {
    n=$(($(cat "$S/restarts" 2>/dev/null || echo 0) + 1)); echo "$n" > "$S/restarts"
    kill_helper
    case " $(cat "$S/fail_restarts" 2>/dev/null) " in *" $n "*) echo failed > "$S/state.$1"; return 0 ;; esac
    e=$(cat "$S/loaded.$1.exec"); v=$(cat "$S/loaded.$1.env")
    case "$e" in
        *"aether_service.py run -- "*) e="/usr/bin/python3 -u $D/sbhelper.py ${e#* run -- }" ;;
    esac
    pid=$((1000 + n)); echo "$pid" > "$S/pid"; mkdir -p "$R/proc/$pid"
    # shellcheck disable=SC2086
    printf '%s\0' $e > "$R/proc/$pid/cmdline"
    # shellcheck disable=SC2086
    printf '%s\0' PATH=/usr/bin $v > "$R/proc/$pid/environ"
    printf '{"state": "%s", "version": 8, "pid": %s, "t": 1797992196.85}' \
        "$(cat "$S/next_state" 2>/dev/null || echo idle)" "$pid" > "$D/sbhelper_status.json"
    dbg=0
    case " $v " in *" SBHELPER_DEBUG_REMOTE=1 "*) dbg=1 ;; esac
    case " $e " in *" --debug-remote "*) dbg=1 ;; esac
    [ "$dbg" = 0 ] || [ -f "$S/no_ctl" ] || : > "$D/sbhelper_ctl.sock"
    echo "Dec 23 10:00:0$n dreampi python3[$pid]: 2026-12-23 10:00:0$n,100 sbhelper INFO version 8 listening on" \
        "127.0.0.1:20011 pid $pid" >> "$S/journal.$1"
    [ -f "$S/no_page" ] || echo "Dec 23 10:00:0$n dreampi python3[$pid]: 2026-12-23 10:00:0$n,200 sbhelper INFO" \
        "companion page on http://dreampi.test:7926/ (anyone on this home network can open it)" >> "$S/journal.$1"
    echo active > "$S/state.$1"
}
case "$1" in
    daemon-reload) loaded aether-sbhelper ;;
    restart) start_helper "$2" ;;
    stop) [ "$2" != aether-sbhelper ] || kill_helper; echo inactive > "$S/state.$2" ;;
    reset-failed) ;;
    is-active) st=$(cat "$S/state.$2" 2>/dev/null || echo inactive)
        [ "$quiet" = 1 ] || echo "$st"; [ "$st" = active ] ;;
    show) u=$5; e=$(cat "$S/loaded.$u.exec")
        echo "{ path=${e%% *} ; argv[]=$e ; ignore_errors=no ; start_time=[n/a] ; stop_time=[n/a] ; pid=0 ;" \
            "code=(null) ; status=0/0 }" ;;
    --version) echo "systemd $(cat "$S/sd_version" 2>/dev/null || echo 241) (stand-in)"; echo "+PAM +AUDIT" ;;
    *) echo "systemctl stand-in: unknown $*" >&2; exit 64 ;;
esac
''',
    "systemd-run": r'''#!/bin/sh
S=$SHIM_DIR
echo "systemd-run $*" >> "$S/log"
unit=""; out=""; w=""
for a in "$@"; do
    case "$a" in --unit=*) unit=${a#--unit=} ;; esac
    [ "$w" != --out ] || out=$a
    w=$a
done
[ ! -f "$S/run_fails" ] || exit 1
echo "$*" > "$S/run.$unit"
echo '{"what": "start", "by": "the stand-in driver"}' >> "$out"
if [ -f "$S/driver_dies" ]; then echo failed > "$S/state.$unit"; else echo active > "$S/state.$unit"; fi
echo "Dec 23 10:01:00 dreampi python3[2000]: the stand-in driver's own line" >> "$S/journal.$unit"
''',
    "journalctl": r'''#!/bin/sh
echo "journalctl $*" >> "$SHIM_DIR/log"
u=""; w=""
for a in "$@"; do [ "$w" != -u ] || u=$a; w=$a; done
cat "$SHIM_DIR/journal.$u" 2>/dev/null
exit 0
''',
    "sudo": r'''#!/bin/sh
echo "sudo $*" >> "$SHIM_DIR/log"
[ "$1" != -u ] || shift 2
[ "$1" != -- ] || shift
exec "$@"
''',
    "python3": r'''#!/bin/sh
echo "python3 $*" >> "$SHIM_DIR/log"
case " $* " in
    *" --help "*) [ ! -f "$SHIM_DIR/help_fails" ] ;;
    *" --check "*) [ ! -f "$SHIM_DIR/check_fails" ] ;;
    *" ctl --sock "*) [ -e "$4" ] && { echo "ok status"; echo "call: none"; } ||
        { echo "error: no helper with --debug-remote answers on $4"; exit 2; } ;;
    *) exit 64 ;;
esac
''',
    "id": '#!/bin/sh\nif [ -f "$SHIM_DIR/not_root" ]; then echo 1000; else echo 0; fi\n',
}


def posix(p):
    return p.replace("\\", "/")


def md5(data):
    return hashlib.md5(data).hexdigest()


def helper_text(name):
    return ("#!/usr/bin/env python3\n# the stand-in %s helper\nimport os\n"
            "DEBUG = os.environ.get(\"SBHELPER_DEBUG_REMOTE\") == \"1\"\n" % name).encode()


@unittest.skipUnless(BASH, "needs bash (Git Bash on Windows)")
class Switch(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="hwswitch")
        self.addCleanup(shutil.rmtree, self.t, True)
        self.root, self.shim = os.path.join(self.t, "root"), os.path.join(self.t, "shim")
        self.dest = os.path.join(self.root, "home", "pi", "aether-sbhelper")
        self.units = os.path.join(self.root, "etc", "systemd", "system")
        self.dropdir = os.path.join(self.units, UNIT + ".service.d")
        self.out = os.path.join(self.t, "fetched")
        os.makedirs(os.path.join(self.shim, "bin"))
        for name, body in SHIMS.items():
            self.write(os.path.join(self.shim, "bin", name), body)
            os.chmod(os.path.join(self.shim, "bin", name), 0o755)
        d = posix(self.dest)
        self.put("etc/systemd/system/%s.service" % UNIT,
                 "[Unit]\nDescription=Aether Online helper\n\n[Service]\nUser=pi\nWorkingDirectory=%s\n"
                 "ExecStart=/usr/bin/python3 -u %s/aether_service.py run -- %s\nRestart=on-failure\nRestartSec=5\n\n"
                 "[Install]\nWantedBy=multi-user.target\n" % (d, d, ARGS))
        self.put("etc/systemd/system/%s.service.d/hardening.conf" % UNIT,
                 "[Service]\nNoNewPrivileges=yes\nProtectSystem=strict\nReadWritePaths=%s\n" % d)
        self.base, self.kit, self.cand = helper_text("normal"), helper_text("first kit"), helper_text("candidate")
        for rel, body in (("sbhelper.py", self.base), ("aether_service.py", b"# the updater\n"),
                          ("sbhelper_state.json", b'{"id": "1026"}\n'), ("netlink_player.txt", b"PLAYER\n"),
                          ("kit1222/sbhelper.py", self.kit), ("kit1222/themes/aether.json", b"{}\n"),
                          ("hwtest/sbhelper.py", self.cand), ("hwtest/themes/aether.json", b"{}\n"),
                          ("hwtest/hwdrive.py", b"# the driver\n"), ("hwtest/hwswitch.sh", b"# this script\n"),
                          ("hwtest/plan.json", b'{"games": []}\n'), ("hwtest/tables/one.json", b"{}\n")):
            self.put("home/pi/aether-sbhelper/" + rel, body)
        self.kit_conf = ("[Service]\nExecStart=\nExecStart=/usr/bin/python3 -u %s/kit1222/sbhelper.py %s --player-file "
                         "%s/netlink_player.txt --state-file %s/sbhelper_state.json\n" % (d, ARGS, d, d))
        self.kit_on()

    # the stand-in
    def write(self, p, body):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(body if isinstance(body, bytes) else body.encode())

    def put(self, rel, body):
        self.write(os.path.join(self.root, *rel.split("/")), body)

    def flag(self, name, body=""):
        self.write(os.path.join(self.shim, name), body)

    def tool(self, *words):
        e = dict(os.environ, SHIM_DIR=posix(self.shim), HWSWITCH_ROOT=posix(self.root))
        e["PATH"] = os.path.join(self.shim, "bin") + os.pathsep + e["PATH"]
        r = subprocess.run([BASH, "-c", " ".join(words)], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout)

    def kit_on(self, on=True):
        """The DreamPi as it is before the session: the first kit's helper on (or the normal helper), running."""
        p = os.path.join(self.dropdir, "zz-kit1222.conf")
        if on:
            self.write(p, self.kit_conf)
        elif os.path.exists(p):
            os.remove(p)
        # never the real systemctl: the stand-in must be the one PATH finds
        self.tool('case "$(command -v systemctl)" in */shim/bin/systemctl) ;; *) echo "not the stand-in"; exit 9 ;;'
                  ' esac && systemctl daemon-reload && systemctl restart', UNIT)
        self.clear_log()
        self.write(os.path.join(self.shim, "journal." + UNIT), b"")     # older than any --since of a test

    def status(self, state):
        p = os.path.join(self.dest, "sbhelper_status.json")
        with open(p) as f:
            text = f.read()
        self.write(p, re.sub(r'"state": "[^"]*"', '"state": "%s"' % state, text))

    def clear_log(self):
        self.write(os.path.join(self.shim, "log"), b"")

    def log(self):
        with open(os.path.join(self.shim, "log")) as f:
            return f.read().splitlines()

    def changing(self):
        return [line for line in self.log() if any(re.search(r"^(systemctl )?%s\b" % w, line) for w in CHANGING)]

    def tree(self, runtime=True):
        """path -> md5 of every file in the stand-in DreamPi (and every empty folder); runtime=False leaves out what
        the running helper itself writes (its /proc entry, status file and socket)."""
        out = {}
        for d, dirs, files in os.walk(self.root):
            rel = posix(os.path.relpath(d, self.root)) + "/"
            if not runtime and rel.startswith(RUNTIME):
                continue
            if not dirs and not files:
                out[rel] = "empty folder"
            for f in files:
                if runtime or not (rel + f).startswith(RUNTIME):
                    with open(os.path.join(d, f), "rb") as fh:
                        out[rel + f] = md5(fh.read())
        return out

    def running(self):
        """The helper file the stand-in's running helper was started from, relative to the helper's folder."""
        with open(os.path.join(self.dest, "sbhelper_status.json")) as f:
            pid = re.search(r'"pid": (\d+)', f.read()).group(1)
        p = os.path.join(self.root, "proc", pid, "cmdline")
        if not os.path.exists(p):
            return None
        with open(p, "rb") as f:
            words = f.read().decode().split("\0")
        return [os.path.relpath(w, posix(self.dest)).replace("\\", "/") for w in words if w.endswith(".py")][0]

    def sw(self, *args, script=None, **env):
        e = dict(os.environ, SHIM_DIR=posix(self.shim), HWSWITCH_ROOT=posix(self.root), HWSWITCH_WAIT="2",
                 HWSWITCH_SETTLE="0", HWSWITCH_PYTHON="python3", HWSWITCH_LIMIT_S="16200")
        e["PATH"] = os.path.join(self.shim, "bin") + os.pathsep + e["PATH"]
        e.update(env)
        r = subprocess.run([BASH, posix(script or SCRIPT)] + list(args), env=e, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, timeout=300)
        r.last = (r.stdout.strip().splitlines() or [""])[-1]
        return r

    def on_args(self, helper="hwtest/sbhelper.py", md5_=None, tables=True):
        d = posix(self.dest)
        a = ["--helper", "%s/%s" % (d, helper), "--md5", md5_ or md5(self.cand), "--driver", d + "/hwtest",
             "--plan", d + "/hwtest/plan.json"]
        return a + (["--tables", d + "/hwtest/tables"] if tables else [])

    def on(self, *more, **env):
        return self.sw("on", *(self.on_args() + list(more)), **env)

    def off(self, *more, **env):
        return self.sw("off", "--out", posix(self.out), *more, **env)

    def assertRefused(self, r, before, word):
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(word, r.stdout)
        self.assertIn("NOT READY: nothing was changed", r.last)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])

    # look
    def test_look_changes_nothing_and_says_what_is_there(self):
        before = self.tree()
        r = self.sw("look")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])
        for want in ("unit %s: active" % UNIT, "kit1222/sbhelper.py", "running helper md5: " + md5(self.kit),
                     "normal helper md5:  " + md5(self.base), "an earlier test helper's drop-in: zz-kit1222.conf",
                     "our drop-in (zz-hwtest.conf): no", "remote pad (--debug-remote): no", "hardening.conf",
                     "free disk:", "aether_service.py run -- " + ARGS, "  player: PLAYER\n"):
            self.assertIn(want, r.stdout)
        self.assertIn("DreamPi now: idle", r.last)

    def test_look_says_not_idle_in_a_call_and_sees_our_switch(self):
        self.assertEqual(self.on().returncode, 0)
        self.status("in call")
        before = self.tree()
        self.clear_log()
        r = self.sw("look")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("DreamPi now: NOT idle (status file: in call)", r.last)
        self.assertIn("our drop-in (zz-hwtest.conf): yes", r.stdout)
        self.assertIn("remote pad (--debug-remote): yes (environment)", r.stdout)
        self.assertIn("running helper md5: " + md5(self.cand), r.stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])

    def test_it_wants_root(self):
        self.flag("not_root")
        before = self.tree()
        for args in (["look"], ["on"] + self.on_args(), ["off", "--out", posix(self.out)]):
            r = self.sw(*args)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("run it with sudo", r.stdout)
        self.assertEqual(self.tree(), before)

    # on: the refusals
    def test_on_refuses_in_a_call_or_a_game(self):
        for state in ("in call", "in game", ""):
            self.status(state)
            before = self.tree()
            self.assertRefused(self.on(), before, "a call or game is on")

    def test_on_refuses_an_empty_helper_file(self):
        self.put("home/pi/aether-sbhelper/hwtest/sbhelper.py", b"")
        before = self.tree()
        self.assertRefused(self.sw("on", *self.on_args(md5_=md5(b""))), before, "missing or empty")

    def test_on_refuses_a_helper_file_with_cr_bytes(self):
        body = self.cand.replace(b"\n", b"\r\n")
        self.put("home/pi/aether-sbhelper/hwtest/sbhelper.py", body)
        before = self.tree()
        self.assertRefused(self.sw("on", *self.on_args(md5_=md5(body))), before, "CR bytes")

    def test_on_refuses_another_md5(self):
        before = self.tree()
        self.assertRefused(self.sw("on", *self.on_args(md5_=md5(self.base))), before, "wrong file")
        self.put("home/pi/aether-sbhelper/hwtest/sbhelper.py", self.cand[:-1])     # a short copy
        before = self.tree()
        self.assertRefused(self.on(), before, "wrong file")

    def test_on_refuses_a_helper_without_the_remote_pads_setting(self):
        body = self.cand.replace(b"SBHELPER_DEBUG_REMOTE", b"SBHELPER_OTHER")
        self.put("home/pi/aether-sbhelper/hwtest/sbhelper.py", body)
        before = self.tree()
        self.assertRefused(self.sw("on", *self.on_args(md5_=md5(body))), before, "no SBHELPER_DEBUG_REMOTE line")

    def test_on_refuses_what_would_not_run(self):
        os.remove(os.path.join(self.dest, "hwtest", "themes", "aether.json"))
        before = self.tree()
        self.assertRefused(self.on(), before, "themes/aether.json is missing")
        self.put("home/pi/aether-sbhelper/hwtest/themes/aether.json", b"{}\n")
        for flag, word in (("help_fails", "does not run here"), ("check_fails", "refuses the plan")):
            self.flag(flag)
            before = self.tree()
            self.assertRefused(self.on(), before, word)
            os.remove(os.path.join(self.shim, flag))
        self.put("home/pi/aether-sbhelper/hwtest/hwdrive.py", b"")
        before = self.tree()
        self.assertRefused(self.on(), before, "hwdrive.py is missing or empty")

    def test_on_refuses_a_drop_in_it_does_not_know(self):
        self.put("etc/systemd/system/%s.service.d/zz-other.conf" % UNIT, "[Service]\nExecStart=\nExecStart=/bin/x\n")
        before = self.tree()
        self.assertRefused(self.on(), before, "zz-other.conf")

    def test_a_dreampi_whose_own_drop_in_sets_the_arguments_keeps_them(self):
        """A drop-in of the DreamPi's own (another UDP port, one more option) is what its helper really runs with."""
        d = posix(self.dest)
        args2 = ARGS.replace("--udp-port 20011", "--udp-port 20012") + " --agent-notes"
        self.put("etc/systemd/system/%s.service.d/udp20012.conf" % UNIT, "[Service]\nExecStart=\nExecStart="
                 "/usr/bin/python3 -u %s/aether_service.py run -- %s\n" % (d, args2))
        self.kit_on()
        before = self.tree(runtime=False)
        r = self.on()
        self.assertEqual(r.last, "hwswitch: READY", r.stdout)
        with open(os.path.join(self.dropdir, "zz-hwtest.conf")) as f:
            conf = f.read()
        self.assertIn("hwtest/sbhelper.py %s --player-file" % args2, conf)
        self.assertEqual(self.off().last, "hwswitch: DONE")
        self.assertEqual(self.tree(runtime=False), before)

    def test_a_drop_in_that_starts_the_helper_itself_gives_its_arguments_once(self):
        d = posix(self.dest)
        self.kit_on(False)
        self.put("etc/systemd/system/%s.service.d/direct.conf" % UNIT, "[Service]\nExecStart=\nExecStart="
                 "/usr/bin/python3 -u %s/sbhelper.py %s --agent-notes --player-file %s/netlink_player.txt "
                 "--state-file %s/sbhelper_state.json\n" % (d, ARGS, d, d))
        self.kit_on(False)
        r = self.on()
        self.assertEqual(r.last, "hwswitch: READY", r.stdout)
        with open(os.path.join(self.dropdir, "zz-hwtest.conf")) as f:
            conf = f.read()
        self.assertIn("hwtest/sbhelper.py %s --agent-notes --player-file" % ARGS, conf)
        self.assertEqual(conf.count("--player-file"), 1)
        self.assertEqual(conf.count("--state-file"), 1)

    def test_on_refuses_a_unit_whose_arguments_do_not_read(self):
        self.put("etc/systemd/system/%s.service" % UNIT, "[Service]\nUser=pi\nExecStart=/usr/bin/python3 -u /x.py\n")
        before = self.tree()
        self.assertRefused(self.on(), before, "arguments did not read")

    # on
    def test_on_starts_the_candidate_with_the_units_arguments_and_the_driver(self):
        r = self.on()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.last, "hwswitch: READY")
        d = posix(self.dest)
        with open(os.path.join(self.dropdir, "zz-hwtest.conf"), "rb") as f:
            conf = f.read().decode()
        self.assertEqual(conf, "[Service]\nEnvironment=SBHELPER_DEBUG_REMOTE=1\nExecStart=\nExecStart=python3 -u "
                         "%s/hwtest/sbhelper.py %s --player-file %s/netlink_player.txt --state-file "
                         "%s/sbhelper_state.json\n" % (d, ARGS, d, d))
        self.assertEqual(self.running(), "hwtest/sbhelper.py")
        self.assertTrue(os.path.exists(os.path.join(self.dest, "sbhelper_ctl.sock")))
        self.assertFalse(os.path.exists(os.path.join(self.dropdir, "zz-kit1222.conf")))
        with open(os.path.join(self.dropdir, "zz-kit1222.conf.hwtest-off")) as f:
            self.assertEqual(f.read(), self.kit_conf)
        with open(os.path.join(self.units, UNIT + ".service")) as f:
            self.assertIn("aether_service.py run -- " + ARGS, f.read())       # the unit's own file: as it was
        log = self.log()
        self.assertLess(log.index("systemctl daemon-reload"), log.index("systemctl restart " + UNIT))
        with open(os.path.join(self.shim, "run.aether-hwdrive")) as f:
            run = f.read().strip()
        self.assertEqual(run, "--unit=aether-hwdrive --collect -p User=pi -p RuntimeMaxSec=16200 -p WorkingDirectory="
                         "%s/hwtest python3 -u %s/hwtest/hwdrive.py --plan %s/hwtest/plan.json --page "
                         "http://dreampi.test:7926 --sock %s/sbhelper_ctl.sock --out %s/hwtest-results/hwdrive.jsonl "
                         "--tables %s/hwtest/tables" % (d, d, d, d, d, d))
        self.assertIn("was running: %s/kit1222/sbhelper.py md5 %s" % (d, md5(self.kit)), r.stdout)
        self.assertIn("running now: %s/hwtest/sbhelper.py md5 %s (asked for %s)" % (d, md5(self.cand), md5(self.cand)),
                      r.stdout)
        with open(os.path.join(self.dropdir, "zz-hwtest.state")) as f:
            state = f.read()
        for want in ("orig_md5=" + md5(self.kit), "base_md5=" + md5(self.base), "new_md5=" + md5(self.cand),
                     "kit_moved=zz-kit1222.conf", "made_dropdir=0", "made_results=1"):
            self.assertIn(want, state)

    def test_on_whose_login_is_lost_goes_on_to_a_whole_state(self):
        """A dropped login closes the script's output; the next line it prints must not end it half way."""
        e = dict(os.environ, SHIM_DIR=posix(self.shim), HWSWITCH_ROOT=posix(self.root), HWSWITCH_WAIT="2",
                 HWSWITCH_SETTLE="0", HWSWITCH_PYTHON="python3")
        e["PATH"] = os.path.join(self.shim, "bin") + os.pathsep + e["PATH"]
        p = subprocess.Popen([BASH, "-c", '"$0" "$@" 2>&1 | true', BASH, posix(SCRIPT), "on"] + self.on_args(), env=e)
        p.wait(timeout=300)
        self.assertTrue(os.path.exists(os.path.join(self.shim, "run.aether-hwdrive")), self.log())
        self.assertEqual(self.running(), "hwtest/sbhelper.py")
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")

    def test_an_old_systemd_gets_the_driver_without_the_option_it_does_not_know(self):
        self.flag("sd_version", "232")
        r = self.on()
        self.assertEqual(r.last, "hwswitch: READY", r.stdout)
        with open(os.path.join(self.shim, "run.aether-hwdrive")) as f:
            run = f.read()
        self.assertTrue(run.startswith("--unit=aether-hwdrive -p User=pi -p RuntimeMaxSec=16200 "), run)
        self.assertIn("systemd 232", r.stdout)
        self.assertIn("systemd 232", self.sw("look").stdout)

    def test_on_takes_a_page_address_when_the_journal_has_none(self):
        self.flag("no_page")
        r = self.on("--page", "http://other.test:7926")
        self.assertEqual(r.last, "hwswitch: READY", r.stdout)
        with open(os.path.join(self.shim, "run.aether-hwdrive")) as f:
            self.assertIn("--page http://other.test:7926 ", f.read())

    def test_on_then_off_leaves_the_dreampi_as_it_was(self):
        before, all_before = self.tree(runtime=False), self.tree()
        self.assertEqual(self.on().last, "hwswitch: READY")
        self.assertNotEqual(self.tree(runtime=False), before)
        self.clear_log()
        r = self.off()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.last, "hwswitch: DONE")
        self.assertEqual(self.tree(runtime=False), before)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")
        self.assertFalse(os.path.exists(os.path.join(self.dest, "sbhelper_ctl.sock")))
        self.assertEqual(sorted(k for k in self.tree() if k not in all_before and not k.startswith("proc/")), [])
        self.assertIn("running now: %s/kit1222/sbhelper.py md5 %s; recorded before 'on': %s; normal helper: %s"
                      % (posix(self.dest), md5(self.kit), md5(self.kit), md5(self.base)), r.stdout)
        self.assertEqual(sorted(os.listdir(self.out)), ["driver.journal.txt", "helper.journal.txt", "hwdrive.jsonl",
                                                        "hwswitch.record.txt", "sbhelper_state.before.json"])
        with open(os.path.join(self.out, "hwdrive.jsonl")) as f:
            self.assertIn("the stand-in driver", f.read())
        with open(os.path.join(self.out, "helper.journal.txt")) as f:
            self.assertIn("companion page on", f.read())
        log = self.log()
        self.assertLess(log.index("systemctl stop aether-hwdrive"), log.index("systemctl restart " + UNIT))
        since = [line for line in log if line.startswith("journalctl -u %s --since" % UNIT)][-1]
        self.assertRegex(since, r"--since \d{4}-\d\d-\d\d \d\d:\d\d:\d\d -o short --no-pager$")

    def test_on_then_off_on_a_dreampi_with_the_normal_helper_and_no_drop_ins(self):
        self.kit_on(False)
        os.remove(os.path.join(self.dropdir, "hardening.conf"))
        os.rmdir(self.dropdir)
        before = self.tree(runtime=False)
        r = self.on()
        self.assertEqual(r.last, "hwswitch: READY", r.stdout)
        self.assertIn("was running: %s/sbhelper.py md5 %s" % (posix(self.dest), md5(self.base)), r.stdout)
        self.assertEqual(self.running(), "hwtest/sbhelper.py")
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.tree(runtime=False), before)
        self.assertEqual(self.running(), "sbhelper.py")

    def test_off_works_with_the_driver_dead(self):
        before = self.tree(runtime=False)
        self.assertEqual(self.on().last, "hwswitch: READY")
        self.write(os.path.join(self.shim, "state.aether-hwdrive"), "failed\n")
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.tree(runtime=False), before)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")

    def test_off_works_with_the_helper_dead_in_a_game(self):
        before = self.tree(runtime=False)
        self.assertEqual(self.on().last, "hwswitch: READY")
        self.status("in game")
        self.tool("systemctl stop", UNIT)
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertIn("the helper that wrote the status file is gone", r.stdout)
        self.assertEqual(self.tree(runtime=False), before)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")

    def test_on_twice_does_not_stack_and_off_still_restores_the_original(self):
        before = self.tree(runtime=False)
        self.assertEqual(self.on().last, "hwswitch: READY")
        during = self.tree()
        self.clear_log()
        r = self.on()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("already on", r.stdout)
        self.assertEqual(self.tree(), during)
        self.assertEqual(self.changing(), [])
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.tree(runtime=False), before)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")

    def test_off_refuses_in_a_call_or_a_game(self):
        self.assertEqual(self.on().last, "hwswitch: READY")
        for state in ("in call", "in game"):
            self.status(state)
            before = self.tree()
            self.clear_log()
            r = self.off()
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertEqual(r.last, "hwswitch: NOT DONE")
            self.assertIn("a call or game is on", r.stdout)
            self.assertEqual(self.tree(), before)
            self.assertEqual(self.changing(), [])
            self.assertFalse(os.path.exists(self.out))
        r = self.off("--even-if-not-idle")
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)

    def test_off_without_on_changes_nothing(self):
        before = self.tree()
        r = self.off()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(r.last, "hwswitch: NOT DONE")
        self.assertIn("nothing to undo", r.stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])

    def test_off_can_leave_the_first_kit_off(self):
        self.assertEqual(self.on().last, "hwswitch: READY")
        r = self.off("--keep-kit-off")
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.running(), "sbhelper.py")
        self.assertIn("running now: %s/sbhelper.py md5 %s" % (posix(self.dest), md5(self.base)), r.stdout)
        self.assertEqual(sorted(os.listdir(self.dropdir)), ["hardening.conf", "zz-kit1222.conf.hwtest-off"])

    def test_off_says_not_done_when_the_helper_does_not_come_back(self):
        self.assertEqual(self.on().last, "hwswitch: READY")
        self.flag("fail_restarts", "3 4")
        r = self.off()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(r.last, "hwswitch: NOT DONE")
        self.assertTrue(os.path.exists(os.path.join(self.dropdir, "zz-hwtest.state")))
        self.assertTrue(os.path.exists(os.path.join(self.out, "hwdrive.jsonl")))
        r = self.off()                                  # again, once the helper starts
        self.assertEqual(r.last, "hwswitch: NOT DONE")
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")

    # on: the roll-backs
    def assertRolledBack(self, r, before, word):
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(word, r.stdout)
        self.assertEqual(r.last, "hwswitch: NOT READY: rolled back, the DreamPi is as it was before")
        self.assertEqual(self.tree(runtime=False), before)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")
        with open(os.path.join(self.shim, "state.aether-hwdrive")) as f:
            self.assertNotEqual(f.read().strip(), "active")
        log = self.log()
        self.assertEqual(log[-1 - log[::-1].index("systemctl daemon-reload"):][1], "systemctl restart " + UNIT)

    def test_a_candidate_that_does_not_start_is_rolled_back(self):
        before = self.tree(runtime=False)
        self.flag("fail_restarts", "2")                 # the first restart was the stand-in's own start
        self.write(os.path.join(self.shim, "state.aether-hwdrive"), "inactive\n")
        self.assertRolledBack(self.on(), before, "the candidate did not start")

    def test_a_helper_whose_remote_pad_is_off_is_rolled_back(self):
        before = self.tree(runtime=False)
        self.flag("no_ctl")
        self.write(os.path.join(self.shim, "state.aether-hwdrive"), "inactive\n")
        self.assertRolledBack(self.on(), before, "does not answer")

    def test_a_driver_that_dies_at_once_is_rolled_back(self):
        before = self.tree(runtime=False)
        self.flag("driver_dies")
        self.assertRolledBack(self.on(), before, "the driver stopped")

    def test_a_driver_unit_that_does_not_start_is_rolled_back(self):
        before = self.tree(runtime=False)
        self.flag("run_fails")
        self.assertRolledBack(self.on(), before, "the driver's unit did not start")

    def test_no_page_address_is_rolled_back(self):
        before = self.tree(runtime=False)
        self.flag("no_page")
        self.assertRolledBack(self.on(), before, "page address did not show")

    def test_a_roll_back_that_fails_keeps_the_record_for_off(self):
        self.flag("fail_restarts", "2 3")
        r = self.on()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("ROLLBACK INCOMPLETE", r.last)
        self.assertTrue(os.path.exists(os.path.join(self.dropdir, "zz-hwtest.state")))
        self.assertTrue(os.path.exists(os.path.join(self.dropdir, "zz-kit1222.conf")))     # the files are back
        r = self.off()
        self.assertEqual(r.last, "hwswitch: DONE", r.stdout)
        self.assertEqual(self.running(), "kit1222/sbhelper.py")

    # dry run
    def test_dry_run_changes_nothing(self):
        before = self.tree()
        r = self.on("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.last, "hwswitch: DRY RUN: nothing was changed")
        for want in ("would: systemctl daemon-reload", "would: systemctl restart " + UNIT,
                     "would: systemd-run --unit=aether-hwdrive", "Environment=SBHELPER_DEBUG_REMOTE=1",
                     "would rename (kept for 'off'): zz-kit1222.conf"):
            self.assertIn(want, r.stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])
        self.status("in call")
        r = self.on("--dry-run")
        self.assertEqual(r.returncode, 1, r.stdout)     # the checks still run
        self.status("idle")
        self.assertEqual(self.on().last, "hwswitch: READY")
        before = self.tree()
        self.clear_log()
        r = self.off("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.last, "hwswitch: DRY RUN: nothing was changed")
        for want in ("would: systemctl stop aether-hwdrive", "would: rm -f", "would: mv -f",
                     "would: systemctl restart " + UNIT):
            self.assertIn(want, r.stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])
        self.assertFalse(os.path.exists(self.out))

    def test_usage(self):
        before = self.tree()
        for args in ([], ["bogus"], ["on"], ["on", "--helper", "/x"], ["off"], ["look", "more"],
                     ["on"] + self.on_args() + ["--what"]):
            r = self.sw(*args)
            self.assertEqual(r.returncode, 2, (args, r.stdout))
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.changing(), [])


class Files(unittest.TestCase):
    def test_the_two_files_are_fit_for_the_public_repo(self):
        banned = ["x" + "band", "cata" + "pult", r"\bd" + r"ts\b", r"\bh" + r"2h\b", "192" + r"\.168", "gar" + "y",
                  r"\bC:" + r"\\Users"]
        for p in (SCRIPT, os.path.abspath(__file__)):
            with open(p, "rb") as f:
                data = f.read()
            self.assertNotIn(b"\r", data, p)
            self.assertTrue(data.endswith(b"\n"), p)
            for n, line in enumerate(data.decode("utf-8").splitlines(), 1):
                self.assertLessEqual(len(line), 120, "%s:%d" % (p, n))
                for word in banned:
                    self.assertIsNone(re.search(word, line, re.I), "%s:%d has %s" % (p, n, word))


if __name__ == "__main__":
    unittest.main()


class NetPath(unittest.TestCase):
    """hwnetpath.sh on the same stand-in DreamPi: the normal helper put on the internet path and back."""

    SCRIPT = os.path.join(os.path.dirname(HERE), "hwnetpath.sh")
    STATE = {"id": "a1a1a1a1a1a1a1a1", "house": "internet", "house_ip": "203.0.113.9", "peers": {
        "b2b2b2b2b2b2b2b2": {"addr": ["10.0.0.2", 20012], "name": "BRAVO", "seen": 1.0, "token": "00",
                             "played": True},
        "c3c3c3c3c3c3c3c3": {"addr": ["203.0.113.50", 20011], "name": "CHARLIE", "seen": 2.0, "token": "00",
                             "played": False}}}

    def setUp(self):
        self.d = Switch("test_usage")
        self.d.setUp()
        self.addCleanup(self.d.doCleanups)
        self.d.kit_on(False)
        self.state = os.path.join(self.d.dest, "sbhelper_state.json")
        with open(self.state, "w") as f:
            json.dump(self.STATE, f)

    def run_it(self, *args):
        return self.d.sw(*args, HWNETPATH_PYTHON=posix(sys.executable), script=self.SCRIPT)

    def environ(self):
        with open(os.path.join(self.d.dest, "sbhelper_status.json")) as f:
            pid = re.search(r'"pid": (\d+)', f.read()).group(1)
        with open(os.path.join(self.d.root, "proc", pid, "environ"), "rb") as f:
            return f.read().decode().split("\0")

    def test_look_changes_nothing_and_names_the_private_peer(self):
        before = self.d.tree()
        r = self.run_it("look")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.d.tree(), before)
        self.assertEqual(self.d.changing(), [])
        self.assertIn("saved peer b2b2b2b2 BRAVO at 10.0.0.2:20012: PRIVATE (home network)", r.stdout)
        self.assertIn("other keys in the state file: house, house_ip", r.stdout)

    def test_internet_sets_the_helpers_environment_and_forgets_only_the_private_peer_and_home_puts_all_back(self):
        before = self.d.tree(runtime=False)
        r = self.run_it("internet")
        self.assertEqual(r.last, "hwnetpath: DONE", r.stdout)
        self.assertIn("SBHELPER_LAN_ADDR=127.0.0.1", self.environ())
        with open(self.state) as f:
            now = json.load(f)
        self.assertEqual(sorted(now["peers"]), ["c3c3c3c3c3c3c3c3"])
        self.assertEqual(now["id"], self.STATE["id"])
        self.assertEqual(self.d.running(), "sbhelper.py")                   # the normal helper, started again
        r = self.run_it("internet")                                         # again: the first copy is kept
        self.assertEqual(r.last, "hwnetpath: DONE", r.stdout)
        r = self.run_it("home")
        self.assertEqual(r.last, "hwnetpath: DONE", r.stdout)
        self.assertNotIn("SBHELPER_LAN_ADDR=127.0.0.1", self.environ())
        self.assertEqual(self.d.tree(runtime=False), before)

    def test_it_refuses_in_a_call_and_while_the_sessions_test_helper_is_on(self):
        self.d.status("in call")
        before = self.d.tree()
        r = self.run_it("internet")
        self.assertEqual((r.returncode, r.last), (1, "hwnetpath: NOT DONE"))
        self.assertEqual((self.d.tree(), self.d.changing()), (before, []))
        self.d.status("idle")
        self.d.put("etc/systemd/system/%s.service.d/zz-hwtest.state" % UNIT, "version=1\n")
        r = self.run_it("internet")
        self.assertIn("run its 'off' first", r.stdout)
        self.assertEqual(self.d.changing(), [])
