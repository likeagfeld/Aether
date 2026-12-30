IGR_DIAG_RE = re.compile(rb"IGR([123])((?: [0-9A-F]{8}){4,5}) ([0-9A-F]{2})\r\n")
IGR_GUARD, IGR_SEAL, IGR_FLD = 0x060003C0, 0xFFFFFFA5, 0x00200000
IGR_WHY = {0: "kept", 1: "not kept: no guard", 2: "not kept: the seal is broken"}


class IgrDiag:
    """The Saturn's in-game-reset reports (patches/common/igrdiag.h), raw text in any mode: IGR1 the switchboard at its
    start, IGR2 its launch, IGR3 the hook at a leave. feed() returns each checked report as one log line."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data
        out, end = [], 0
        for m in IGR_DIAG_RE.finditer(self.buf):
            end = m.end()
            line = igr_diag_line(m)
            if line:
                out.append(line)
        del self.buf[:end]
        if len(self.buf) > 128:
            del self.buf[:-64]
        return out


def igr_diag_line(m):
    """'IGR diag: ...' for a matched report, or None if its check fails or its kind has the wrong count."""
    head = m.group(0)[:-5]
    if sum(head) & 0xFF != int(m.group(3), 16):
        return None
    kind, v = int(m.group(1)), [int(x, 16) for x in m.group(2).split()]
    if len(v) != (5 if kind == 1 else 4):
        return None

    def guard(w):
        return "%08X (%s)" % (w, "guard" if w == IGR_GUARD else "NOT the guard")

    def seal(s):
        return "%08X (%s)" % (s, "sealed" if s == IGR_SEAL else "BROKEN")

    if kind == 1:
        front, why = v[4] >> 8, v[4] & 0xFF
        return "IGR diag: start front=%s execdmp=%s stub sum=%s first=%08X last=%08X -> %s" % (
            {0: "default", 1: "aether"}.get(front, "%X" % front), guard(v[0]), seal(v[1]), v[2], v[3],
            IGR_WHY.get(why, "why %X" % why))
    if kind == 2:
        cell = "igr_restore_ptr" if v[0] == v[2] else "launcher" if v[0] == IGR_FLD else "OTHER"
        return "IGR diag: launch cell=%08X (%s; igr_restore_ptr=%08X) execdmp=%s copy sum=%s" % (
            v[0], cell, v[2], guard(v[1]), seal(v[3]))
    return "IGR diag: leave execdmp=%s stub sum=%s first=%08X last=%08X" % (guard(v[0]), seal(v[1]), v[2], v[3])


class StuckReport:
    """The hook's freeze report (patches/common/lsnet.h ls_stuck): "IGR4 run pc sr pr word cc", sent by a vblank while
    the main loop does not move. take() is True for a read of nothing but its bytes (the caller then does not count the
    console as heard: a hung one must stay silent to the silence log); the checked ones are kept in `seen`."""

    FORM = b"IGR4" + b" xxxxxxxx" * 5 + b" xx\r\n"

    def __init__(self):
        self.buf = bytearray()
        self.seen = []                  # (run, pc, sr, pr, word) of each report, until taken

    def take(self, data):
        only = True
        for b in data:
            want = self.FORM[len(self.buf)]
            if not (b in b"0123456789ABCDEF" if want == 0x78 else b == want):
                self.buf.clear()        # cut off (the console went on), or never one
                if b != self.FORM[0]:
                    only = False
                    continue
            self.buf.append(b)
            if len(self.buf) == len(self.FORM):
                if sum(self.buf[:-5]) & 0xFF == int(self.buf[-4:-2], 16):
                    self.seen.append(tuple(int(x, 16) for x in self.buf[4:-5].split()))
                self.buf.clear()
        return only


DTE_RE = re.compile(rb"SB(DTE|ATI|RTT) ([\x20-\x2A\x2C-\x7E]{0,48}) ([0-9A-F]{2})\r\n")
DTE_SRC = {"M": "the setting", "A": "the modem's ATI0", "D": "default", "L": "the UART's latch", "C": "the card",
           "H": "no HELLO at 28800"}
MISTER_MODEM = "NetLink (MiSTer)"      # the MiSTer daemon's ATI0, the emulator kit's too
MISTER_CARD = "/media/fat"
DTE_BPS = 14400             # the serial line from a Saturn's modem while its console has not said (linkspeed.h)
DTE_CLOCK = 115200          # ... and what it says divides


class DteDiag:
    """The Saturn's reports of its serial line (linkspeed.h's SBDTE and SBATI), raw text in any mode. feed() returns
    each checked one as a log line; bps: the last said speed, 0 for none."""

    def __init__(self):
        self.buf = bytearray()
        self.bps = 0
        self.modem = ""                 # its modem's ATI0 text, from a dial
        self.rtt = 0                    # its POLLs' round trip on its own line, ms (linkrtt.h)

    def feed(self, data):
        self.buf += data
        out, end = [], 0
        for m in DTE_RE.finditer(self.buf):
            end = m.end()
            if sum(m.group(0)[:-5]) & 0xFF != int(m.group(3), 16):
                continue
            body = m.group(2).decode("ascii")
            if m.group(1) == b"ATI":
                self.modem = body
                out.append("modem: %r" % body)
                continue
            f = body.split(" ")
            if m.group(1) == b"RTT":
                if body.isdigit():
                    self.rtt = int(body)
                    out.append("its line: %d ms there and back" % self.rtt)
                continue
            if len(f) == 4 and f[0] in ("4", "8") and f[2].isdigit() and f[3].isdigit():
                self.bps = DTE_CLOCK // int(f[0])
                out.append("serial line: %d (%s), %s" % (
                    self.bps, DTE_SRC.get(f[1], f[1]),
                    "try %s" % f[2] if f[2] != "0" else "dialled here after %s fields" % f[3]))
        del self.buf[:end]
        if len(self.buf) > 128:
            del self.buf[:-64]
        return out


