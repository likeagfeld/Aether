"""check_names.py [--prove]: finds a name that is gone (an attribute, a function, an argument) in sbhelper.py and in the tools
that reach into it, without running them. It needs mypy; GitHub runs it. See "Types" in parts/README.md."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = "sbhelper.py"
TOOLS = ["lab_mode.py", "lab_game.py", "lab_seats.py", "../rig/sbdiag.py", "../rig/hostile_peer.py",
         "../rig/lsharness.py", "../rig/twocon.py"]
MYPY = ["--check-untyped-defs", "--no-strict-optional", "--ignore-missing-imports", "--no-error-summary",
        "--cache-dir=" + os.devnull]
KINDS = re.compile(r"\[(attr-defined|call-arg|name-defined)\]$")
# --prove: (file, a name, what it is taken for): both were broken like this by a rename
FAULTS = [("../rig/sbdiag.py", "self.session_file.path", "self.path"),
          (HELPER, "self.L.news.tell(", "self.L.rooms._tell("),
          (HELPER, "self.rooms.by_id", "self.rooms.rooms"),
          (HELPER, "def rooms_body(", "def rooms_page("),
          ("../rig/lsharness.py", "sb.LsFeed(", "sb.LockFeed(")]


def missing(here):
    """The names that are missing, a line each. A tool's own names are its own matter."""
    got = subprocess.run([sys.executable, "-m", "mypy"] + MYPY + [HELPER] + TOOLS, cwd=here, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, universal_newlines=True)
    if got.returncode not in (0, 1):
        raise SystemExit("mypy did not run: " + got.stdout)
    with open(os.path.join(here, HELPER), encoding="utf-8") as f:
        ours = set(re.findall(r"^class (\w+)", f.read(), re.M)) | {"sbhelper"}
    return [l for l in got.stdout.splitlines() if KINDS.search(l) and
            (l.startswith(HELPER) or "[call-arg]" in l or "Module has no" in l or
             ours & set(re.findall(r'"(\w+)', l)))]


def prove():
    """The faults the check does not see, on a copy."""
    unseen = []
    for file, name, other in FAULTS:
        with tempfile.TemporaryDirectory() as d:
            for part in ("helper", "rig"):
                shutil.copytree(os.path.join(HERE, "..", part), os.path.join(d, part))
            path = os.path.join(d, "helper", file)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if name not in text:
                unseen.append("%s: %s is not there" % (file, name))
                continue
            with open(path, "w", encoding="utf-8") as f:
                f.write(text.replace(name, other))
            if not missing(os.path.join(d, "helper")):
                unseen.append("%s: %s for %s is not found" % (file, other, name))
    return unseen


def main(argv):
    wrong = missing(HERE) or (prove() if "--prove" in argv else [])
    print("\n".join(wrong) or "no name is missing" + ("; %d of %d faults found" % ((len(FAULTS),) * 2) if argv else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
