#!/usr/bin/env python3
"""Rebuild every lockstep disc from its retail image at one commit, check each, and print one table.

  rebuild.py COMMIT OUT [--only SBGH,SBMEGA] [--published games.json] [--feed "What changed."] [--test-image IMAGE]
                        [--keep-discs]

COMMIT is checked out into OUT/tree (a git worktree: uncommitted work never gets in), the switchboard, the loader and
every hook are built there (SATURN_LIBS, SB_BUILD_IMAGE, LOBBY_VERSION and LT_COMMIT as for build.sh; `bash` and docker
on PATH), then for each lockstep disc of mkonline.py: build, checks, its patch folder's tests, delete. One disc's failure never stops
the others. A second run with the same COMMIT and OUT does only the discs that have not passed yet.

Environment, as for the gate tests: AETHER_SOURCES (JSON {"DISC": "retail.cue"}), AETHER_OLD_FILES (the folder of old
network files to compare with), AETHER_RUNTIME (the toolchain's libgcc.a and libc.a).

Checks: gate 1 (no old network bytes added), gate 3 (no old network file or run written, hooked or named), the launched
IP hands VBlank-IN back after its logo, the disc shows as its retail game (product code, area codes, an empty cover slot
of its own), and the match id is the pinned one and the helper's. Its game data is the one pins.json has for that id
(pins.py: a hook that changed needs a new id).
--feed: also makes each disc's feed patch, games.json entry and next version in OUT/tree, and runs mkaether's check and
scan; nothing is committed or pushed. --test-image: run the patch folders' tests in this docker image (Python and a C
compiler) instead of here, where those that need a compiler may be skipped.
Writes OUT/table.md and OUT/result.json; exit code 1 when anything is not as it should be."""

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import mkonline  # noqa: E402
import oldbytes  # noqa: E402
import oldnet  # noqa: E402
import pins  # noqa: E402

LOCKSTEP = [n for n, g in mkonline.GAMES.items() if "--mailbox" in g.args and g.retail]
NEW = [n for n, g in mkonline.GAMES.items() if "--mailbox" in g.args and not g.retail]     # in no release yet: only by --only
GATES = ("gate 1", "gate 3", "launcher", "cover")
TEST_PREFIX = {"mega": "FM"}                    # the patch tests' environment names: the hook's short name but for these


def plain(disc):
    return mkonline.disc_name(disc).replace(" (Aether)", "")


# --- the checks -----------------------------------------------------------------------------------------------------
def same_header(head, retail):
    """Boot sector bytes 0x20-0x4F: product number, version, date and disc number as retail, and every retail area code
    (a builder may add the others)."""
    return head[:0x20] == retail[:0x20] and set(retail[0x20:].strip()) <= set(head[0x20:])


def cover_problems(track, retail_ip):
    """Why the menu would show another game or cover for this disc: its boot sector and the IP our launcher runs carry
    the retail product number, version, date, disc number and (at least) area codes, and COVER.BIN is there, its size, empty, and no
    other file's sectors."""
    out, root = [], mkdisc.root_of(track)
    for what, ip in (("boot sector", track.user(0)), ("launched IP", oldnet.named_ip(track))):
        if not same_header(ip[0x20:0x50], retail_ip[0x20:0x50]):
            out.append("%s says %r, the retail disc %r" % (what, ip[0x20:0x50].decode("latin1"),
                                                           retail_ip[0x20:0x50].decode("latin1")))
    cv = next((r for r in mkdisc.records(track, *root) if r[1].upper() == "COVER.BIN"), None)
    if cv is None:
        return out + ["no COVER.BIN"]
    if cv[3] != mkdisc.COVER_SIZE:
        out.append("COVER.BIN is %d bytes, not %d" % (cv[3], mkdisc.COVER_SIZE))
    elif any(track.extent(*cv[2:4])):
        out.append("COVER.BIN is not empty")
    files = {p: v for p, v in mkdisc.iso_extents(track.data)[0].items() if p.rsplit("/", 1)[-1].upper() != "COVER.BIN"}
    clash = mkdisc.cover_clashes(files, cv[2])
    return out + (["COVER.BIN's sectors are also %s's" % ", ".join(clash)] if clash else [])


