"""Going online is the user's choice (user, 2026-12-10): a console that powers on never dials unless the user turned
Online settings' "Go online at start" on (ONLINE.INI at_start=1, the menu writes it). /aether/DEBUG.INI (online at
once, redialled forever, the remote pad) is for our own test cards and kit only. So nothing the users get -- the Card
Manager, python -m omsat, the online service and its installers -- writes either. This scan holds that; its own check
proves it can fire."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = [ROOT / "manager" / d for d in ("VibeMenuCardManager.Core", "VibeMenuCardManager.UI", "VibeMenuCardManager.Cli")] + \
    [ROOT / "tools" / "omsat", ROOT / "online" / "service", ROOT / "online" / "dreampi"]
PATTERNS = (re.compile(r"DEBUG\.INI", re.I), re.compile(r"at_start\s*=\s*1"))


def offenders(roots):
    out = []
    for root in roots:
        for p in root.rglob("*"):
            if p.suffix.lower() not in (".cs", ".py", ".sh", ".ps1", ".axaml", ".json") or "bin" in p.parts or "obj" in p.parts:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            for pat in PATTERNS:
                if pat.search(text):
                    out.append("%s: %s" % (p.relative_to(ROOT if ROOT in p.parents else p.parent), pat.pattern))
    return out


def test_nothing_shipped_writes_debug_ini_or_go_online_at_start():
    assert offenders(SHIPPED) == []


def test_the_scan_finds_a_writer(tmp_path):
    (tmp_path / "a.py").write_text('open(card / "aether" / "DEBUG.INI", "w")\n')
    (tmp_path / "b.cs").write_text('File.WriteAllText(p, "at_start=1\\npop_all=0\\n");\n')
    (tmp_path / "c.py").write_text('x = "at_start=0"\n')
    assert len(offenders([tmp_path])) == 2
