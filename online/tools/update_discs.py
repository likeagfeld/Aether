#!/usr/bin/env python3
"""One set of our online discs in one folder, brought up to this branch as the Card Manager does it: only what changed.

  update_discs.py [DISC ...] [--folder ~/sblab/discs] [--images ~/sblab/disc-images.json] [--room NEW.BIN] [--dry-run]

Each disc's stamp (roomdisc.py) says which game part and room program it has. pins.json has the game part the branch wants, and
the feed's newest room program (or --room) the program.
  kept      both are right: nothing is written
  swapped   only the room program differs: it is changed in the disc's own folder, no image needed
  rebuilt   the game part changed, or the disc is missing or damaged: rebuild.py builds that one from the branch's last commit;
            checked, it takes the old one's folder, and only then the old one is deleted
  failed    why; the disc in the folder stays as it was
--images: {"SBDEC": "nas:/path/DecAthlete", ...}, a folder here or on an ssh host. One is fetched at a time and deleted after
its build. A build needs what rebuild.py needs (AETHER_OLD_FILES, AETHER_RUNTIME, LOBBY_VERSION, LT_COMMIT, SATURN_LIBS).
Exit code 1 when a disc failed. One run at a time: the folder has a lock."""
import argparse
import fcntl
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import mkonline  # noqa: E402
import mkrooms  # noqa: E402
import pins  # noqa: E402
import roomdisc  # noqa: E402

FOLDER, IMAGES, WORK = "~/sblab/discs", "~/sblab/disc-images.json", ".update"
OURS = [d for d, g in mkonline.GAMES.items() if "--mailbox" in g.args]


def newest_program(feed=None):
    """The file of the feed's newest room program."""
    path = Path(feed or mkrooms.FEED)
    doc = mkrooms.load(str(path))
    ids = {r["id"] for e in doc["games"] for r in e.get("rooms") or [] if r["state"] == "newest"}
    files = [path.parent / p["file"] for p in doc.get("room_programs", []) if p["id"] in ids]
    if len(files) != 1:
        raise SystemExit("the feed names %d newest room programs: say which with --room" % len(files))
    return files[0]


def track_of(cue):
    return mkdisc.Track(cue.parent / mkdisc.parse_cue(cue)[0])


def state(cue, want, program):
    """("kept" | "swapped" | "rebuilt", why) for the disc at cue; want: pins.json's row."""
    if not cue.is_file():
        return "rebuilt", "not there"
    try:
        track = track_of(cue)
        for name in mkdisc.parse_cue(cue):
            if not (cue.parent / name).is_file():
                return "rebuilt", "%s is missing" % name
        roomdisc.check_disc(track)
        ids = roomdisc.parse_stamp(roomdisc.read_stamp(track) or b"")
    except (OSError, SystemExit) as x:
        return "rebuilt", str(x)
    if ids is None:
        return "rebuilt", "it has no stamp"
    if ("%08X" % ids.match_id, "%08X" % ids.data_crc) != (want["id"], want["data"]):
        return "rebuilt", "the game part changed"
    if ids.room_id != roomdisc.program_id(program):
        return "swapped", "room program %08X -> %08X" % (ids.room_id, roomdisc.program_id(program))
    return "kept", ""


def swap(cue, program):
    """program into the disc at cue: Track 01 is written whole beside the old one, checked, then takes its name."""
    track = track_of(cue)
    before = roomdisc.check_disc(track)
    roomdisc.put_program(track, program)
    new = track.path.with_name(track.path.name + ".new")
    try:
        new.write_bytes(track.data)
        check = mkdisc.Track(new)
        if roomdisc.check_disc(check) != before or roomdisc.room_id(check) != roomdisc.program_id(program):
            raise SystemExit("the disc did not read back right")
        os.replace(str(new), str(track.path))
    finally:
        if new.exists():
            new.unlink()


def fetch(disc, images, to):
    """The cue of disc's retail image, copied into the empty folder to when it is on another host."""
    if disc not in images:
        raise SystemExit("no image listed (needs %s)" % mkonline.GAMES[disc].source)
    host, _, path = images[disc].rpartition(":")
    folder = Path(path).expanduser()
    if host:
        folder = to
        ssh = subprocess.Popen(["ssh", host, "tar -C %s --exclude='._*' --exclude='@eaDir' -cf - ." % shlex.quote(path)],
                               stdout=subprocess.PIPE)
        tar = subprocess.run(["tar", "-C", str(to), "-xf", "-"], stdin=ssh.stdout)
        ssh.stdout.close()
        if ssh.wait() or tar.returncode:
            raise SystemExit("%s could not be copied" % images[disc])
    for cue in sorted(folder.glob("*.cue")):
        try:
            if mkonline.track01_md5(cue) == mkonline.GAMES[disc].md5:
                return cue
        except (OSError, SystemExit):
            pass
    raise SystemExit("%s has no image with Track 01 %s" % (images[disc], mkonline.GAMES[disc].md5))


