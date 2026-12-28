"""Die Hard Arcade on the rig."""

from .common import DIRS

GAMES = {
    "dh": dict(dir="die-hard", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkdh.py"),
}

DH_GO = 3000                    # Die Hard's lockstep starts before its logos: by this run the intro is up


def dh_local(run):
    """Die Hard: Start at the intro and the title menu (DIE HARD ARCADE), then walk and punch; Start again every 1200
    runs (a continue, or a new game from the attract)."""
    if run < DH_GO:
        return []
    k = (run - DH_GO) % 1200
    if run in range(DH_GO, DH_GO + 4) or run in range(DH_GO + 130, DH_GO + 134) or (run > DH_GO + 1200 and k < 4):
        return ["start"]
    if run < DH_GO + 400:
        return []
    d = DIRS[(run // 24) % len(DIRS)]
    return ([d] if d else []) + (["a"] if run % 20 < 2 else [])


def dh_bot(frame):
    """Die Hard's seat 2: Start to join once the game runs, then walk and punch (R L D U St A C B | R X Y Z L 0 0 0)."""
    if frame < DH_GO + 700:
        return 0
    if frame < DH_GO + 704 or (frame - DH_GO) % 1200 in (700, 701, 702, 703):
        return 0x0800
    return (0x8000 if (frame >> 6) & 1 else 0x4000) | (0x0400 if frame % 16 < 2 else 0)


# Die Hard's game state for an A/B: its data and objects, and the malloc heap. DH_NOISE is each console's own timing,
# zeroed before the hash: CD status, GFS's work area, the frame sync, SBL's raw pads, slave counters, the SCU DMA list.
DH_LOGIC = ((0x06094000, 0x060AB000), (0x060CB970, 0x060F8000))
DH_NOISE = ((0x0609D5D8, 0x0609D5E4), (0x0609E8A4, 0x0609FA44), (0x0609FA48, 0x0609FA4C), (0x0609FC20, 0x0609FC34),
            (0x0609FD48, 0x0609FD58), (0x0609FD64, 0x0609FD6C), (0x0609FD98, 0x0609FDAC))

SCRIPTS = {"dh": (dh_local, dh_bot)}
LOGIC = {"dh": (DH_LOGIC, DH_NOISE)}
