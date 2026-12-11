"""omsat.sbdiscs: Aether Online discs are switchboard's own, made by its mkonline.py at the pin."""
import hashlib
import json

import pytest

from omsat import sbdiscs


def test_the_list_names_every_disc_and_the_image_it_needs():
    lines = sbdiscs.listing()
    assert any(ln.startswith("SBDHL ") and "FE60B651" in ln and "cf92e7e4283e4b00a74855d5ec98a35f" in ln for ln in lines)
    assert not any(ln.startswith(("SBLOBBY", "SBLINK")) for ln in lines)


def test_the_kit_builds_with_the_pinned_games_jsons_version_and_commit(tmp_path):
    """build.sh's git defaults would read this checkout (the kit's copy is inside it): SBLINK would carry Aether's commit."""
    env = sbdiscs._env(tmp_path, None)
    sb = sbdiscs.manifest()["switchboard"]
    assert (env["LOBBY_VERSION"], env["LT_COMMIT"]) == (sb["version"], sb["commit"]) == ("261204", "128973a")
