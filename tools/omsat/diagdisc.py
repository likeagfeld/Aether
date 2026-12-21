"""The Aether Online Diagnostics Tool on a card, as the Card Manager puts it there (Core/Online/DiagnosticsDisc.cs):
the switchboard's link test disc (online/sb/build.sh's SBLINK) in AetherOnlineGames under its games.json name, named
as mkonline.py names a disc it copies ("<Name>.cue", "<Name> (Track 1).bin"); a copy that is already it is left
alone, a stale one rewritten, and another folder holding a link test disc (an older name) removed after."""
import hashlib
import json
import shutil
from pathlib import Path

from .online_idx import ROOT, _reader

CODE = "SBLINK"
MATCH_ID = 0x4C4E4B54           # linktest's LT_MATCH ("LNKT")
FOLDER = "AetherOnlineGames"
BUILT = ROOT / "online" / "sb" / "build" / CODE / (CODE + ".bin")


def name() -> str:
    discs = json.loads((ROOT / "online" / "games.json").read_text(encoding="utf-8"))["discs"]
    return next((d["name"] for d in discs if d["disc"] == CODE), "Aether Online Diagnostics Tool")


def ensure(card: Path, bin_bytes: bytes | None) -> list[str]:
    """Puts bin_bytes on the card (see the module); returns what changed. None: nothing (no built disc here)."""
    steps: list[str] = []
    if bin_bytes is None:
        return steps
    n = name()
    online = Path(card) / FOLDER
    d = online / n
    binp, cuep = d / f"{n} (Track 1).bin", d / f"{n}.cue"
    cue = f'FILE "{n} (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'.encode("ascii")
    same = binp.is_file() and cuep.is_file() and \
        hashlib.md5(binp.read_bytes()).digest() == hashlib.md5(bin_bytes).digest() and cuep.read_bytes() == cue
    if not same:
        d.mkdir(parents=True, exist_ok=True)
        for p, data in ((binp, bin_bytes), (cuep, cue)):
            tmp = p.with_name(p.name + ".NEW")
            tmp.write_bytes(data)
            tmp.replace(p)
        steps.append(f"{n}: written")
    read_disc = _reader()
    for other in sorted(p for p in online.iterdir() if p.is_dir() and p.name != n):
        if any((read_disc(str(c)) or (None,))[0] == MATCH_ID for c in other.glob("*.cue")):
            shutil.rmtree(other)
            steps.append(f"{other.name}: removed (the {n} replaces it)")
    return steps


HELD = False   # as DiagnosticsDisc.Held: True while the built disc is over linktest's RAM budget (online/sb/Makefile)


def built() -> bytes | None:
    """This checkout's built disc, or None when online/sb/build.sh has not made it (or while HELD)."""
    return BUILT.read_bytes() if BUILT.is_file() and not HELD else None
