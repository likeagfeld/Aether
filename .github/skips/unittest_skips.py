"""python .github/skips/unittest_skips.py <the arguments of python -m unittest>

Runs unittest as `python -m unittest` does and writes every skipped test's name and reason to the job's record
(guard.py reads it). A skip raised in setUpClass or setUpModule is one line in unittest's own output, whatever the
number of tests it takes with it: here it is one record per test. SKIPS_LABEL: a prefix for the names, for a job
that runs several folders whose test modules share names. Python 3.7 and later.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[0] = os.getcwd()                       # as -m does; this script's own folder is not the tests' business
sys.path.insert(1, HERE)
import guard                                    # noqa: E402
sys.path.remove(HERE)

_HOLDER = re.compile(r"^(setUpClass|setUpModule) \((.+)\)$")


def flatten(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            for x in flatten(t):
                yield x
        else:
            yield t


def skipped_names(loaded, skips):
    """loaded: the id of every test before the run. skips: (id, reason) as unittest reported them.
    Returns {name: reason}, a class's or module's skip spread over its tests."""
    out = {}
    for tid, reason in skips:
        m = _HOLDER.match(tid)
        if not m:
            out.setdefault(tid, reason)
            continue
        inside = [i for i in loaded if i.startswith(m.group(2) + ".")]
        for i in inside or ["%s.* (%s, no test counted)" % (m.group(2), m.group(1))]:
            out.setdefault(i, reason)
    return out


class Result(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super(Result, self).__init__(*a, **k)
        self.skip_ids = []

    def addSkip(self, test, reason):
        super(Result, self).addSkip(test, reason)
        case = getattr(test, "test_case", test)             # a skip inside a subTest counts for its test
        self.skip_ids.append((case.id(), reason))


class Runner(unittest.TextTestRunner):
    resultclass = Result

    def run(self, test):
        loaded = [t.id() for t in flatten(test)]
        result = super(Runner, self).run(test)
        label = os.environ.get("SKIPS_LABEL", "")
        names = skipped_names(loaded, result.skip_ids)
        guard.record([((label + ":" if label else "") + n, r) for n, r in names.items()])
        return result


if __name__ == "__main__":
    sys.argv[0] = "python -m unittest"          # as unittest's own __main__ names itself (a test's argparse prints it)
    unittest.main(module=None, testRunner=Runner)