def id_verdict(got, pinned, published, helper_ids, retired, why, first=False):
    """(the table's text, problems) for a built disc's match id; first: our first own disc of the game (mkonline.py FIRST_IDS)."""
    bad = []
    if got != pinned:
        bad.append("match id %s, pinned %s" % (got, pinned))
    if int(got, 16) not in helper_ids:
        bad.append("the helper does not know match id %s" % got)
    if not published:
        return got + " new", bad
    if got == published:
        return got + " kept", bad
    if not first and (published not in retired.values() or int(published, 16) not in helper_ids):
        bad.append("the published match id %s is not listed as a retired one: copies made before would find no room" %
                   published)
    return "%s changed from %s: %s" % (got, published, why or "no reason given"), bad


@contextlib.contextmanager
def once():
    """oldbytes' two slow searches answer a repeated question from memory: the gates ask each several times a disc."""
    find, cls, runs, kinds = oldbytes.find_runs, oldbytes.classify, {}, {}

    def find_runs(data, refs, idx, min_run=oldbytes.MIN_RUN):
        k = (hashlib.sha256(data).digest(), min_run)
        if k not in runs:
            runs[k] = find(data, refs, idx, min_run)
        return runs[k]

    def classify(run, runtime):
        k = bytes(run)
        if k not in kinds:
            kinds[k] = cls(run, runtime)
        return kinds[k]
    oldbytes.find_runs, oldbytes.classify = find_runs, classify
    try:
        yield
    finally:
        oldbytes.find_runs, oldbytes.classify = find, cls


class Old:
    """The old network files the gates compare with."""

    def __init__(self, env):
        from test_no_added_old_bytes import OLD_NAMES
        self.refs = {n: (Path(env["AETHER_OLD_FILES"]) / n).read_bytes() for n in OLD_NAMES}
        self.idx = oldbytes.index_refs(self.refs)
        self.runtime = [Path(p).read_bytes() for p in env.get("AETHER_RUNTIME", "").split(os.pathsep) if p]
        self.sites = oldnet.ram_sites()


def gates(disc, retail1, built1, old):
    """{gate: problems} for a built Track 01 against the retail one."""
    import test_no_old_file_patched as g3
    from test_launcher_vblank import clears_vblank_in
    from test_no_added_old_bytes import retail_paths, violations
    out = {}
    with once():
        src, built = (oldbytes.streams(str(p))[0][1] for p in (retail1, built1))
        res = oldbytes.scan_image(str(built1), old.refs, old.idx, old.runtime, source=str(retail1))
        out["gate 1"] = violations(res, retail_paths(retail1), src, built)
        track = mkdisc.Track(built1)
        sf, bf = oldbytes.iso_files(src), oldbytes.iso_files(built)
        named = oldnet.old_network_paths(sf, disc)
        mine = [s for s in old.sites if g3.GAME_OF.get(s[0]) == disc]
        out["gate 3"] = (oldnet.names_a_library(track) + g3.written_old_files(src, built, old.refs, old.idx, old.runtime) +
                         oldnet.written_named(src, built, sf, bf, named) +
                         oldnet.site_violations(mine, src, sf, named, g3.old_runs(src, old.refs, old.idx, old.runtime)))
    out["launcher"] = [] if clears_vblank_in(oldnet.named_ip(track)) else ["the launched IP keeps VBlank-IN after its logo"]
    out["cover"] = cover_problems(track, src[:256])
    return out


# --- one disc -------------------------------------------------------------------------------------------------------
def source_problem(sources, disc):
    if disc not in sources:
        return "no retail image listed (needs %s)" % mkonline.GAMES[disc].source
    if not Path(sources[disc]).is_file():
        return "retail image not found: %s" % sources[disc]
    return None


def unittest_result(text):
    """(run, failed, skipped) from unittest's summary, None when there is none."""
    ran, end = re.search(r"^Ran (\d+) tests?", text, re.M), re.search(r"^(OK|FAILED)(?: \((.*)\))?\s*$", text, re.M)
    if not ran or not end:
        return None
    n = {k: int(v) for k, v in re.findall(r"([a-z ]+)=(\d+)", end.group(2) or "")}
    n = {k.strip(): v for k, v in n.items()}
    return int(ran.group(1)), n.get("failures", 0) + n.get("errors", 0) + n.get("unexpected successes", 0), n.get("skipped", 0)


