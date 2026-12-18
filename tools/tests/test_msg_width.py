"""Message widths. om_fatal lines go to the 40-column NBG0 text layer (HWF-24), where om_text_put truncates at 40, so a
longer literal silently loses its tail: the 40-column rule still binds them. Since Task 13a, om_folders_status lines go
to the status toast, set in the proportional small face in the footer strip (menu/src/layout.h TOAST): a line wider than
the strip marquees (controller addendum 3) and is never abbreviated, so the gate there is the toast's 63-byte buffer
(menu/src/anim.h OM_TOAST_MSG) plus a measured report of which literals will scroll. Lines with an rc go through
om_msg_rc, whose suffix the toast keeps whole at the right of the strip."""
import re
from pathlib import Path

from omsat import uifont

MENU = Path(__file__).resolve().parents[2] / "menu"
CALL = re.compile(r'\b(om_fatal|om_folders_status)\(\s*"((?:[^"\\]|\\.)*)"')
TOAST_W = 310 - 10 + 1          # layout.h TOAST box
TOAST_MSG = 64                  # anim.h OM_TOAST_MSG (63 bytes + NUL)


def _literals():
    for p in sorted(MENU.rglob("*.c")):
        if "host-tests" in p.parts or "spikes" in p.parts or "out" in p.parts:
            continue
        for m in CALL.finditer(p.read_text(encoding="utf-8", errors="replace")):
            yield p.relative_to(MENU).as_posix(), m.group(1), m.group(2)


def test_there_are_literals_to_check():
    assert sum(1 for _, fn, _ in _literals() if fn == "om_fatal") >= 2, "gate would pass vacuously"
    assert sum(1 for _, fn, _ in _literals() if fn == "om_folders_status") >= 3, "gate would pass vacuously"


def test_fatal_literals_fit_40_columns():
    long = [(p, s, len(s)) for p, fn, s in _literals() if fn == "om_fatal" and len(s) > 40]
    assert not long, f"over 40 columns: {long}"


def test_status_literals_fit_the_toast_buffer_and_are_measured():
    m = uifont.load_metrics()
    rows = [(p, s, uifont.measure(m["small"], s)) for p, fn, s in _literals() if fn == "om_folders_status"]
    assert all(len(s.encode("utf-8")) < TOAST_MSG for _, s, _ in rows)
    assert all("…" not in s for _, s, _ in rows)            # never an ellipsis (addendum 3)
    # every literal status line in the menu today fits the strip without scrolling
    wide = [(p, s, w) for p, s, w in rows if w > TOAST_W]
    assert not wide, f"would marquee: {wide}"


# B2 (hardware 2026-11-23: text cut off on the import saves screens). The import (2026-11-27) is a page of the Manage
# Saves popup: its strings are test_popgeom.c's; the launcher's own import screen is gone (0.2). Its notices
# (pgsbak.c) keep a one-cell margin each side of the 40-column text layer.
LSEQ = MENU / "launcher" / "lseq.c"
STR = r'"((?:[^"\\]|\\.)*)"'


def test_launcher_import_notices_fit_with_a_margin():
    s = (MENU / "launcher" / "pgsbak.c").read_text(encoding="utf-8")
    long = [t for t in re.findall(r'strcpy\(notice,\s*' + STR, s) if len(t) > 38]
    assert not long, f"import notices over 38 columns: {long}"


def test_in_game_reset_is_the_shown_name():   # user decision 2026-11-23: "Soft reset" is shown as "In Game Reset"
    ov = (MENU / "views" / "ovdraw.c").read_text(encoding="utf-8")
    ls = LSEQ.read_text(encoding="utf-8")
    assert '[OM_OVR_IGR] = "In Game Reset"' in ov
    assert '"IN GAME RESET: ON"' in ls and '"IN GAME RESET: OFF"' in ls
    assert '"Soft reset"' not in ov and '"SOFT RESET' not in ls
