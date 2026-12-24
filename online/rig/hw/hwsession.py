#!/usr/bin/env python3
"""The PC's conductor of the hardware session: one command a step, each step's lines kept in RUN/session.log.

  python hwsession.py --config FILE preflight            what must be true before the cards are asked for
  python hwsession.py --config FILE card-in  ROOT CARD   trip 1 of a card (CARD: main or second)
  python hwsession.py --config FILE card-out ROOT CARD   trip 2 of a card: back as it was before trip 1
  python hwsession.py --config FILE pi STEP              STEP: stage (copy, look, dry run of "on"; changes no
                                                         unit), look, dry, on, off: one login a DreamPi, each
                                                         shown first and run only on "y"
  python hwsession.py --config FILE watch                the "look at both TVs now" prompts, while the games run
  python hwsession.py --config FILE read                 the result table from the fetched logs

FILE is JSON, kept on the PC beside the results, never in a repository (it names the DreamPis):
  run       the folder for this session's records (a fixed disk; not a synced folder)
  discs     the folder of made disc folders; discs_md5: the text file "MD5  FOLDER" of their Track 01
  expect    how many discs there must be (22)
  md5_file  one JSON file with the last word on what is tested: {"confirmed": true, "helper": MD5,
            "menu": {"autoboot.iso": MD5, "LAUNCHER.BIN": MD5}, "discs": {FOLDER: MD5 of its first track, ...}};
            when given, the pre-flight checks against it alone and the DreamPi logins name its helper md5
  menu      the folder with the menu to test: autoboot.iso and LAUNCHER.BIN (optional)
  kit       {"main": KITDIR, "second": KITDIR}: the test kit's own folder, for its undo
  helper    the helper file to test; helper_md5; stage: the folder sent to a DreamPi (the helper, its themes,
            hwdrive.py, hwswitch.sh, the tables)
  tables    the folder of press tables
  netpath_after_off  "internet": the off login then puts the normal helper on the internet path (hwnetpath.sh,
            sent in the same login from the stage folder); "home" for the way back
  driver_limit_s  seconds after which a DreamPi's driver unit is ended by systemd (default: the switch script's)
  lists_cmd the command that writes the card's lists after the discs went on ({root}, {card}, {run} are filled
            in); the list files are kept in RUN before it and put back at card-out
  leave_test_discs  true: card-out leaves the test's discs and lists on the card (default: the card ends as it
            was before trip 1, the test kit staying off)
  card_args more words for the card tool (a rehearsal on a folder copy: ["--rehearse-label", "AETHER"])
  pis       [{"name": "A", "ssh": ["-p", "PORT", "USER@HOST"], "page": "http://ADDR:7926", "plan": FILE}, ...]
            (two; the plan is that DreamPi's driver plan)
A card step runs the card visit tool (hwcard.py), which checks the label, takes the kit off first and never opens a
save; the menu's two files are swapped by this tool with the card's own kept in RUN and each copy read back.
No step logs into a DreamPi or writes a card without its own question first. Python 3.8+, standard library only."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MENU_FILES = (("autoboot.iso", "autoboot.iso"), ("LAUNCHER.BIN", "aether/LAUNCHER.BIN"))   # ours -> on the card
LISTS = ("LIBRARY.IDX", "GAMES.DB", "ART.PAK", "ONLINE.IDX", "ONLINE.MAN", "ONLINE.MD5", "TERMS.TXT")   # in /aether
MARKER = b"SBHELPER_DEBUG_REMOTE"
SYNCED = ("onedrive", "dropbox", "google drive")


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Session:
    def __init__(self, cfg, say=print, ask=input, run=None):
        self.c, self._say, self.ask, self.run_fn = cfg, say, ask, run or self._run
        self.run_dir = cfg["run"]
        self.final = None               # the md5 file: the last word on the helper, the menu's files and the discs
        if cfg.get("md5_file") and os.path.isfile(cfg["md5_file"]):
            with open(cfg["md5_file"], encoding="utf-8") as f:
                self.final = json.load(f)
            cfg["helper_md5"] = str(self.final.get("helper", "")).lower()
        os.makedirs(self.run_dir, exist_ok=True)
        self.log = os.path.join(self.run_dir, "session.log")

    def say(self, text=""):
        self._say(text)
        with open(self.log, "a", encoding="utf-8", newline="\n") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))

    def _run(self, words, **kw):
        """Run one command, its output on the screen and in the log; returns (exit code, text)."""
        env = dict(os.environ, PYTHONUNBUFFERED="1")    # a tool's lines show as they are printed, not at its end
        p = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                             errors="replace", env=env, **kw)
        out = []
        for line in p.stdout:
            out.append(line)
            self.say("    " + line.rstrip("\n"))
        p.stdout.close()
        return p.wait(), "".join(out)

    def cmd(self, words, **kw):
        self.say("> " + " ".join('"%s"' % w if " " in w else w for w in words))
        return self.run_fn(words, **kw)

    def yes(self, question):
        a = self.ask(question + " y/N: ").strip().lower()
        self.say("%s -> %r" % (question, a))
        return a == "y"

    def tool(self, name):
        return [sys.executable, os.path.join(HERE, name)]

    # -- before the cards are asked for --

    def preflight(self):
        c, rows = self.c, []

        def item(name, ok, how, note=""):
            rows.append((name, ok))
            self.say("%-9s %s%s\n          proof: %s" % ("READY" if ok else "NOT READY", name,
                                                         " (%s)" % note if note else "", how))

        if c.get("md5_file"):
            f = self.final or {}
            why = ("the file is missing" if self.final is None else "confirmed is not true" if f.get("confirmed")
                   is not True else "; ".join(k + " is empty" for k in ("helper", "menu", "discs") if not f.get(k)))
            item("the md5 file is filled in and confirmed", not why, c["md5_file"], why)
        low = os.path.abspath(self.run_dir).lower()
        item("the records folder is on this PC, not in a synced folder", not any(s in low for s in SYNCED),
             "run = %s" % self.run_dir)
        rc, _ = self.cmd(self.tool("quiet.py"))
        item("the PC is quiet", rc == 0, "quiet.py (exit %d)" % rc)
        bad, n = self.discs_bad()
        item("%d discs, each Track 01 as in the table" % c.get("expect", 22), not bad,
             "md5 of every Track 01 in %s against %s" % (c["discs"], c.get("md5_file") or c["discs_md5"]),
             "; ".join(bad[:4]) if bad else "%d checked" % n)
        h = c["helper"]
        data = b""
        if os.path.isfile(h):
            with open(h, "rb") as f:
                data = f.read()
        why = ("missing or empty" if not data else "CR bytes" if b"\r" in data else
               "no remote pad in it" if MARKER not in data else
               "md5 %s" % hashlib.md5(data).hexdigest() if hashlib.md5(data).hexdigest() != c["helper_md5"] else "")
        item("the helper to test is the named file", not why, "md5 of %s = %s, no CR" % (h, c["helper_md5"]), why)
        stage, miss = c["stage"], []
        for rel in ("sbhelper.py", "themes/aether.json", "hwdrive.py", "hwswitch.sh"):
            p = os.path.join(stage, *rel.split("/"))
            if not os.path.isfile(p) or not os.path.getsize(p):
                miss.append(rel)
            elif rel != "themes/aether.json" and b"\r" in open(p, "rb").read():
                miss.append(rel + " has CR bytes")
        if not miss and md5_file(os.path.join(stage, "sbhelper.py")) != c["helper_md5"]:
            miss.append("sbhelper.py is not the named helper")
        if not miss and md5_file(os.path.join(stage, "hwdrive.py")) != md5_file(os.path.join(HERE, "hwdrive.py")):
            miss.append("hwdrive.py is not this checkout's")
        item("the folder for the DreamPis is whole", not miss, "files of %s" % stage, ", ".join(miss))
        for pi in c["pis"]:
            rc, _ = self.cmd(self.tool("hwdrive.py") + ["--plan", pi["plan"], "--tables", c["tables"], "--page",
                                                        "http://127.0.0.1:1", "--sock", "none", "--out", os.devnull,
                                                        "--check"])
            item("the driver takes DreamPi %s's plan and its tables" % pi["name"], rc == 0, "hwdrive.py --check")
        why = self.plans_bad()
        item("the two plans fit together: one first host, a mode on every start, turn-taking ends on", not why,
             "the two plans read", why)
        if c.get("menu"):
            miss = [a for a, _ in MENU_FILES if not os.path.isfile(os.path.join(c["menu"], a))]
            want = (self.final or {}).get("menu") or {}
            miss += ["%s is not the md5 file's" % a for a, _ in MENU_FILES if a not in miss and c.get("md5_file")
                     and md5_file(os.path.join(c["menu"], a)) != str(want.get(a, "")).lower()]
            item("the menu to test is there", not miss, "; ".join(
                "%s md5 %s" % (a, md5_file(os.path.join(c["menu"], a))) for a, _ in MENU_FILES
                if a not in miss), "wrong: " + ", ".join(miss) if miss else "")
        for which, d in sorted((w, d) for w, ds in c.get("kit", {}).items()
                               for d in ([ds] if isinstance(ds, str) else ds)):
            ok = all(os.path.isfile(os.path.join(d, *x)) for x in (("kitcard.py",), ("card", "MANIFEST.json")))
            item("the test kit's own undo for the %s card is on this PC" % which, ok, "kitcard.py and "
                 "card/MANIFEST.json in %s" % d)
        rc, _ = self.cmd([sys.executable, "-m", "unittest", "-q", "test_hwdrive", "test_hwread", "test_hwlook",
                          "test_hwcard", "test_hwsession"], cwd=os.path.join(HERE, "tests"))
        item("the tools' own tests pass here", rc == 0, "unittest in %s (exit %d)" % (os.path.join(HERE, "tests"), rc))
        n = sum(1 for _, ok in rows if not ok)
        self.say("PREFLIGHT: %s" % ("all %d READY" % len(rows) if not n else "%d of %d NOT READY" % (n, len(rows))))
        return 0 if not n else 1

    def discs_bad(self):
        c, bad, want = self.c, [], {}
        if c.get("md5_file"):
            want = {n: str(m).lower() for n, m in ((self.final or {}).get("discs") or {}).items()}
        else:
            with open(c["discs_md5"], encoding="utf-8") as f:
                for line in f:
                    p = line.rstrip("\n").split(None, 1)
                    if len(p) == 2:
                        want[p[1].strip()] = p[0].lower()
        have = sorted(n for n in os.listdir(c["discs"]) if os.path.isdir(os.path.join(c["discs"], n)))
        if len(have) != c.get("expect", 22):
            bad.append("%d disc folders, not %d" % (len(have), c.get("expect", 22)))
        for n in have:
            names = [os.path.join(c["discs"], n, n + tail) for tail in (" (Track 01).bin", " (Track 1).bin", ".bin")]
            t = next((x for x in names if os.path.isfile(x)), names[0])     # the first track, as the discs name it
            if n not in want:
                bad.append("%s is not in the table" % n)
            elif not os.path.isfile(t):
                bad.append("%s has no Track 01" % n)
            elif md5_file(t) != want[n]:
                bad.append("%s: Track 01 differs from the table" % n)
        bad += ["%s is in the table and not made" % n for n in sorted(set(want) - set(have))]
        return bad, len(have)

    def plans_bad(self):
        plans = []
        for pi in self.c["pis"]:
            with open(pi["plan"], encoding="utf-8") as f:
                plans.append(json.load(f))
        if len(plans) != 2:
            return "two DreamPis are needed"
        a, b = plans                    # each console hosts its own list: the lists may differ
        if bool(a.get("first_host")) == bool(b.get("first_host")):
            return "exactly one plan must have first_host"
        if a.get("passes", 2) != b.get("passes", 2) or a.get("defaults") != b.get("defaults"):
            return "the two plans differ in passes or defaults"
        for p in plans:
            last = None
            for g in p.get("games", ()):
                if not g.get("mode"):
                    return "a start names no delay mode: %s" % g.get("title", g.get("id"))
                last = g.get("active", last)
            if last == "off":
                return "the last game that sets turn-taking leaves it off"
        return ""

    # -- a card --

    def card_in(self, root, which):
        c = self.c
        state = os.path.join(self.run_dir, "cards")
        self.say("CARD IN: the %s card at %s. Nothing is written before the label and the kit are checked." % (
            which, root))
        extra = list(c.get("card_args", ()))
        rc, _ = self.cmd(self.tool("hwcard.py") + ["look", root, "--card", which] + extra)
        if rc != 0 or not self.yes("Is the label above the %s card's, and may trip 1 write it?" % which):
            self.say("STOPPED: nothing was written")
            return 1
        words = self.tool("hwcard.py") + ["trip1", root, "--card", which, "--state", state, "--discs", c["discs"]]
        kits = c.get("kit", {}).get(which) or []
        for d in ([kits] if isinstance(kits, str) else kits):   # every kit that may be on the card: its own tool
            words += ["--kit-undo", d]
        words += extra
        rc, out = self.cmd(words + (["--lists-saved"] if self.lists_done(which) else []))
        if "the kit is not verified off" in out or any(n.upper().startswith("KIT") for n in self.names(root, "aether")):
            self.say("STOPPED: the test kit is not off this card. No menu file was written. No Card Manager save.")
            return 1
        if c.get("menu"):
            bad = self.menu_swap(root, which, c["menu"])
            if bad:
                self.say("STOPPED: the menu: %s" % bad)
                return 1
        if rc != 0 and c.get("lists_cmd") and not self.lists_done(which):
            bad = self.lists_step(root, which)
            if bad:
                self.say("STOPPED: the card's lists: %s" % bad)
                return 1
            rc, out = self.cmd(words + ["--lists-saved"])
        self.say("CARD IN, the %s card: %s" % (which, "READY" if rc == 0 else
                                               "NOT READY: read the card tool's last lines above"))
        return rc

    def card_out(self, root, which):
        """The card as it was before trip 1, the test kit staying off: the card's own menu, no DEBUG.INI, the discs
        that were on it back from where trip 1 set them aside, and its lists from before the list step."""
        state = os.path.join(self.run_dir, "cards")
        extra = list(self.c.get("card_args", ()))
        bad = self.menu_back(root, which)
        rc, _ = self.cmd(self.tool("hwcard.py") + ["trip2", root, "--card", which, "--state", state] + extra)
        if self.c.get("leave_test_discs"):
            self.say("left on the card, as the config says: the discs of the test and its lists")
        else:
            rc2, _ = self.cmd(self.tool("hwcard.py") + ["undo", root, "--card", which, "--state", state] + extra)
            rc = rc or rc2
            bad = bad or self.lists_back(root, which)
            self.cmd(self.tool("hwcard.py") + ["look", root, "--card", which] + extra)
        if bad:
            self.say("NOT DONE: %s" % bad)
            return 1
        self.say("CARD OUT, the %s card: %s" % (which, "DONE: the card is as it was before trip 1, the test kit off"
                                                if rc == 0 else "NOT DONE: read the lines above"))
        return rc

    # -- the card's lists: kept before the list step, put back at card-out --

    def lists_record(self, which):
        return os.path.join(self.run_dir, "lists-%s" % which, "record.json")

    def lists_done(self, which):
        if self.c.get("lists_saved"):
            return True
        if not os.path.isfile(self.lists_record(which)):
            return False
        with open(self.lists_record(which), encoding="utf-8") as f:
            return bool(json.load(f).get("ok"))

    def lists_step(self, root, which):
        """Keep the card's list files on the PC, then run the configured list step. '' or what went wrong."""
        keep = os.path.dirname(self.lists_record(which))
        os.makedirs(keep, exist_ok=True)
        rec = {"card": which, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "before": {}}
        if os.path.isfile(self.lists_record(which)):    # an earlier try: the files kept then are the card's own
            with open(self.lists_record(which), encoding="utf-8") as f:
                rec["before"] = json.load(f)["before"]
        for n in ([] if rec["before"] else LISTS):
            on = os.path.join(root + os.sep, "aether", n)
            rec["before"][n] = md5_file(on) if os.path.isfile(on) else None
            if rec["before"][n]:
                shutil.copyfile(on, os.path.join(keep, n))
                if md5_file(os.path.join(keep, n)) != rec["before"][n]:
                    return "the copy of /aether/%s kept on the PC differs; the list step was not run" % n

        def write(ok):
            rec["ok"] = ok
            with open(self.lists_record(which), "w", encoding="utf-8", newline="\n") as f:
                json.dump(rec, f, indent=1, sort_keys=True)
        write(False)                                    # before the step runs: a failed step is put back too
        words = [w.replace("{root}", root).replace("{card}", which).replace("{run}", self.run_dir)
                 for w in self.c["lists_cmd"]]
        rc, _ = self.cmd(words)
        if rc != 0:
            return ("the list step ended with exit %d; card-out puts the lists back as they were (kept in %s)"
                    % (rc, keep))
        rec["after"] = {n: (md5_file(os.path.join(root + os.sep, "aether", n))
                            if os.path.isfile(os.path.join(root + os.sep, "aether", n)) else None) for n in LISTS}
        write(True)
        self.say("the card's lists: written by the list step; changed: %s" % (", ".join(
            n for n in LISTS if rec["before"][n] != rec["after"][n]) or "none"))
        return ""

    def lists_back(self, root, which):
        """The list files the list step changed go back as they were before it. '' or what went wrong."""
        rec_file = self.lists_record(which)
        if not os.path.isfile(rec_file):
            self.say("the card's lists: no list step of this tool ran on this card: left as they are")
            return ""
        keep = os.path.dirname(rec_file)
        with open(rec_file, encoding="utf-8") as f:
            rec = json.load(f)
        for n in LISTS:
            before, on = rec["before"][n], os.path.join(root + os.sep, "aether", n)
            now = md5_file(on) if os.path.isfile(on) else None
            if now == before or ("after" in rec and before == rec["after"][n]):
                continue                                # as it was, or the step did not touch it (the menu may have)
            if before is None:
                if os.path.isfile(on):
                    os.remove(on)
            else:
                if md5_file(os.path.join(keep, n)) != before:
                    return "the kept %s is not the card's own any more: the card's lists were left as they are" % n
                shutil.copyfile(os.path.join(keep, n), on)
                if md5_file(on) != before:
                    return "/aether/%s does not read back as it was before the list step" % n
            self.say("the card's lists: /aether/%s is as before the list step (%s)" % (n, before or "absent"))
        os.replace(rec_file, rec_file + ".done")
        return ""

    @staticmethod
    def names(root, rel):
        p = os.path.join(root + os.sep, rel)
        return os.listdir(p) if os.path.isdir(p) else []

    def menu_record(self, which):
        return os.path.join(self.run_dir, "menu-%s" % which, "record.json")

    def menu_swap(self, root, which, src):
        """The card's two menu files are kept on the PC, then ours go on, each read back. '' or what went wrong."""
        rec_file = self.menu_record(which)
        keep = os.path.dirname(rec_file)
        if os.path.isfile(rec_file):
            self.say("the menu: already swapped on this card (%s): left as it is" % rec_file)
            return ""
        for a, _ in MENU_FILES:
            if not os.path.isfile(os.path.join(src, a)):
                return "%s is missing in %s; nothing was written" % (a, src)
        os.makedirs(keep, exist_ok=True)
        rec = {"card": which, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {}}
        for a, rel in MENU_FILES:                       # the card's own files first, all of them, read back
            on = os.path.join(root + os.sep, *rel.split("/"))
            if not os.path.isfile(on):
                return "the card has no /%s: not a card this menu goes on; nothing was written" % rel
            shutil.copyfile(on, os.path.join(keep, a))
            if md5_file(os.path.join(keep, a)) != md5_file(on):
                return "the copy of the card's /%s kept on the PC differs; nothing was written" % rel
            rec["files"][a] = {"card": rel, "before": md5_file(on), "ours": md5_file(os.path.join(src, a))}
        with open(rec_file, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, indent=1, sort_keys=True)
        for a, rel in MENU_FILES:
            on = os.path.join(root + os.sep, *rel.split("/"))
            shutil.copyfile(os.path.join(src, a), on)
            if md5_file(on) != rec["files"][a]["ours"]:
                return "/%s on the card does not read back as ours: run card-out to put the card's own back" % rel
            self.say("the menu: /%s is ours (md5 %s); the card's own (md5 %s) is kept in %s" % (
                rel, rec["files"][a]["ours"], rec["files"][a]["before"], keep))
        return ""

    def menu_back(self, root, which):
        """The card's own two menu files go back, each read back. '' or what went wrong."""
        rec_file = self.menu_record(which)
        if not os.path.isfile(rec_file):
            self.say("the menu: this tool did not swap it on this card: nothing to put back")
            return ""
        keep = os.path.dirname(rec_file)
        with open(rec_file, encoding="utf-8") as f:
            rec = json.load(f)
        for a, x in sorted(rec["files"].items()):
            on = os.path.join(root + os.sep, *x["card"].split("/"))
            if md5_file(os.path.join(keep, a)) != x["before"]:
                return "the kept %s is not the card's own any more: the card was left as it is" % a
            if not os.path.isfile(on) or md5_file(on) != x["before"]:
                shutil.copyfile(os.path.join(keep, a), on)
            if md5_file(on) != x["before"]:
                return "/%s does not read back as the card's own" % x["card"]
            self.say("the menu: /%s is the card's own again (md5 %s)" % (x["card"], x["before"]))
        os.replace(rec_file, rec_file + ".done")
        return ""

    # -- the DreamPis: every login is shown and asked for --

    def pi(self, step):
        c, rc = self.c, 0
        for pi in c["pis"]:
            remote = "aether-sbhelper/hwtest"
            if step == "stage":
                line = ("tar -C '%s' -cf - . | ssh %s 'mkdir -p %s && tar -C %s -xf - && cd %s && md5sum sbhelper.py "
                        "hwdrive.py hwswitch.sh plan.json && sudo bash hwswitch.sh look; sudo bash hwswitch.sh on "
                        "--helper $PWD/sbhelper.py --md5 %s --driver $PWD --plan $PWD/plan.json --tables $PWD/tables "
                        "--dry-run'" % (self.staged(pi), " ".join(pi["ssh"]), remote, remote, remote,
                                        c["helper_md5"]))
            elif step == "look":
                line = "ssh %s 'sudo bash %s/hwswitch.sh look'" % (" ".join(pi["ssh"]), remote)
            elif step in ("on", "dry"):
                plan = self.named_plan(pi) if step == "on" else pi["plan"]
                if plan is None:
                    self.say("DreamPi %s: NOT RUN: the two players' names are not known yet: 'pi stage' or 'pi look' "
                             "reads them from the helpers" % pi["name"])
                    rc = 1
                    continue
                lim = "env HWSWITCH_LIMIT_S=%d " % c["driver_limit_s"] if c.get("driver_limit_s") else ""
                line = ("ssh %s 'cd %s && cat > plan.json && sudo %sbash hwswitch.sh on --helper $PWD/sbhelper.py "
                        "--md5 %s --driver $PWD --plan $PWD/plan.json --tables $PWD/tables%s' < '%s'" % (
                            " ".join(pi["ssh"]), remote, lim, c["helper_md5"],
                            " --dry-run" if step == "dry" else "", plan.replace("\\", "/")))
            else:
                out = os.path.join(self.run_dir, "pi-%s-logs.tar" % pi["name"]).replace("\\", "/")
                # the switch's own hand-over, and every earlier driver log left in the results folder
                # and, when the config says so, the normal helper is then put on the internet path (its own script)
                net, pre = "", ""
                if c.get("netpath_after_off") in ("internet", "home"):
                    pre = "tar -C '%s' -cf - hwnetpath.sh | " % c["stage"].replace("\\", "/")
                    net = (" && sudo bash %s/hwnetpath.sh %s >&2" % (remote, c["netpath_after_off"]))
                line = ("%sssh %s '%ssudo bash %s/hwswitch.sh off%s --out $HOME/hwtest-out >&2%s; tar -cf - -C "
                        "$HOME/hwtest-out . -C $HOME/aether-sbhelper hwtest-results' > '%s'" % (
                            pre, " ".join(pi["ssh"]), "tar -C %s -xf - && " % remote if pre else "", remote,
                            " --keep-kit-off" if c.get("keep_kit_off") else "", net, out))
            self.say("DreamPi %s, %s. This is ONE login; the command is:" % (pi["name"], step))
            self.say("    " + line)
            if not self.yes("Run this login on DreamPi %s now? (only with the consoles idle)" % pi["name"]):
                self.say("not run")
                rc = 1
                continue
            r, out = self.cmd([c.get("bash", "bash"), "-c", line])
            if step in ("stage", "look"):
                self.name_seen(pi, out)
            self.say("DreamPi %s, %s: exit %d. Read its last line above (idle / READY / DONE)." % (pi["name"], step, r))
            rc = rc or r
        return rc

    def names_file(self):
        return os.path.join(self.run_dir, "names.json")

    def players(self):
        if not os.path.isfile(self.names_file()):
            return {}
        with open(self.names_file(), encoding="utf-8") as f:
            return json.load(f)

    def name_seen(self, pi, out):
        """The player's name the helper has stored, from the switch script's look ("  player: NAME")."""
        got = [x.split("player:", 1)[1].strip() for x in out.splitlines() if x.strip().startswith("player:")]
        if not got or not got[-1]:
            self.say("DreamPi %s: its look gave no player name" % pi["name"])
            return
        names = self.players()
        names[pi["name"]] = got[-1]
        with open(self.names_file(), "w", encoding="utf-8", newline="\n") as f:
            json.dump(names, f, indent=1, sort_keys=True)
        self.say("DreamPi %s: its player is %s" % (pi["name"], got[-1]))

    def named_plan(self, pi):
        """This DreamPi's plan with the other console's real name as its peer, written in RUN; None if unknown."""
        names, other = self.players(), [p["name"] for p in self.c["pis"] if p["name"] != pi["name"]]
        if len(other) != 1 or not names.get(other[0]) or not names.get(pi["name"]) or \
                names[other[0]] == names[pi["name"]]:
            return None
        with open(pi["plan"], encoding="utf-8") as f:
            plan = json.load(f)
        plan["peer"] = names[other[0]]
        out = os.path.join(self.run_dir, "plan-%s.named.json" % pi["name"])
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(plan, f, indent=1)
        return out

    def staged(self, pi):
        """The folder sent to this DreamPi: the common stage folder plus this DreamPi's own plan as plan.json."""
        c = self.c
        d = os.path.join(self.run_dir, "stage-%s" % pi["name"])
        shutil.rmtree(d, True)
        shutil.copytree(c["stage"], d)
        shutil.copyfile(pi["plan"], os.path.join(d, "plan.json"))
        if os.path.isdir(c["tables"]):
            shutil.rmtree(os.path.join(d, "tables"), True)
            shutil.copytree(c["tables"], os.path.join(d, "tables"))
        return d.replace("\\", "/")

    # -- while the games run, and after --

    def watch(self):
        c = self.c
        words = self.tool("hwlook.py") + ["--plan", c["pis"][0]["plan"], "--tables", c["tables"], "--out",
                                          os.path.join(self.run_dir, "looks.jsonl")]
        for pi in c["pis"]:
            words += ["--page", pi["page"]]
        if c.get("launch_look_runs"):
            words += ["--launch-runs", str(c["launch_look_runs"])]
        self.say("> " + " ".join(words))
        return subprocess.call(words)               # its own keys and sounds: not through the log's pipe

    def read(self):
        import tarfile
        logs, drv = [], []
        for pi in self.c["pis"]:
            tar = os.path.join(self.run_dir, "pi-%s-logs.tar" % pi["name"])
            out = os.path.join(self.run_dir, "pi-%s" % pi["name"])
            if not os.path.isfile(tar) or not os.path.getsize(tar):
                self.say("NOT READ: %s is missing or empty (the 'pi off' login fetches it)" % tar)
                return 1
            os.makedirs(out, exist_ok=True)
            with tarfile.open(tar) as t:
                for m in t.getmembers():
                    name = os.path.basename(m.name)     # flat: the names differ (hwdrive.jsonl, hwdrive-run1.jsonl...)
                    if m.isfile() and (name in ("helper.journal.txt", "driver.journal.txt", "hwswitch.record.txt")
                                       or name.endswith(".jsonl")) and name == os.path.basename(name):
                        with open(os.path.join(out, name), "wb") as f:
                            f.write(t.extractfile(m).read())
            logs.append(os.path.join(out, "helper.journal.txt"))
            drv += sorted(os.path.join(out, n) for n in os.listdir(out) if n.endswith(".jsonl") and
                          not n.endswith((".runs.jsonl", ".cpu.jsonl")))     # the driver's run trace and load lines
        words = self.tool("hwread.py") + logs + ["--names"] + [pi["name"] for pi in self.c["pis"]]
        drv = [d for d in drv if os.path.isfile(d)]
        if drv:
            words += ["--driver"] + drv
        looks = os.path.join(self.run_dir, "looks.jsonl")
        if os.path.isfile(looks):
            words += ["--looks", looks]
        words += ["--json", os.path.join(self.run_dir, "results.json")]
        rc, _ = self.cmd(words)
        return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description="the PC's conductor of the hardware session")
    ap.add_argument("--config", required=True)
    ap.add_argument("step", choices=("preflight", "card-in", "card-out", "pi", "watch", "read"))
    ap.add_argument("args", nargs="*")
    a = ap.parse_args(argv)
    with open(a.config, encoding="utf-8") as f:
        s = Session(json.load(f))
    if a.step in ("card-in", "card-out"):
        if len(a.args) != 2 or a.args[1] not in ("main", "second"):
            ap.error("%s ROOT main|second" % a.step)
        return (s.card_in if a.step == "card-in" else s.card_out)(a.args[0].rstrip("\\/"), a.args[1])
    if a.step == "pi":
        if a.args not in (["stage"], ["look"], ["dry"], ["on"], ["off"]):
            ap.error("pi stage|look|dry|on|off")
        return s.pi(a.args[0])
    if a.args:
        ap.error("%s takes no more words" % a.step)
    return getattr(s, a.step)()


if __name__ == "__main__":
    sys.exit(main())
