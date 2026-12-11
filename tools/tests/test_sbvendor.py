import hashlib
import json
import re

from omsat import sbvendor as V


def test_the_vendored_tree_is_the_pinned_commits():
    assert V.check() == []


def test_the_pin_is_one_commit_everywhere():
    p = V.pin()
    assert re.fullmatch(r"[0-9a-f]{40}", p["commit"]) and re.fullmatch(r"[0-9a-f]{40}", p["tree"])
    games = json.loads((V.ROOT / "online" / "games" / "aether_online_games.json").read_text(encoding="utf-8"))
    assert games["switchboard"] == V.short()
    cs = (V.ROOT / "manager" / "VibeMenuCardManager.Core" / "Online" / "SwitchboardManifest.cs").read_text(encoding="utf-8")
    assert re.search(r'Commit = "([0-9a-f]+)"', cs).group(1) == V.short()


def test_the_helper_entry_is_the_vendored_helper():
    h = V.pin()["helper"]
    assert h["sha256"] == hashlib.sha256(V.helper_bytes()).hexdigest()
    assert h["url"].endswith("/%s/helper/sbhelper.py" % V.pin()["commit"])