def build(disc, retail, work):
    """(the cue of disc built by rebuild.py from the last commit, a note) in work."""
    (work / "sources.json").write_text(json.dumps({disc: str(retail)}), encoding="utf-8")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(HERE), stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    r = subprocess.run([sys.executable, str(HERE / "rebuild.py"), head, str(work / "out"), "--only", disc, "--keep-discs"],
                       cwd=str(HERE), env=dict(os.environ, AETHER_SOURCES=str(work / "sources.json")),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        res = json.loads((work / "out" / "result.json").read_text(encoding="utf-8"))["discs"][disc]
    except (OSError, KeyError, ValueError):
        raise SystemExit("rebuild.py: %s" % r.stdout.decode("utf-8", "replace").strip()[-300:])
    bad = [res["why"]] if not res["built"] else res.get("bad", []) + [p for ps in res["gates"].values() for p in ps]
    if bad:
        raise SystemExit("rebuild.py: " + "; ".join(bad))
    n = (res.get("tests") or [0, 0])[1]
    return mkonline.disc_cue(work / "out" / "discs", disc), "%d of its tests fail here" % n if n else ""


def replace(dest, new):
    """The folder new becomes dest; the old dest is deleted after that."""
    old = dest.with_name("." + dest.name + ".old")
    if dest.exists():
        dest.rename(old)
    new.rename(dest)
    shutil.rmtree(str(old), ignore_errors=True)


def tidy(folder):
    """What a run that was cut off left: a disc set aside goes back unless the new one is in its place."""
    shutil.rmtree(str(folder / WORK), ignore_errors=True)
    for old in folder.glob(".*.old"):
        dest = folder / old.name[1:-4]
        if dest.exists():
            shutil.rmtree(str(old))
        else:
            old.rename(dest)
    for new in folder.glob("*/*.bin.new"):
        new.unlink()


def update(folder, discs, wants, program, images, make=build, dry=False, say=print):
    """{disc: (what, why)}; make(disc, retail cue, work) -> (cue, note) builds one."""
    done, work = {}, folder / WORK
    if not dry:
        tidy(folder)
    for d in discs:
        cue = mkonline.disc_cue(folder, d)
        what, why = state(cue, wants[d], program) if d in wants else ("failed", "pins.json has no row for it")
        if not dry and what in ("swapped", "rebuilt"):
            try:
                if what == "rebuilt":
                    (work / "image").mkdir(parents=True)
                    new, note = make(d, fetch(d, images, work / "image"), work)
                    got, bad = state(new, wants[d], program)
                    if got == "swapped":
                        swap(new, program)
                        got, bad = state(new, wants[d], program)
                    if got != "kept":
                        raise SystemExit("the built disc is not the one pins.json names: " + bad)
                    replace(cue.parent, new.parent)
                    why = "; ".join(x for x in (why, note) if x)
                else:
                    swap(cue, program)
            except (OSError, SystemExit, subprocess.SubprocessError) as x:
                what, why = "failed", str(x)
            finally:
                shutil.rmtree(str(work), ignore_errors=True)
        done[d] = what, why
        say("%-8s %-8s %s" % (d, what, why))
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("discs", nargs="*", help="these discs, by code (default: every one of ours)")
    ap.add_argument("--folder", default=FOLDER)
    ap.add_argument("--images", default=IMAGES)
    ap.add_argument("--room", help="the room program's file (default: the feed's newest)")
    ap.add_argument("--dry-run", action="store_true", help="say what would be done, write nothing")
    a = ap.parse_args(argv)
    odd = [d for d in a.discs if d not in OURS]
    if odd:
        ap.error("not a disc of ours: " + ", ".join(odd))
    folder, images = Path(a.folder).expanduser(), Path(a.images).expanduser()
    program = Path(a.room).read_bytes() if a.room else newest_program().read_bytes()
    roomdisc.check_program(program)
    folder.mkdir(parents=True, exist_ok=True)
    with open(str(folder / ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("another update of %s is running" % folder)
        listed = json.loads(images.read_text(encoding="utf-8")) if images.is_file() else {}
        done = update(folder, a.discs or OURS, pins.load(), program, listed, dry=a.dry_run)
    for what in ("kept", "swapped", "rebuilt", "failed"):
        names = [d for d, (w, _) in done.items() if w == what]
        print("%s%-8s %2d  %s" % ("would be " if a.dry_run else "", what, len(names), " ".join(names)))
    return any(w == "failed" for w, _ in done.values())


if __name__ == "__main__":
    sys.exit(main())
