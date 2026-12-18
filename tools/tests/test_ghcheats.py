"""omsat.ghcheats: GameHacking.org's Saturn codes into CHEATS.PAK (index parse, export normalising, strict mapping)."""
from omsat import archeats as ar, ghcheats as gh
from omsat.gamesdb import GameRecord

INDEX = '''<tr> <th class="active" colspan="8">Panzer Dragoon Saga </th> </tr> <tr> <td><a href="/game/84339">(USA)</a></td>
 <td class="text-center">MK-81307</td> <td class="text-center">0K</td> <td class="text-center"></td>
 <td class="text-center">63</td> </tr> <tr> <th class="active" colspan="8">Akumajou Dracula X </th> </tr>
 <tr> <td><a href="/game/82661">(Jpn)</a></td> <td class="text-center">T-9527G (VS010-J1)</td>
 <td class="text-center">0K</td> <td class="text-center"></td> <td class="text-center">69</td> </tr>'''

EXPORT = '''cheats = 3

cheat0_desc = "Master Code"
cheat0_code = "F6000914 C305+B6002800 0000"
cheat0_enable = false

cheat1_desc = "Infinite HP"
cheat1_code = "1604A6CC 270F"
cheat1_enable = false

cheat2_desc = "Bypass Error Message for USA/PAL Version"
cheat2_code = "16002EB0 0009"
cheat2_enable = false
'''


def test_index_and_serial():
    rows = gh.parse_index(INDEX)
    assert [(r["id"], r["title"], r["version"], r["serial"], r["codes"]) for r in rows] == [
        ("84339", "Panzer Dragoon Saga", "(USA)", "MK-81307", 63),
        ("82661", "Akumajou Dracula X", "(Jpn)", "T-9527G (VS010-J1)", 69)]
    assert gh.serial_of("T-9527G (VS010-J1)") == "T-9527G" and gh.serial_of("") == ""


def test_export_converts():
    c = ar.convert(ar.parse_cht(gh.normalise(EXPORT)))
    assert c.master == (0x06000914, 0xC305) and c.location == 0x06002800
    # 0.2: the bypass writes the IP's own code past the IGR stub, which the editor's rule now allows (the build ships it
    # as a required row instead, tools/data/cheats/required.json)
    assert [(x.name, x.codes) for x in c.cheats] == [("Infinite HP", [(0x0604A6CC, 0x270F, 1)]),
                                                     ("Bypass Error Message for USA/P", [(0x06002EB0, 9, 1)])]
    assert c.dropped == {}


def test_map_is_strict():
    recs = [GameRecord("81307", "Panzer Dragoon Saga", region_flags=4), GameRecord("T-9527G", "Dracula X", region_flags=1)]
    games = {"84339": {"title": "Panzer Dragoon Saga", "version": "(USA)", "serial": "MK-81307", "codes": 3},
             "1": {"title": "Akumajou Dracula X", "version": "(Jpn)", "serial": "T-9527G (VS010-J1)", "codes": 2},
             "5": {"title": "Hexen", "version": "(USA)", "serial": "MK-81307", "codes": 5},   # another game's serial
             "2": {"title": "Y", "version": "(Eur)", "serial": "", "codes": 4},
             "3": {"title": "Z", "version": "(USA)", "serial": "T-95", "codes": 4},
             "4": {"title": "none", "version": "(USA)", "serial": "T-1G", "codes": 0}}
    f = gh.map_games(games, recs, {})["files"]
    assert f["game_84339.cht"]["key"] == "81307" and f["game_1.cht"]["key"] == "T-9527G"
    assert f["game_2.cht"]["key"] is None and f["game_3.cht"]["key"] is None     # no serial / only a prefix
    assert "game_4.cht" not in f                                                  # no codes: no file
    assert f["game_5.cht"]["key"] is None and "not this title" in f["game_5.cht"]["why"]
