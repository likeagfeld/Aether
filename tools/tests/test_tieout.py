"""omsat.tieout: the release docs tie out with the feed, the helper's seats, the version and the images; each check
fires on its own mistake."""
from pathlib import Path

from omsat import aetherfeed, tieout

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
CREDITS = (ROOT / "CREDITS.md").read_text(encoding="utf-8")
IMAGES = {p.name for p in (ROOT / "docs" / "images").iterdir() if p.is_file()}
# the feed's offered games (online/aether/games.json)
FEED = aetherfeed.offered(aetherfeed.load(ROOT / "online" / "aether" / "games.json"))
NOTES = " ".join(g["title"].split(" ")[0].title() for g in FEED)
HELPER = tieout._helper()


def run(readme=README, feed=FEED, notes=NOTES, seats=None, images=IMAGES,
        cm="Make Aether Online discs Aether Online Lite: make a disc for another drive or burning Check for updates in a folder One .bin file Set up Aether Online Add games Gather from my folders View recent log Update helper Send feedback Save changes",
        menu="Go online at start", final=False):
    return tieout.check(readme, CREDITS, notes, feed, seats or HELPER.game_seats, HELPER.K_LOCKSTEP, "0.3", images, cm, menu, final)


def test_the_docs_as_they_are_tie_out():
    assert run() == []


def test_each_check_fires():
    assert any("players" in p for p in run(readme=README.replace("2 to 10 (1 on each Saturn)", "2 to 10 (2 on each Saturn)")))
    bomb = next(i for i, g in enumerate(FEED) if g["disc"] == "SBBOMB")
    unplayed = dict(FEED[bomb]); unplayed.pop("played")
    assert any("played" in p for p in run(feed=FEED[:bomb] + [unplayed] + FEED[bomb + 1:]))
    assert any("Lite" in p for p in run(feed=FEED[:bomb] + [dict(FEED[bomb], lite=False)] + FEED[bomb + 1:]))
    wh = next(i for i, g in enumerate(FEED) if g["disc"] == "SBWC2")
    assert any("played" in p for p in run(feed=FEED[:wh] + [dict(FEED[wh], played="2026-12-14")] + FEED[wh + 1:]))
    assert any("written for" in p for p in run(feed=FEED + [dict(FEED[2], disc="SBOTHER", title="ANOTHER GAME", match_id="0BADF00D")]))
    assert any("helper's" in p for p in run(seats=lambda t, i=0: (8, HELPER.K_LOCKSTEP) if "BOMBERMAN" in t else HELPER.game_seats(t, i)))
    assert any("VibeMenu" in p for p in run(readme=README + "\nVibeMenu\n"))
    assert any("0.2" in p for p in run(readme=README + "\nAether 0.2\n"))
    assert any("not shown" in p for p in run(images=IMAGES | {"stale.webp"}))
    assert any("not there" in p for p in run(images=IMAGES - {"online-room.webp"}))
    assert any("Go online at start" in p for p in run(readme=README + "\nGo online at start\n", menu=""))
    assert any("Update helper" in p for p in run(readme=README + "\nUpdate helper\n", cm="Make Aether Online discs"))
    assert any("placeholders" in p for p in run(notes=NOTES + " {{COMMIT}}", final=True))
    assert run(notes=NOTES + " {{COMMIT}}") == []                   # a draft keeps them


def test_the_helpers_seats_match_the_feeds_three_games():
    for g in FEED:
        assert HELPER.game_seats(g["title"], int(g["match_id"], 16))[:2] == (g["seats"], HELPER.K_LOCKSTEP), g["title"]


def test_the_helpers_seats_are_read_by_match_id():
    """switchboard 022907f keys Die Hard and Winter Heat by match id only (ROOM_ID_ONLY): by title they read as relay."""
    by_title = lambda t, i=0: HELPER.game_seats(t)
    assert any("DIE HARD ARCADE" in p for p in run(seats=by_title))
    assert not any("seats" in p for p in run())


def _row(readme, game, played):
    """The README with one game's "Played on real Saturns" cell replaced."""
    out, n = [], 0
    for line in readme.split("\n"):
        if line.startswith("| %s |" % game):
            line, n = line[:line.rstrip("|").rstrip().rfind("|") + 1] + (" %s |" % played if played else "  |"), n + 1
        out.append(line)
    assert n == 1, game
    return "\n".join(out)


def _played_cases():
    """(what is wrong, problems) for every way the played cell can be wrong, and the one way it is right."""
    bomb = next(i for i, g in enumerate(FEED) if g["disc"] == "SBBOMB")
    undated = dict(FEED[bomb]); undated.pop("played")
    return [("untested on a game with a played date", run(readme=_row(README, "Saturn Bomberman", "untested"))),
            ("an empty cell on a game with a played date", run(readme=_row(README, "Saturn Bomberman", ""))),
            ("an empty cell on a game without one", run(readme=_row(README, "WarCraft II", ""))),
            ("a tick on a game without one", run(readme=_row(README, "WarCraft II", tieout.TICK))),
            ("another word on a game without one", run(readme=_row(README, "WarCraft II", "not yet"))),
            ("a tick on a game whose date the feed lost", run(feed=FEED[:bomb] + [undated] + FEED[bomb + 1:]))]


def test_an_offered_game_without_a_played_date_reads_untested_and_nothing_else():
    """The one rule: a tick when the feed has a played date, the word "untested" when it has none. No empty cell."""
    assert tieout.played_cell({"played": "2026-12-12"}) == tieout.TICK
    assert tieout.played_cell({"played": None}) == tieout.played_cell({}) == tieout.played_cell({"played": ""}) == "untested"
    assert not any("played" in p for p in run())
    for what, problems in _played_cases():
        assert sum("played" in p for p in problems) == 1, what


def test_a_weakened_played_rule_is_caught(monkeypatch):
    """Mutations of the rule: each must make a case above pass that should not, or break the docs as they are."""
    rule = tieout.played_cell
    mutants = {"the old rule: an empty cell without a date": lambda g: tieout.TICK if g.get("played") else "",
               "untested for every game": lambda g: "untested",
               "a tick for every game": lambda g: tieout.TICK,
               "the rule turned round": lambda g: "untested" if g.get("played") else tieout.TICK,
               "a game without the field is taken as played": lambda g: tieout.TICK if g.get("played", "x") else "untested"}
    for name, mutant in mutants.items():
        monkeypatch.setattr(tieout, "played_cell", mutant)
        caught = any("played" in p for p in run()) or any(sum("played" in p for p in ps) != 1 for _, ps in _played_cases())
        monkeypatch.setattr(tieout, "played_cell", rule)
        assert caught, name
