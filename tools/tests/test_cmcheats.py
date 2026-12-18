"""omsat.cmcheats: CMGSCCC's archived Saturn pages (title + region mapping, this source only)."""
from omsat import archeats as ar, cmcheats as cm
from omsat.gamesdb import GameRecord

PAGE = '''<table border=1 align=center cellspacing=1 cellpadding=5 width=90%>
<tr><td bgcolor=#000000>Albert Odyssey</tr>
<tr><td><b><u>.: [Codes By] :.</u></b><p> &nbsp &nbsp Code Master &amp; Sage</p>
</tr></table><table>
<tr><td>M</td><td>Master Code</td><td width=175>F6000914 C305<br>B6002800 0000</tr>
<tr><td bgcolor=#000000 colspan=3><b>Hero Codes</tr>
<tr><td>1</td><td>Max HP</td><td>16036694 270F</tr>
<tr><td>13</td><td>Experience Modifier</td><td>160366B2 <a href="/x">????</tr>
</table>'''


def test_parse_and_convert():
    p = cm.parse_page(PAGE)
    assert p["title"] == "Albert Odyssey" and p["by"] == "Code Master & Sage"
    c = ar.convert(ar.parse_cht(cm.to_cht(p)))
    assert c.master == (0x06000914, 0xC305) and [(x.name, x.codes) for x in c.cheats] == [
        ("Hero: Max HP", [(0x06036694, 0x270F, 1)])]
    assert c.dropped == {"placeholder": 1}
    assert cm.parse_page("<html>nothing</html>") is None


def test_map_by_title_and_region():
    recs = [GameRecord("T-12705H", "Albert Odyssey - Legend of Eldean", region_flags=4),
            GameRecord("T-1G", "Shining Force III", region_flags=1), GameRecord("T-2G", "Shining Force III", region_flags=1),
            GameRecord("81000", "The Horde", region_flags=4)]
    pages = {"sat_1.html": {"title": "Albert Odyssey - Legend of Eldean", "by": "", "rows": []},
             "sati_2.html": {"title": "Shining Force III", "by": "", "rows": []},
             "sat_3.html": {"title": "Horde", "by": "", "rows": []},
             "sati_4.html": {"title": "Horde", "by": "", "rows": []},
             "sat_5.html": None}
    f = cm.map_pages(pages, recs)
    assert f["files"]["sat_1.html"]["key"] == "T-12705H" and f["files"]["sat_3.html"]["key"] == "81000"
    assert f["files"]["sati_2.html"]["key"] is None and "several" in f["files"]["sati_2.html"]["why"]
    assert f["files"]["sati_4.html"]["key"] is None                    # the import section: region J only
    assert f["counts"] == {"mapped": 2, "no_title": 1, "several": 1, "no_page": 1}
