"""Street Fighter Alpha on the rig."""

from .common import PAD_BITS

GAMES = {
    # late_arm: it arms at the intro, after the game's BUP library has taken the mailbox's RAM
    "sfa": dict(dir="street-fighter-alpha", hook_base=0x060567E0, mailbox=0x06003FF8, boot=(), mk="mksfa.py",
                save=0x002FC000, mb=0x06057600, late_arm=True),
}

SFA_MENU = ((110, 0, 0x0800), (190, 0, 0x0800), (250, 0, 0x2000), (290, 0, 0x0800), (370, 1, 0x8000),
            (390, 0, 0x0400), (410, 1, 0x0400))
SFA_GO = 470
SFA_BACKUP = ((110, 0, 0x0800), (190, 0, 0x0800), (250, 0, 0x1000), (290, 0, 0x0800), (400, 0, 0x0400),
              (480, 0, 0x0400), (560, 0, 0x0400), (640, 0, 0x0400))
SFA_BUTTONS = (0x0400, 0x0100, 0x0200, 0x0040, 0x0020, 0x0010)
SFA_SCRIPT = SFA_MENU               # --sfa-backup: SFA_BACKUP


def sfa_bits(run, seat):
    """Street Fighter Alpha, both seats by run (2-byte pad), from the intro's first pass: seat 1 skips the intro and
    takes VERSUS MODE, both pick, seat 2 one to the right (SFA_MENU); from SFA_GO each fighter mostly walks at the other
    and presses a punch or kick every few runs, which also takes the screens between matches. SFA_BACKUP takes the
    BACKUP row and saves. Never Start in play (a pause)."""
    if SFA_SCRIPT is SFA_BACKUP:
        return next((v for at, who, v in SFA_BACKUP if who == seat and at <= run < at + 4), 0)
    if run < SFA_GO:
        return next((v for at, who, v in SFA_MENU if who == seat and at <= run < at + 4), 0)
    toward, away = (0x8000, 0x4000) if not seat else (0x4000, 0x8000)
    d = (toward, toward, 0x2000 | toward, toward, away, 0x1000 | toward, 0)[((run + 97 * seat) // (24 + 5 * seat)) % 7]
    b = SFA_BUTTONS[((run + 31 * seat) // 5) % 6] if (run + seat) % 4 < 2 else 0
    return d | b


def sfa_local(run):
    v = sfa_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def sfa_bot(frame, seat=1):
    return sfa_bits(frame, seat)


SFA_LOGIC = ((0x0600B880, 0x060567E0), (0x06058000, 0x06100000), (0x00200000, 0x00300000))
SFA_NOISE = ((0x060391E0, 0x060391F2), (0x060532C4, 0x060532C8), (0x06055E60, 0x06055E70), (0x060566A0, 0x06056700),
             (0x060567A0, 0x060567E0), (0x06066204, 0x06066206), (0x060B48D0, 0x060B4970))

SCRIPTS = {"sfa": (sfa_local, sfa_bot)}
LOGIC = {"sfa": (SFA_LOGIC, SFA_NOISE)}
