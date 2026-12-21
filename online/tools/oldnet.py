"""oldnet.py: the X1 rule's one exception list and the checks gate 3 runs (the user's ruling, 2026-12-21).

No online path runs, hooks into or uses as patch space a retail disc's old network program, library or kernel; old
network files nothing uses may stay, untouched; no patch adds old network bytes. A disc's old network files are named
by PATH in its retail tree (the files its own old description names, its front-end folder, and the per-disc EXTRA),
not only found by bytes, since another publisher's library shares no bytes with the US kit's.

EXCEPTIONS is the one place that names the discs allowed to break the rule, and why; KEPT_PATCHES the relay patches
kept as published (mkaether scan spares those while the feed's patch is that one)."""
import re
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCHES = HERE.parent / "patches"

RELAY = "relay disc: its own built-in network mode, a named exception until it moves to our networking (ruling)"
EXCEPTIONS = {
    "SBWC2": "lockstep built on the user's own build whose glue rides in the game's old library segment; the game has "
             "no local multiplayer mode to re-port onto: the user decides",
    "SBBOMB": "the hook is appended to Hudson's old network library (XBAND/H2HLIBUS.BIN), whose init the game runs; "
              "its re-port (own hook file, RAM sites, the init not run) is pending",
    "SBVON": RELAY, "SBDAY": RELAY, "SBPB3": RELAY, "SBWWS": RELAY, "SBTUSK": RELAY, "SBRALJ": RELAY, "SBVFR": RELAY,
    "SBDEC": RELAY, "SBPUYO": RELAY,
}
# relay patches kept as published (user, 2026-12-18): no image here to rebuild them; mkaether scan spares exactly these
KEPT_PATCHES = {"SBDAY": "41ed7b1232e86a0eb98a73580edc38232417a9ce1a83cc766d4434fe23f94cb4",
                "SBDEC": "1410b2430f17002a3fd603163027f1828fe2248b139698ddb4403629e5d6e4dd",
                "SBRALJ": "2587b69534c9fa86739762c468e715b3bb4d672544d0006d44e07f01148f528b",
                "SBVFR": "7faacdb1c333fbc478b8b3ecff8e6545c0fbb58994384484229347efec2281e2"}

# old network files a retail tree carries outside its own description: Saturn Bomberman's NetLink launcher `0` (the
# browser front end) and its NETLINK/ folder
EXTRA = {"SBBOMB": ("/0", "/NETLINK/")}
OLD_DESC = ("XBMAP.BIN",)                       # the old description in a retail root


def _rec_name(r):
    return r.upper()


def old_network_paths(files, disc=None):
    """The retail tree's old network files, by path (upper case), from oldbytes.iso_files' [(start, end, path)]: the
    old description and the files it names (front-end folder, library, launcher), and EXTRA[disc]."""
    paths = {p.upper() for _, _, p in files}
    out = set()
    if any(p == "/XBMAP.BIN" for p in paths):
        out.add("/XBMAP.BIN")
        out.add("/FLD_KNL.BIN")
        out |= {p for p in paths if p.startswith("/XBAND/")}
        for p in paths:                                     # the info folder's library and game info
            if p.rsplit("/", 1)[-1] in ("XBLIBNET.BIN", "XBLIBUS.BIN", "H2HLIBUS.BIN", "GAMEINFO.BIN"):
                out.add(p)
    for e in EXTRA.get(disc, ()):
        out |= {p for p in paths if p == e.upper() or (e.endswith("/") and p.startswith(e.upper()))}
    return out & paths


def _same_name(files, path):
    name = path.upper().rsplit("/", 1)[-1]
    return [(s, e) for s, e, p in files if p.upper() == path.upper() or p.upper().rsplit("/", 1)[-1] == name]


def written_named(src, built, src_files, built_files, named):
    """Named old network files whose bytes the built image changed: [(path, why)]. A file dropped from the tree (or
    renamed into our folder with its bytes as they were, found by its name) is not written."""
    out = []
    for s, e, p in src_files:
        if p.upper() not in named:
            continue
        cands = _same_name(built_files, p)
        if not cands:
            continue                                        # gone from the tree: unused, not written
        if any(be - bs == e - s and built[bs:be] == src[s:e] for bs, be in cands):
            continue
        out.append((p, "bytes changed"))
    return out


# --- RAM sites: the words a hook writes into a retail file once it is loaded ---------------------------------------
BASES = {("three-dirty-dwarves", "0BOOT.DAT"): 0x06010000, ("three-dirty-dwarves", "DUKSEGA.BIN"): 0x06060000}


def ram_sites():
    """[(game folder, file, address, width)] from every patches/*/*.h table marked `@table NAME FILE [BASE]`:
    KP(addr, width, ...) and TS(addr, ...) (width 4) entries; BASE from the marker or BASES."""
    out = []
    for h in sorted(PATCHES.glob("*/*.h")):
        src = h.read_text(errors="replace")
        for m in re.finditer(r"/\* @table \w+ (\S+)(?: (0x[0-9A-Fa-f]+))? \*/(.*?)/\* @end \*/", src, re.S):
            f, base = m.group(1).lstrip("/"), m.group(2)
            base = int(base, 16) if base else BASES.get((h.parent.name, f))
            for a, w in re.findall(r"KP\((0x[0-9A-Fa-f]+), (\d)", m.group(3)):
                out.append((h.parent.name, f, base, int(a, 16), int(w)))
            for a in re.findall(r"TS\((0x[0-9A-Fa-f]+),", m.group(3)):
                out.append((h.parent.name, f, base, int(a, 16), 4))
    return out


def site_violations(sites, src, src_files, named, runs):
    """RAM sites inside a named old network file or inside an "old" run of the retail stream: [(file, address, why)].
    runs: [(start, end)] stream offsets."""
    out = []
    for game, f, base, a, w in sites:
        if base is None:
            out.append((f, a, "no load address known for its file"))
            continue
        hit = [(s, e, p) for s, e, p in src_files if p.upper().rsplit("/", 1)[-1] == f.upper().rsplit("/", 1)[-1]]
        if not hit:
            continue
        s, e, p = hit[0]
        o = s + a - base
        if not s <= o < e:
            out.append((f, a, "outside its file"))
        elif p.upper() in named:
            out.append((f, a, "in an old network file"))
        elif any(rs <= o < re_ or rs < o + w <= re_ for rs, re_ in runs):
            out.append((f, a, "in an old network run"))
    return out
