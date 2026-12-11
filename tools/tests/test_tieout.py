"""omsat.tieout: the release docs tie out with the feed, the helper's seats, the version and the images; each check
fires on its own mistake."""
from pathlib import Path

from omsat import tieout

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
CREDITS = (ROOT / "CREDITS.md").read_text(encoding="utf-8")
IMAGES = {p.name for p in (ROOT / "docs" / "images").iterdir() if p.is_file()}
FEED = [
    {"disc": "SBBOMB", "title": "SATURN BOMBERMAN", "seats": 10, "min_players": 2, "players_per_saturn": 1, "hardware": "untested"},
    {"disc": "SBDHL", "title": "DIE HARD ARCADE 2P", "seats": 2, "min_players": 2, "players_per_saturn": 1, "hardware": "untested"},
    {"disc": "SBWH4", "title": "WINTER HEAT 4P", "seats": 4, "min_players": 2, "players_per_saturn": 1, "hardware": "untested"},
    {"disc": "SBGH", "title": "GUARDIAN HEROES", "seats": 6, "min_players": 2, "players_per_saturn": 1, "hardware": "untested"},
]
HELPER = tieout._helper()


def run(readme=README, feed=FEED, notes="Saturn Bomberman, Die Hard Arcade, Winter Heat and Guardian Heroes", seats=None, images=IMAGES,
        cm="Make Aether Online discs Set up Aether Online Add games Gather from my folders View recent log Update helper Send feedback Save changes",
        menu="Go online at start", final=False):
    return tieout.check(readme, CREDITS, notes, feed, seats or HELPER.game_seats, HELPER.K_LOCKSTEP, "0.3", images, cm, menu, final)


def test_the_docs_as_they_are_tie_out():
    assert run() == []


def test_each_check_fires():
    assert any("players" in p for p in run(readme=README.replace("2 to 10 (1 on each Saturn)", "2 to 10 (2 on each Saturn)")))
    assert any("tested" in p for p in run(feed=[dict(FEED[0], hardware="proven")] + FEED[1:]))
    assert any("written for" in p for p in run(feed=FEED + [dict(FEED[2], disc="SBVON", title="VIRTUAL ON")]))
    assert any("helper's" in p for p in run(seats=lambda t: (8, HELPER.K_LOCKSTEP) if "BOMBERMAN" in t else HELPER.game_seats(t)))
    assert any("VibeMenu" in p for p in run(readme=README + "\nVibeMenu\n"))
    assert any("0.2" in p for p in run(readme=README + "\nAether 0.2\n"))
    assert any("not shown" in p for p in run(images=IMAGES | {"stale.webp"}))
    assert any("not there" in p for p in run(images=IMAGES - {"online-room.webp"}))
    assert any("Go online at start" in p for p in run(menu=""))
    assert any("Update helper" in p for p in run(cm="Make Aether Online discs"))
    assert any("placeholders" in p for p in run(notes="Saturn Die Winter Guardian {{COMMIT}}", final=True))
    assert run(notes="Saturn Die Winter Guardian {{COMMIT}}") == []                   # a draft keeps them


def test_the_helpers_seats_match_the_feeds_three_games():
    for g in FEED:
        assert HELPER.game_seats(g["title"])[:2] == (g["seats"], HELPER.K_LOCKSTEP), g["title"]
