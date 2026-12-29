import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "menu" / "views" / "gamelist.c"


def test_quiet_counter_if_else_is_not_split_by_the_preprocessor():
    s = SRC.read_text(encoding="utf-8")
    m = re.search(r"if \(k->fresh \|\| k->held\) g_quiet_frames = 0;(.*?)else if \(g_quiet_frames < 255u\) g_quiet_frames\+\+;", s, re.S)
    assert m, "the quiet counter's if/else was not found"
    between = m.group(1)
    assert "#if" not in between and "if (" not in between, f"the else binds elsewhere:{between!r}"
