"""The skipped tests of a runner job are pinned: .github/skips/<job>.txt names each one with its reason.

    python .github/skips/guard.py junit FILE.xml        record pytest's skips (pytest --junitxml)
    python .github/skips/guard.py trx DIR               record dotnet test's skips (--logger trx)
    python .github/skips/guard.py text LABEL FILE       record a shell test's lines that start with SKIPPED
    python .github/skips/guard.py check JOB             compare the record with the pin; write the job summary

unittest's skips are recorded by unittest_skips.py. `check` fails the job when a test skips that the pin does not
name, when a pinned test skips for another reason, and when a pinned test no longer skips (take its line out, so it
cannot go back to skipping unseen). A green job then says: these tests did not run, for these reasons, and no other.
The pin is the runner's: a PC with game images or a built tree skips less. On a failure the log prints the whole
file as the run found it. Python 3.7 and later.
"""
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FOUND = os.environ.get("SKIPS_FOUND") or os.path.join(ROOT, "build", "skips", "found.tsv")     # build/ is ignored


def clean(reason):
    """one line, without this checkout's own folder (a fork's runner has another)"""
    r = (reason or "").replace(ROOT, ".").replace(ROOT.replace("\\", "/"), ".")
    return re.sub(r"\s+", " ", r).strip()


def record(pairs):
    os.makedirs(os.path.dirname(FOUND), exist_ok=True)
    with open(FOUND, "a", encoding="utf-8", newline="\n") as f:
        for name, reason in pairs:
            f.write("%s\t%s\n" % (re.sub(r"\s+", " ", name).strip(), clean(reason)))


def from_junit(path):
    out = []
    for case in ET.parse(path).getroot().iter("testcase"):
        s = case.find("skipped")
        if s is not None:
            out.append(("%s::%s" % (case.get("classname"), case.get("name")), s.get("message") or s.text or ""))
    return out


def from_trx(folder):
    files = sorted(glob.glob(os.path.join(folder, "**", "*.trx"), recursive=True))
    if not files:
        raise SystemExit("guard: no .trx file under %s: the test run left no result to read" % folder)
    out = []
    for path in files:
        for r in [e for e in ET.parse(path).getroot().iter() if e.tag.endswith("}UnitTestResult")]:
            if r.get("outcome") != "NotExecuted":
                continue
            msg = [e.text for e in r.iter() if e.tag.endswith("}Message") or e.tag.endswith("}StdOut")]
            out.append((r.get("testName"), (msg[0] if msg else "") or ""))
    return out


def from_text(label, path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return [("%s:%s" % (label, line.strip()), "") for line in f if line.startswith("SKIPPED")]


def read_tsv(path):
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line and not line.startswith("#"):
                    name, _, reason = line.partition("\t")
                    out[name] = reason
    return out


def compare(pin, found):
    """(new, changed, gone): names that skip unpinned, that skip for another reason, that no longer skip"""
    new = sorted(n for n in found if n not in pin)
    changed = sorted(n for n in found if n in pin and pin[n] != found[n])
    gone = sorted(n for n in pin if n not in found)
    return new, changed, gone


def by_reason(found):
    groups = {}
    for name, reason in found.items():
        groups.setdefault(reason or "(no reason given)", []).append(name)
    return sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))


def summary(job, pin, found, new, changed, gone):
    cell = lambda s: s.replace("|", "\\|")                                              # noqa: E731
    bad = len(new) + len(changed) + len(gone)
    L = ["### Skipped tests, %s: %d (pinned: %d) %s" % (job, len(found), len(pin), "FAILED" if bad else "as pinned"), ""]
    for title, names, why in (("NEW, not in the pin", new, lambda n: found[n]),
                              ("Skips for another reason than pinned", changed, lambda n: "%s (pinned: %s)" % (found[n], pin[n])),
                              ("Pinned, and no longer skipped: take the line out", gone, lambda n: pin[n])):
        if names:
            L += ["**%s: %d**" % (title, len(names)), ""] + ["- `%s`: %s" % (n, cell(why(n))) for n in names] + [""]
    if found:
        L += ["| Tests | Reason |", "|---|---|"] + ["| %d | %s |" % (len(v), cell(k)) for k, v in by_reason(found)] + [""]
        L += ["<details><summary>Every name</summary>", ""] + ["- `%s`" % n for n in sorted(found)] + ["", "</details>", ""]
    return "\n".join(L)


def check(job):
    pin_path = os.path.join(HERE, job + ".txt")
    pin, found = read_tsv(pin_path), read_tsv(FOUND)
    new, changed, gone = compare(pin, found)
    text = summary(job, pin, found, new, changed, gone)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print("skipped: %d, pinned: %d, new: %d, another reason: %d, no longer skipped: %d"
          % (len(found), len(pin), len(new), len(changed), len(gone)))
    for k, v in by_reason(found):
        print("%6d  %s" % (len(v), k))
    if not (new or changed or gone):
        return 0
    for title, names in (("NEW SKIP", new), ("ANOTHER REASON", changed), ("NO LONGER SKIPPED", gone)):
        for n in names:
            print("%s: %s\t%s" % (title, n, found.get(n, pin.get(n))))
    print("guard: the skipped tests are not the pinned ones. If that is meant, .github/skips/%s.txt becomes:" % job)
    print("----8<---- %s.txt" % job)
    for n in sorted(found):
        print("%s\t%s" % (n, found[n]))
    print("---->8----")
    return 1


def main(argv):
    if len(argv) == 2 and argv[0] == "junit":
        record(from_junit(argv[1]))
    elif len(argv) == 2 and argv[0] == "trx":
        record(from_trx(argv[1]))
    elif len(argv) == 3 and argv[0] == "text":
        record(from_text(argv[1], argv[2]))
    elif len(argv) == 2 and argv[0] == "check":
        return check(argv[1])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
