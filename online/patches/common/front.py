"""The boot files a lockstep layout carries: ours, with no library at all: our loader in `0`, an empty slot for the
switchboard image, and finish() leaves mkdisc.py own_tree's tree (AETHER/SB.BIN, AETHER.DSC, no old records) on the
written Track 01."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
import mkdisc  # noqa: E402

OLD = ("LOADER.BIN", "FLD_KNL.BIN", "XBLIBUS.BIN", "XBAND.BIN", "DRAMDB.BIN", "XBAND.DAT", "GAMEINFO.BIN", "XBMAP.BIN")
SB_SLOT = 160 * mkdisc.USER     # the image's extent: switchboard and payload, then COVER.BIN (mkdisc.py cover_at)
LOADER = HERE.parent.parent / "sb" / "build" / "loader.bin"


def args(ap):
    """--loader on a patch step's parser; every layout is our own boot chain's (a.own_boot)."""
    ap.add_argument("--loader", default=str(LOADER), help="our loader (sb/build/loader.bin)")
    ap.set_defaults(own_boot=True)


def blobs(a, error=SystemExit):
    """{name: bytes} for the layout's slots (OLD's names, until own_tree drops them): our loader zero-filled to its slot
    (mkdisc.py --loader sets its true size in the record), an empty image slot, zeroed map and game info for the step
    to fill, and a zero byte for the rest."""
    loader = Path(a.loader)
    if not loader.is_file():
        raise error("%s: build the switchboard first (sb/build.sh)" % loader)
    data = loader.read_bytes()
    if len(data) > mkdisc.LOADER_SLOT:
        raise error("the loader (%d bytes) is bigger than its %d sectors" % (len(data), mkdisc.LOADER_SLOT // mkdisc.USER))
    out = {n: bytes(1) for n in OLD}                # a sector each until own_tree drops them
    out.update({"LOADER.BIN": data.ljust(mkdisc.LOADER_SLOT, b"\0"), "XBAND.BIN": bytes(SB_SLOT),
                "GAMEINFO.BIN": bytes(288), "XBMAP.BIN": bytes(68)})
    return out


def finish(a, track01, keep=False):
    """mkdisc.own_tree on the written Track 01, in place (not for --plain)."""
    if getattr(a, "plain", False):
        return
    t = mkdisc.Track(track01)
    desc, _, old = mkdisc.disc_desc(t, mkdisc.root_of(t))
    mkdisc.own_tree(t, desc, old, keep)
    Path(track01).write_bytes(t.data)
