"""R11's switchboard, vendored unmodified at one pinned commit (online/switchboard/), and its pin (online/switchboard.json).

Aether makes its online discs only with switchboard's own mkonline.py and mkmanifest.py, and runs switchboard's own
helper (helper/sbhelper.py): both from the vendored tree, never a copy. The pin file names the commit, its git tree id
(so "unmodified" is one comparison: the vendored folder's tree id is the commit's) and the helper the Aether service
installs and updates to (version, SHA-256 and raw URL at the pinned commit).

    python -m omsat.sbvendor check                 the vendored tree is the pinned commit's, byte for byte
    python -m omsat.sbvendor vendor CLONE COMMIT   replace online/switchboard with COMMIT's tree from a switchboard
                                                   clone, and write the pin (the helper's version is its own VERSION)

After a vendor: python -m omsat.sbmanifest check (R11's feed against the vendored games.json) and
SwitchboardManifest.Commit in the Card Manager; commit them together.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "online/switchboard"
VENDORED = ROOT / PREFIX
PIN_FILE = ROOT / "online" / "switchboard.json"
REPO = "R11/switchboard"
HELPER = "helper/sbhelper.py"
RAW = "https://raw.githubusercontent.com/%s/%s/%s"


class VendorError(Exception):
    pass


def git(*args: str, cwd: Path = ROOT, data: bool = False):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True)
    if r.returncode:
        raise VendorError("git %s: %s" % (" ".join(args), r.stderr.decode(errors="replace").strip()))
    return r.stdout if data else r.stdout.decode().strip()


def pin() -> dict:
    return json.loads(PIN_FILE.read_text(encoding="utf-8"))


def short() -> str:
    """The pinned commit as the games list and the Card Manager write it (7 hex digits)."""
    return pin()["commit"][:7]


def helper_bytes(commit: str | None = None) -> bytes:
    """The helper as git holds it (LF), the bytes GitHub's raw URL serves: from the index, or from a commit."""
    return git("show", ("%s:%s/%s" % (commit, PREFIX, HELPER)) if commit else (":%s/%s" % (PREFIX, HELPER)), data=True)


def check() -> list[str]:
    """Problems: the vendored tree is not the pinned commit's, the working tree differs from it, or the helper entry
    does not describe its helper."""
    p, problems = pin(), []
    tree = git("write-tree", "--prefix=%s/" % PREFIX)
    if tree != p["tree"]:
        problems.append("%s is tree %s in the index, not %s (%s at %s)" % (PREFIX, tree, p["tree"], p["repo"], p["commit"]))
    changed = "\n".join(x for x in (git("diff", "--name-only", "--", PREFIX),
                                    git("ls-files", "--others", "--exclude-standard", "--", PREFIX)) if x)
    if changed:
        problems.append("%s differs from the index (vendored files are never edited):\n%s" % (PREFIX, changed))
    h = p["helper"]
    if hashlib.sha256(helper_bytes()).hexdigest() != h["sha256"]:
        problems.append("the pin's helper sha256 is not %s/%s's" % (PREFIX, HELPER))
    v = re.search(rb"(?m)^VERSION = (\d+)", helper_bytes())
    if h["version"] != (int(v.group(1)) if v else 0):
        problems.append("the pin's helper version is not the helper's VERSION")
    if h["url"] != RAW % (p["repo"], p["commit"], HELPER):
        problems.append("the pin's helper url is not %s at the pinned commit" % HELPER)
    return problems


def vendor(clone: Path, commit: str) -> dict:
    if git("status", "--porcelain", "--", PREFIX):
        raise VendorError("%s has uncommitted changes" % PREFIX)
    full = git("rev-parse", "--verify", commit + "^{commit}", cwd=clone)
    tree = git("rev-parse", full + "^{tree}", cwd=clone)
    git("fetch", "--quiet", "--no-tags", str(clone), full)
    if VENDORED.exists():
        git("rm", "-r", "-q", "--", PREFIX)
    git("read-tree", "--prefix=%s/" % PREFIX, "-u", tree)
    data = helper_bytes()
    sha = hashlib.sha256(data).hexdigest()
    v = re.search(rb"(?m)^VERSION = (\d+)", data)
    version = int(v.group(1)) if v else 0      # what the service's status shows as helper_version
    p = {"repo": REPO, "commit": full, "tree": tree,
         "helper": {"version": version, "sha256": sha, "url": RAW % (REPO, full, HELPER)}}
    PIN_FILE.write_text(json.dumps(p, indent=2) + "\n", encoding="utf-8", newline="\n")
    git("add", "--", str(PIN_FILE.relative_to(ROOT)))
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    v = sub.add_parser("vendor")
    v.add_argument("clone", type=Path)
    v.add_argument("commit")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "vendor":
            p = vendor(a.clone, a.commit)
            print("vendored %s at %s (tree %s), helper version %d" % (p["repo"], p["commit"], p["tree"], p["helper"]["version"]))
        problems = check()
    except VendorError as e:
        print("error: %s" % e)
        return 1
    for x in problems:
        print("PROBLEM: " + x)
    print("%s: %s at %s, %s" % (PREFIX, pin()["repo"], short(), "unmodified" if not problems else "%d problem(s)" % len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
