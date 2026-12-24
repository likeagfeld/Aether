"""Where Aether's own image is on a card: /aether/Aether.iso when Aether is launched from another menu (Kai, Rings...
installed as /autoboot.iso on the official menu.bin), else /autoboot.iso when it is the main menu. The menu's and the
launcher's rule (menu/src/menuimg.h), and the Card Manager's (Core/Card/MenuImage.cs). Only an Aether image counts
(a pre-rename VibeMenu one too)."""
from __future__ import annotations

from pathlib import Path

from .binfmt import FormatError
from .iphdr import read_system_id

MAIN = "autoboot.iso"
ALT = "aether/Aether.iso"
MODES = ("main", "other-menu")
_BACKUP_PREFIX = "autoboot.iso.bak-"     # the names install gives a replaced /autoboot.iso


def is_aether(path) -> bool:
    """An Aether (or VibeMenu) menu image by its System ID title; False when missing or unreadable."""
    p = Path(path)
    try:
        return p.is_file() and read_system_id(p).title.startswith(("AETHER", "VIBEMENU"))
    except (OSError, FormatError):
        return False


def active(root) -> str | None:
    """Aether's image, card-relative (ALT first, as the menu looks), or None."""
    root = Path(root)
    return ALT if is_aether(root / ALT) else MAIN if is_aether(root / MAIN) else None


def mode(root) -> str | None:
    """'other-menu', 'main', or None (no Aether image)."""
    return {ALT: "other-menu", MAIN: "main"}.get(active(root))


def other_menu_backup(root) -> str | None:
    """The newest autoboot.iso.bak-* (by name) that is not Aether's: the user's other menu, kept when Aether became
    the main menu."""
    root = Path(root)
    if not root.is_dir():
        return None
    names = sorted((p.name for p in root.iterdir() if p.is_file() and p.name.lower().startswith(_BACKUP_PREFIX)), reverse=True)
    return next((n for n in names if not is_aether(root / n)), None)


def restorable_backup(root) -> str | None:
    """other_menu_backup when a switch to other-menu could put it back (/autoboot.iso free or Aether's own)."""
    root = Path(root)
    return other_menu_backup(root) if not (root / MAIN).exists() or is_aether(root / MAIN) else None