def patch_tests(tree, disc, retail, cue, image, log):
    """The disc's patch folder's tests with the retail image and the built disc: [run, failed, skipped, a note]; run 0 with a
    note: they did not finish. A container that ran out of memory: here instead (without a C compiler more are skipped)."""
    script, short, _ = mkonline.GAMES[disc].patch
    folder = "patches/" + script.split("/")[0]
    names = sorted(p.stem for p in (tree / "online" / folder).glob("test_*.py"))
    pre, note = TEST_PREFIX.get(short, short.upper()), ""
    if image:
        env = {pre + "_CUE": "/retail/" + Path(retail).name, pre + "_DISC": "/disc/" + cue.name, "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = ["docker", "run", "--rm", "-m", "900m", "-v", "%s:/src:ro" % (tree / "online"), "-v",
               "%s:/retail:ro" % Path(retail).parent, "-v", "%s:/disc:ro" % cue.parent]
        cmd += [x for k, v in env.items() for x in ("-e", "%s=%s" % (k, v))]
        cmd += [image, "sh", "-c", "cp -r /src /tmp/online && cd /tmp/online/%s && python3 -m unittest %s; grep '^oom_kill ' /sys/fs/cgroup/memory.events" %
                (folder, " ".join(names))]
        text = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode("utf-8", "replace")
        if re.search(r"^oom_kill [1-9]", text, re.M):
            image, note = None, "here: the container ran out of memory"
    if not image:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **{pre + "_CUE": str(retail), pre + "_DISC": str(cue)})
        text = subprocess.run([sys.executable, "-m", "unittest"] + names, cwd=str(tree / "online" / folder), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode("utf-8", "replace")
    log.write_text(text, encoding="utf-8", newline="\n")
    got = unittest_result(text)
    if got is None:
        return [0, 1, 0, re.sub(r"\s*oom_kill \d+\s*$", "", text).strip()[-300:]]
    return [*got, note]


def each(discs, work, say):
    """{disc: result}; a disc that raises is not built, and why."""
    out = {}
    for d in discs:
        try:
            out[d] = work(d)
        except (Exception, SystemExit) as x:
            why = str(x) if isinstance(x, SystemExit) else "%s: %s" % (type(x).__name__, x)
            out[d] = {"built": False, "why": " / ".join(s.strip() for s in why.splitlines() if s.strip())[:600]}
        say(d, out[d])
    return out


# --- the table ------------------------------------------------------------------------------------------------------
def problems(results):
    out = []
    for d, r in results.items():
        if not r["built"]:
            out.append("%s: not built: %s" % (plain(d), r["why"]))
            continue
        out += ["%s: %s: %s" % (plain(d), g, p) for g, ps in r["gates"].items() for p in ps]
        out += ["%s: %s" % (plain(d), p) for p in r.get("bad", [])]
        if r.get("tests") and r["tests"][1]:
            n, bad, _, note = r["tests"]
            out.append("%s: %s" % (plain(d), "%d of its tests fail" % bad if n else "its tests did not finish: " + note))
    return out


def table(results):
    rows = ["| Game | Built | Track 01 md5 | Match id | Bytes free | Gate 1 | Gate 3 | Launcher | Product and cover | Its tests |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for d in sorted(results, key=plain):
        r = results[d]
        if not r["built"]:
            rows.append("| %s | **no**: %s | - | - | - | - | - | - | - | - |" % (plain(d), r["why"].replace("|", "/")))
            continue
        gate = ["-" if g not in r["gates"] else "**FAIL**" if r["gates"][g] else "pass" for g in GATES]
        t = r.get("tests")
        tests = "-" if not t else "**did not finish**" if not t[0] else "**none of %d could run here**" % t[0] if t[2] == t[0] else \
            "%d run%s, %d skipped%s" % (t[0], ", **%d fail**" % t[1] if t[1] else "", t[2], " (%s)" % t[3] if t[3] else "")
        rows.append("| %s | yes | %s | %s | %s | %s | %s |" % (
            plain(d), r["md5"], r["id"], ", ".join("%s %d" % (n, room - used) for n, used, room in r["free"]) or "-",
            " | ".join(gate), tests))
    return "\n".join(rows) + "\n"


# --- the run --------------------------------------------------------------------------------------------------------
def bash_path(p):
    """A script's path for bash: with its drive, or Git Bash calls a folder in the temp folder /tmp/..., unknown to docker."""
    p = str(p)
    return "/%s%s" % (p[0].lower(), p[2:].replace("\\", "/")) if p[1:3] == ":\\" else p


def sh(cmd, cwd, log):
    env = dict(os.environ, MSYS_NO_PATHCONV="1", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run(cmd, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log.write_bytes(r.stdout)
    if r.returncode:
        raise SystemExit("%s failed: %s" % (Path(cmd[-1]).parent.name + "/" + Path(cmd[-1]).name, r.stdout.decode("utf-8", "replace").strip()[-400:]))


def checkout(commit, out):
    """OUT/tree at commit; returns the full hash."""
    git = lambda *a: subprocess.run(["git", "-C", str(HERE)] + list(a), stdout=subprocess.PIPE, check=True).stdout.decode().strip()  # noqa: E731
    full, tree = git("rev-parse", commit + "^{commit}"), out / "tree"
    if tree.exists():
        have = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], stdout=subprocess.PIPE).stdout.decode().strip()
        if have != full:
            raise SystemExit("%s is at %s: pick another OUT, or remove it with git worktree remove" % (tree, have[:12]))
    else:
        git("worktree", "add", "-f", "-q", "--detach", str(tree), full)
    return full


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commit")
    ap.add_argument("out")
    ap.add_argument("--only", help="these discs, by code, comma between")
    ap.add_argument("--published", help="the games.json players have now (default: the one COMMIT carries)")
    ap.add_argument("--feed", metavar="CHANGES", help="also make the feed patches and entries in OUT/tree")
    ap.add_argument("--test-image", help="docker image for the patch folders' tests")
    ap.add_argument("--keep-discs", action="store_true")
    ap.add_argument("--in-tree", metavar="COMMIT", help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not a.in_tree:                       # the tree's own copy of this program does the work, with the tree's tools
        full = checkout(a.commit, out)
        tool = out / "tree" / "online" / "tools" / "rebuild.py"
        if not tool.is_file():
            raise SystemExit("%s has no rebuild.py" % full[:12])
        sys.exit(subprocess.run([sys.executable, "-B", str(tool)] + sys.argv[1:] + ["--in-tree", full]).returncode)
    run(a, out)


def run(a, out):
    tree, logs = HERE.parent.parent, out / "logs"
    logs.mkdir(exist_ok=True)
    for v in ("AETHER_SOURCES", "AETHER_OLD_FILES"):
        if not os.environ.get(v):
            raise SystemExit("set %s (see --help)" % v)
    sources = json.loads(Path(os.environ["AETHER_SOURCES"]).read_text(encoding="utf-8"))
    pub = json.loads(Path(a.published or tree / "online/aether/games.json").read_text(encoding="utf-8"))["games"]
    published = {e["disc"]: e["match_id"] for e in pub}
    feed_of = lambda: {e["disc"]: e for e in json.loads((tree / "online/aether/games.json").read_text(encoding="utf-8"))["games"]}  # noqa: E731
    keep = out / "result.json"
    was = json.loads(keep.read_text(encoding="utf-8")) if keep.is_file() else {}
    results = was["discs"] if was.get("commit") == a.in_tree and was.get("feed") == bool(a.feed) else {}
    want = [d.strip().upper() for d in a.only.split(",")] if a.only else LOCKSTEP
    odd = [d for d in want if d not in LOCKSTEP + NEW]
    if odd:
        raise SystemExit("not a lockstep disc: %s" % ", ".join(odd))
    todo = [d for d in want if d not in results or problems({d: results[d]})]

    bash = shutil.which("bash")
    if not mkonline.IMAGE.is_file():
        sh([bash, bash_path(tree / "online/sb/build.sh")], tree / "online", logs / "switchboard.log")
        print("switchboard %s, loader %s" % (mkonline.md5(mkonline.IMAGE), mkonline.md5(mkonline.LOADER)), flush=True)
    sys.path.insert(0, str(tree / "online" / "helper"))
    sys.path.insert(0, str(tree / "online" / "patches" / "common"))
    import hooksize
    import sbhelper
    old = Old(os.environ)

    def work(d):
        t0 = time.time()
        bad = source_problem(sources, d)
        if bad:
            raise SystemExit(bad)
        script, short, _ = mkonline.GAMES[d].patch
        folder = script.split("/")[0]
        hook = mkonline.hook(folder, short)
        if not hook.is_file():
            sh([bash, bash_path(tree / "online/patches" / folder / "build.sh")], tree / "online", logs / (folder + ".log"))
        with tempfile.TemporaryDirectory(dir=str(out)) as tmp:
            r = subprocess.run([sys.executable, "-B", str(HERE / "mkonline.py"), d, sources[d], tmp], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT)
            if r.returncode:
                raise SystemExit(r.stdout.decode("utf-8", "replace"))
            cue = mkonline.disc_cue(Path(tmp) / mkonline.CARD_DIR, d)
            retail = Path(sources[d])
            t1 = [c.parent / mkonline.cue_sheet(c)[1][0]["name"] for c in (retail, cue)]
            ids = {int(i, 16) for i in mkonline.RETIRED_IDS.values()} | set(sbhelper.ROOM_GAME_IDS)
            ids = {i for i in ids if i in sbhelper.ROOM_GAME_IDS}
            res = {"built": True, "md5": mkonline.md5(t1[1])}
            e = feed_of().get(d, {})
            res["id"], res["bad"] = id_verdict("%08X" % sbhelper.read_disc(str(cue))[0], mkonline.pinned_id(d), published.get(d),
                                               ids, mkonline.RETIRED_IDS, a.feed or e.get("changes", ""), d in mkonline.FIRST_IDS)
            res["bad"] += pins.disc_problems(pins.load().get(d), *pins.disc_ids(t1[1]))
            res["free"] = [list(x) for x in hooksize.regions(str(hook.with_suffix(".sym")))]
            res["gates"] = gates(d, t1[0], t1[1], old)
            res["tests"] = patch_tests(tree, d, retail, cue, a.test_image, logs / (folder + "-tests.log"))
            if a.feed and not problems({d: res}):
                make_feed(tree, d, retail, cue, e, a.feed, logs)
            if a.keep_discs:
                (out / "discs").mkdir(exist_ok=True)
                shutil.rmtree(str(out / "discs" / cue.parent.name), ignore_errors=True)
                shutil.move(str(cue.parent), str(out / "discs"))
        res["secs"] = round(time.time() - t0)
        return res

    def say(d, r):
        results[d] = r
        keep.write_text(json.dumps({"commit": a.in_tree, "feed": bool(a.feed), "discs": results}, indent=1), encoding="utf-8")
        p = problems({d: r})
        print("%-28s %s" % (plain(d), "; ".join(p) if p else "ok (%d s)" % r["secs"]), flush=True)
    each(todo, work, say)
    shown = {d: results[d] for d in want}
    bad = problems(shown)
    if a.feed and not bad:
        for what in ("check", "scan"):
            r = subprocess.run([sys.executable, "-B", str(HERE / "mkaether.py"), what], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            (logs / ("feed-%s.log" % what)).write_bytes(r.stdout)
            if r.returncode:
                bad.append("feed %s: %s" % (what, r.stdout.decode("utf-8", "replace").strip()[-400:]))
    text = "%s\n%s" % (table(shown), "".join("- %s\n" % b for b in bad) or "Nothing to fix.\n")
    (out / "table.md").write_text("Commit %s\n\n%s" % (a.in_tree, text), encoding="utf-8", newline="\n")
    print(text)
    sys.exit(1 if bad else 0)


def make_feed(tree, d, retail, cue, e, changes, logs):
    """The disc's games.json entry and feed patch in the tree, one version up."""
    commit = json.loads((tree / "online/games.json").read_text(encoding="utf-8"))["switchboard"]["commit"]
    steps = [["mkmanifest.py", str(cue.parent.parent), "--commit", commit, "--keep"],
             ["mkaether.py", "make", d, str(retail), str(cue), "--hardware", e.get("hardware", "untested"), "--changes", changes]]
    if e:
        major, minor = e["version"].rsplit(".", 1)
        steps[1] += ["--version", "%s.%d" % (major, int(minor) + 1)]
    for s in steps:
        r = subprocess.run([sys.executable, "-B", str(HERE / s[0])] + s[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        with open(str(logs / "feed.log"), "ab") as f:
            f.write(r.stdout)
        if r.returncode:
            raise SystemExit("%s: %s" % (s[0], r.stdout.decode("utf-8", "replace").strip()[-400:]))


if __name__ == "__main__":
    main()
