"""X-Men vs. Street Fighter on the rig, with the 4 MB RAM cartridge."""

from .common import PAD_BITS

GAMES = {
    "xvsf": dict(dir="xmen-vs-street-fighter", hook_base=0x0600E500, mailbox=0x06003FF8, boot=(), mk="mkxvsf.py", mb="_mb_harness",
                 save=0x002FC000, cart="Extended RAM (4MB)"),
}

def xvsf_bits(run, seat=1):
    """A or Start by turns through the titles and the select screens, both seats."""
    k = run % 120
    return 0x0800 if k < 4 and seat == 0 else 0x0400 if 60 <= k < 64 else 0


def xvsf_local(run):
    v = xvsf_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


# The arcade program's memory, its copy of the Saturn's menus and pads
XVSF_LOGIC = ((0x060F0000, 0x06100000), (0x060AC2E8, 0x060AC30C), (0x0601E330, 0x0601E36F))
XVSF_NOISE = ((0x060F0200, 0x060F0204),)        # the real stack at the step's start
SCRIPTS = {"xvsf": (xvsf_local, xvsf_bits)}
LOGIC = {"xvsf": (XVSF_LOGIC, XVSF_NOISE)}
