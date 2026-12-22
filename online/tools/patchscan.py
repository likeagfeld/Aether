#!/usr/bin/env python3
"""online/tools/patchscan.py -- the addresses a new online patch starts from, found in a retail game's executable.

  patchscan.py GAME.cue|TRACK01.bin|GAME.iso [--exe NAME@ADDR] [--also NAME@ADDR ...] [--json] [--strict]
  patchscan.py GAME.BIN --base ADDR [--also PATH@ADDR ...] [--json] [--strict]
  patchscan.py --explain

From an image the main executable is the root's first file at the IP's first-read address unless --exe names
another; --also adds files (overlays, a second program) searched for references to what the main one holds.

Recognises Sega's libraries and reports, each with how it was found and whether the match was unique:
  SGL  slSetResultData (the pad routine) and its peripheral-table pointer with every literal reference;
       slSynch, its body variant, call sites and its bsr to slRandom; _IntCount (0x060FFC22) literal references
       and gbr-relative reads; slRandom, its seed, call sites.
  SBL  PER_GetPer by a structural rule (no shared signature exists across SBL builds).
Anything else is reported as "unknown". An ambiguous or missing item gives exit status 1 only with --strict.
--explain lists what a person still decides by hand. Python 3.5+, stdlib only.
"""
import argparse
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mkdisc  # noqa: E402  (Track 01 and ISO 9660 reading)

EXPLAIN = """What patchscan does NOT decide (the hand work left for a new game):
- Which slSynch call sites are the game's steps and which are loads, fades or waits (loaders call slSynch a
  console-dependent number of times); loops that run frames without slSynch at all.
- Which _IntCount readers must keep real time (sound timeouts, CD waits) and which become step counts; counters
  the game keeps itself (its own vblank or frame counters).
- Work done at interrupt time: vblank callbacks, the pad read itself (SGL's slSmpcCashSend runs in BlankIn),
  VDP1 status reads, CD status polls.
- Where a session starts (title, menu), soft reset and attract mode, and saves (backup RAM).
- Overlay and second-program load addresses: --also needs them; nothing here finds them.
- gbr-relative reads are listed assuming gbr = 0x060FFC00 (SGL's work area) where they run; that is not checked.
- SBL's PER_GetPer comes from a structural rule, not a signature: confirm it before patching."""

SGL_WORK = 0x060FFC00
INTCOUNT = 0x060FFC22               # SGL's vblank count, gbr+34
SMPC_SF = 0x20100061                # SMPC status flag, cache-through: SBL's PER module polls it


# ---- masked signatures -------------------------------------------------------------------------------------

class Sig:
    """A byte pattern written in hex halfwords; '?' is a wildcard nibble (PC-relative displacements)."""

    def __init__(self, name, pattern):
        self.name, self.pattern = name, pattern
        h = pattern.replace(" ", "")
        if len(h) % 2:
            raise ValueError("odd pattern length: " + name)
        self.val = bytes(int(h[i:i + 2].replace("?", "0"), 16) for i in range(0, len(h), 2))
        self.mask = bytes((0xF0 if h[i] != "?" else 0) | (0x0F if h[i + 1] != "?" else 0) for i in range(0, len(h), 2))
        runs = [(m.start() // 2, (m.end() - m.start()) // 2) for m in re.finditer(r"(?:[0-9A-Fa-f]{2})+", h)
                if m.start() % 2 == 0]
        self.anchor = max(runs, key=lambda r: r[1]) if runs else (0, 0)

    def find(self, buf):
        """Every even offset where buf matches."""
        a, n = self.anchor
        key, hits, p = self.val[a:a + n], [], buf.find(self.val[a:a + n])
        while p >= 0:
            s = p - a
            if s >= 0 and not s & 1 and s + len(self.val) <= len(buf) and \
                    all(buf[s + k] & self.mask[k] == self.val[k] for k in range(len(self.val))):
                hits.append(s)
            p = buf.find(key, p + 1)
        return hits


# Cut from LIBSGL 3.02j: sglH00.o slSetResultData's last 32 bytes; sglI01.o slSynch's head/exit/wait and slRandom.
PAD_TAIL = Sig("slSetResultData tail",
               "60F6 C90C 880C 8D?? 200A 2F46 B??? 2F56 65F6 64F6 D3?? 2300 4F26 65F6 000B 64F6")
PAD_HEAD = Sig("slSetResultData head", "2F46 2F56 4F22")
SYNCH_ENTRY = (Sig("slSynch entry", "C412 70FF C013 4F22"),
               Sig("slSynch entry (tray check)", "C412 70FF C013 C4B0 C810 8B02 D1?? E000 8111 4F22"))
SYNCH_EXIT = Sig("slSynch exit", "C412 6103 C413 301C 000B C013")
SYNCH_WAIT = Sig("slSynch vblank wait", "C413 4011 89??")
RANDOM = Sig("slRandom", "D1?? C6?? 031A 0017 D1?? 001A 301C C2?? 6109 4029 431A 4100 E100 000B 301E")
PAD_LAYOUTS = {0x42: "SGL newer", 0x32: "SGL older"}      # tail offset in slSetResultData -> build
# slSynch bodies seen in the 10 SGL games patched so far: (length, wait form) -> games.
SYNCH_SEEN = {(0xEA, "idle callback gbr+948"): "Blast Chamber, Keriotosse",
              (0xEA, "idle callback gbr+972"): "Cotton, DoDonPachi, Winter Heat, Guardian Force",
              (0xF8, "idle callback gbr+972"): "Radiant Silvergun",
              (0xCA, "no idle callback"): "Fighting Vipers", (0xC6, "no idle callback"): "Megamix",
              (0xD6, "idle callback through a variable"): "Virtua Fighter 2"}


# ---- SH-2 code scanning --------------------------------------------------------------------------------------

def u16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def s12(x):
    return x - 0x1000 if x & 0x800 else x


class Exe:
    """One executable's bytes at its load address."""

    def __init__(self, name, data, base):
        self.name, self.data, self.base = name, bytes(data), base
        self._bsr = self._bsrf = None

    def addr(self, off):
        return self.base + off

    def holds(self, addr):
        return self.base <= addr < self.base + len(self.data)

    def literals(self, value):
        """[(literal address, [addresses of the mov.l @(disp,PC) that load it])] for every 4-aligned word == value."""
        out, key, p = [], struct.pack(">I", value), self.data.find(struct.pack(">I", value))
        while p >= 0:
            if not (self.base + p) & 3:
                out.append((self.addr(p), [self.addr(q) for q in self.loaders(p)]))
            p = self.data.find(key, p + 1)
        return out

    def loaders(self, lo):
        """Offsets of mov.l @(disp,PC),Rn that read the word at offset lo (disp 0..255, from up to 1 KB before)."""
        out = []
        for d in range(256):
            for q in (lo - 4 - 4 * d, lo - 2 - 4 * d):
                if 0 <= q and u16(self.data, q) >> 12 == 0xD and u16(self.data, q) & 0xFF == d and \
                        ((self.base + q) & ~3) + 4 + 4 * d == self.base + lo:
                    out.append(q)
        return sorted(out)

    def lit_at(self, off):
        """The word a mov.l @(disp,PC) at offset off loads, or None."""
        w = u16(self.data, off)
        if w >> 12 != 0xD:
            return None
        lo = ((self.base + off) & ~3) + 4 + (w & 0xFF) * 4 - self.base
        return u32(self.data, lo) if 0 <= lo <= len(self.data) - 4 else None

    def bsrs(self, target):
        """Addresses of every bsr to target (a whole-file pass, cached)."""
        if self._bsr is None:
            self._bsr = {}
            for o in range(0, len(self.data) - 1, 2):
                w = u16(self.data, o)
                if w >> 12 == 0xB:
                    self._bsr.setdefault(self.base + o + 4 + s12(w & 0xFFF) * 2, []).append(self.base + o)
        return self._bsr.get(target, [])

    def bsrfs(self, target):
        """[{"at": bsrf/braf, "offset_literal": its literal}] reaching target through a PC-relative offset literal."""
        if self._bsrf is None:
            self._bsrf = {}
            for o in range(0, len(self.data) - 1, 2):
                w = u16(self.data, o)
                if w & 0xF0DF != 0x0003:                           # bsrf Rn (0n03) / braf Rn (0n23)
                    continue
                for q in range(o - 2, max(-2, o - 34), -2):        # the nearest load of Rn, within 16 instructions
                    v = u16(self.data, q)
                    if v >> 8 == 0xD0 | (w >> 8 & 15):
                        lo = ((self.base + q) & ~3) + 4 + (v & 0xFF) * 4 - self.base
                        if lo <= len(self.data) - 4:
                            t = (self.base + o + 4 + u32(self.data, lo)) & 0xFFFFFFFF
                            self._bsrf.setdefault(t, []).append({"at": self.addr(o), "offset_literal": self.addr(lo)})
                        break
                    if v >> 12 in (0x6, 0xE, 0x7) and v >> 8 & 15 == w >> 8 & 15:
                        break                                      # Rn written another way first
        return self._bsrf.get(target, [])

    def gbr_reads(self, off):
        """Addresses of mov.b/mov.w/mov.l @(off,gbr),r0 reading byte offset off."""
        ops = {0xC400 | off}
        if off % 2 == 0 and off // 2 < 256:
            ops.add(0xC500 | off // 2)
        if off % 4 == 0 and off // 4 < 256:
            ops.add(0xC600 | off // 4)
        return [self.addr(o) for o in range(0, len(self.data) - 1, 2) if off < 256 and u16(self.data, o) in ops]


def call_sites(exes, target):
    """{"bsr", "bsrf", "literal"} sites reaching target across exes (a bsr only from the file holding target)."""
    out = {"bsr": [], "bsrf": [], "literal": []}
    for e in exes:
        if e.holds(target):
            out["bsr"] += e.bsrs(target)
        out["bsrf"] += [dict(r, file=e.name) for r in e.bsrfs(target)]
        out["literal"] += [{"file": e.name, "at": a, "loads": ld} for a, ld in e.literals(target)]
    return out


# ---- findings ------------------------------------------------------------------------------------------------

def item(name, hits, how, **more):
    """A finding: unique (one hit), ambiguous (several) or missing (none)."""
    d = {"name": name, "how": how, "match": "unique" if len(hits) == 1 else ("missing" if not hits else "ambiguous"),
         "address": hits[0] if len(hits) == 1 else None}
    if len(hits) > 1:
        d["candidates"] = hits
    d.update(more)
    return d


def scan_sgl(main, exes):
    """SGL items, or None if none of its signatures match. Without a unique pad routine the family stays unknown."""
    tails = PAD_TAIL.find(main.data)
    items, family = [], "unknown"
    rds = [(t - k, lay) for t in tails for k, lay in PAD_LAYOUTS.items()
           if t >= k and PAD_HEAD.val == main.data[t - k:t - k + 6]]
    pad = item("slSetResultData (pad routine)", [main.addr(o) for o, _ in rds],
               "exact signature: its 32-byte tail, then its 3-instruction head 0x42 (newer) or 0x32 (older) before")
    items.append(pad)
    if len(rds) == 1:
        rd, family = rds[0][0], rds[0][1]
        per = [main.lit_at(o) for o in range(rd + 6, rd + 16, 2) if u16(main.data, o) >> 8 == 0xD1][:1]
        p = item("peripheral-table pointer (Smpc_Peripheral)", per,
                 "structural: the literal slSetResultData loads into r1")
        if per:
            p["references"] = call_sites(exes, per[0])["literal"]
        items.append(p)
        items.append(dict(item("slSetResultData callers", [], "bsr census"), match="list",
                          sites=main.bsrs(pad["address"])))

    ent = sorted(set(o + len(s.val) - 2 for s in SYNCH_ENTRY for o in s.find(main.data)))
    ext = SYNCH_EXIT.find(main.data)
    pairs = [(e, x) for e in ent for x in ext if 0 < x - e < 0x200]
    synch = item("slSynch", [main.addr(e) for e, _ in pairs],
                 "exact two-part signature: entry (after slInitSynch's head) and exit (SynchCount += SynchConst; rts)")
    rnd = RANDOM.find(main.data)
    ritem = item("slRandom", [main.addr(o) for o in rnd], "exact signature (30 bytes, C rand step)")
    if len(pairs) == 1:
        e, x = pairs[0]
        w = SYNCH_WAIT.find(main.data[e:x])
        form = "unknown"
        if w:
            w = e + w[0]
            if u16(main.data, w - 6) >> 8 == 0xC6:                 # mov.l @(disp,gbr),r0; jsr @r0; nop
                form = "idle callback gbr+%d" % ((u16(main.data, w - 6) & 0xFF) * 4)
            else:
                form = "no idle callback" if u16(main.data, w - 2) != 0x0009 else "idle callback through a variable"
        length = x + 12 - e
        synch["variant"] = {"length": length, "wait": form, "seen_in": SYNCH_SEEN.get((length, form), "none (new)")}
        synch["call_sites"] = call_sites(exes, main.addr(e))
        if len(rnd) == 1:
            synch["bsr_slRandom"] = [a - main.addr(e) for a in main.bsrs(main.addr(rnd[0]))
                                     if main.addr(e) <= a < main.addr(x)]
    items.append(synch)

    ic = {"name": "_IntCount (vblank count)", "address": INTCOUNT, "match": "fixed",
          "how": "SGL's work area gbr+34; literal-pool census and gbr-relative reads (gbr assumed 0x060FFC00)",
          "references": call_sites(exes, INTCOUNT)["literal"],
          "low_byte_references": call_sites(exes, INTCOUNT + 1)["literal"],
          "gbr_reads": [a for x in exes for k in (0, 1) for a in x.gbr_reads(INTCOUNT + k - SGL_WORK)]}
    items.append(ic)

    if len(rnd) == 1:
        ritem["seed"] = SGL_WORK + main.data[rnd[0] + 3] * 4
        ritem["call_sites"] = call_sites(exes, main.addr(rnd[0]))
    items.append(ritem)
    if all(i["match"] == "missing" for i in items if i["match"] in ("unique", "ambiguous", "missing")):
        return None
    return family, items


def scan_sbl(main):
    """SBL's PER_GetPer by the structural rule, or None when the rule does not apply."""
    lits = [(a, ld) for a, ld in main.literals(SMPC_SF) if ld]
    groups, cur = [], []
    for a, ld in lits:
        if cur and a - cur[-1][0] > 0x1000:
            groups.append(cur)
            cur = []
        cur.append((a, ld))
    if cur:
        groups.append(cur)
    groups = [g for g in groups if len(g) >= 3]
    if not groups:
        return None
    best = max(len(g) for g in groups)
    found = []
    for g in (g for g in groups if len(g) == best):
        load = min(x for _, ld in g for x in ld) - main.base
        start = prologue(main.data, load)
        if start is not None:
            found.append(main.addr(start))
    pg = item("PER_GetPer", found, "structural rule (heuristic): the PER module's first load of 0x20100061 (the "
              "largest cluster of >= 3 such literals, gaps <= 0x1000), back to its sts.l pr and register pushes")
    if len(found) == 1:
        pg["call_sites"] = call_sites([main], found[0])
    return "SBL", [pg]


def is_push(w):
    return w & 0xFF0F == 0x2F06 and 8 <= (w >> 4) & 15 <= 14      # mov.l r8..r14,@-r15


def prologue(data, off):
    """Start of the function holding offset off: the sts.l pr,@-r15 before it, then back over register pushes
    (up to two other instructions may sit between them), or None within 1 KB."""
    o = off
    while o >= 0 and off - o < 0x400 and u16(data, o) != 0x4F22:
        o -= 2
    if o < 0 or off - o >= 0x400:
        return None
    start, k, gap = o, o - 2, 0
    while k >= 0 and gap <= 2:
        if is_push(u16(data, k)):
            start, gap = k, 0
        else:
            gap += 1
        k -= 2
    return start


def scan(main, also=()):
    exes = [main] + list(also)
    r = scan_sgl(main, exes) or scan_sbl(main) or ("unknown", [])
    return {"files": [{"name": e.name, "base": e.base, "size": len(e.data)} for e in exes],
            "family": r[0], "items": r[1]}


def problems(result):
    """Names of the items that are not a unique match (what --strict fails on)."""
    return ["library family"] * (result["family"] == "unknown") + \
        [i["name"] for i in result["items"] if i["match"] in ("missing", "ambiguous")]


# ---- input ---------------------------------------------------------------------------------------------------

class Track01:
    """A Track 01 file read lazily, raw (2352-byte sectors) or cooked (2048), shaped for mkdisc.iso_extents."""

    def __init__(self, path, start=0, length=None):
        self.f = open(path, "rb")
        self.start = start
        self.length = os.path.getsize(path) - start if length is None else length
        self.f.seek(start)
        self.raw = self.f.read(12) == b"\x00" + b"\xff" * 10 + b"\x00"
        self.n = self.length // (mkdisc.SECTOR if self.raw else mkdisc.USER)

    def __len__(self):
        return self.n * mkdisc.SECTOR

    def __getitem__(self, s):                          # iso_extents reads one sector's user data at a time
        lba, skip = divmod(s.start, mkdisc.SECTOR)
        if skip != 16 or s.stop - s.start != mkdisc.USER:
            raise IndexError("only whole user-data reads")
        return self.user(lba)

    def user(self, lba):
        size = mkdisc.SECTOR if self.raw else mkdisc.USER
        self.f.seek(self.start + lba * size + (16 if self.raw else 0))
        return self.f.read(mkdisc.USER)

    def extent(self, lba, size):
        return b"".join(self.user(lba + k) for k in range(-(-size // mkdisc.USER)))[:size]


def open_image(path):
    if path.lower().endswith(".cue"):
        p, start, n = mkdisc.track01(path)
        return Track01(str(p), start, n)
    return Track01(path)


def name_at(spec):
    """'NAME@ADDR' -> (NAME, ADDR)."""
    name, sep, addr = spec.rpartition("@")
    if not sep or not name:
        raise SystemExit("expected NAME@ADDR, got %r" % spec)
    return name, int(addr, 16)


def from_image(path, exe=None, also=()):
    t = open_image(path)
    files, _ = mkdisc.iso_extents(t)

    def get(name):
        m = [k for k in files if k == name.upper() or k.split("/")[-1] == name.upper()]
        if len(m) != 1:
            raise SystemExit("%s: %s on the disc: %s" % (path, "no file" if not m else "several files", name))
        return m[0], t.extent(*files[m[0]])

    if exe:
        name, base = name_at(exe)
    else:
        name = next(k for k in files if "/" not in k)            # ISO 9660 sorts the root: the boot ROM's first read
        base = u32(t.user(0), 0xF0)
    try:
        return Exe(*get(name), base=base), [Exe(*get(n), base=b) for n, b in map(name_at, also)]
    finally:
        t.f.close()


def from_files(path, base, also=()):
    rest = []
    for spec in also:
        n, b = name_at(spec)
        with open(n, "rb") as f:
            rest.append(Exe(os.path.basename(n), f.read(), b))
    with open(path, "rb") as f:
        return Exe(os.path.basename(path), f.read(), base), rest


# ---- output --------------------------------------------------------------------------------------------------

def hx(a):
    return "0x%08X" % a


def sites_text(cs, files=True):
    parts = ["bsr " + hx(a) for a in cs.get("bsr", [])]
    parts += ["bsrf/braf %s (offset literal %s)" % (hx(r["at"]), hx(r["offset_literal"])) for r in cs.get("bsrf", [])]
    parts += ["literal %s%s (%s)" % (hx(r["at"]), " in " + r["file"] if files else "",
                                     "loaded at " + ", ".join(hx(x) for x in r["loads"]) if r["loads"] else "no loader")
              for r in cs.get("literal", [])]
    return parts


def text(result):
    multi = len(result["files"]) > 1
    out = ["files:"] + ["  %-14s at %s, %d bytes" % (f["name"], hx(f["base"]), f["size"]) for f in result["files"]]
    out.append("library: " + ("unknown (no SGL pad signature, no SBL PER rule match)" if result["family"] == "unknown"
                              else result["family"]))
    for i in result["items"]:
        addr = hx(i["address"]) if i.get("address") is not None else "-"
        if i["match"] == "list":
            out.append("%s: %s" % (i["name"], ", ".join("bsr " + hx(a) for a in i["sites"]) or "none"))
            continue
        out.append("%s: %s  [%s] %s" % (i["name"], addr, i["match"], i["how"]))
        if i.get("candidates"):
            out.append("    candidates: " + " ".join(hx(a) for a in i["candidates"]))
        if "variant" in i:
            v = i["variant"]
            out.append("    body 0x%X bytes, %s; seen in: %s" % (v["length"], v["wait"], v["seen_in"]))
        if "bsr_slRandom" in i:
            out.append("    bsr slRandom at " + (", ".join("+0x%X" % k for k in i["bsr_slRandom"]) or "none"))
        if "seed" in i:
            out.append("    seed " + hx(i["seed"]))
        for key, label in (("references", "literal references"), ("low_byte_references", "literal references (+1)")):
            if key in i:
                out.append("    %d %s" % (len(i[key]), label))
                out += ["      " + s for s in sites_text({"literal": i[key]}, multi)]
        if i.get("gbr_reads") is not None:
            out.append("    %d gbr-relative reads: %s" % (len(i["gbr_reads"]), " ".join(hx(a) for a in i["gbr_reads"])))
        if "call_sites" in i:
            s = sites_text(i["call_sites"], multi)
            out.append("    %d call sites" % len(s))
            out += ["      " + x for x in s]
    bad = problems(result)
    out.append("not unique: " + (", ".join(bad) if bad else "nothing"))
    out.append("(--explain: what this does not decide)")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("input", nargs="?", help="a .cue, Track 01 (.bin/.iso), or an executable with --base")
    ap.add_argument("--base", type=lambda s: int(s, 16), help="the executable's load address (hex)")
    ap.add_argument("--exe", help="NAME@ADDR on the image: the main executable (default: the IP's first read)")
    ap.add_argument("--also", action="append", default=[], help="NAME@ADDR: another file searched for references")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 if anything is missing or ambiguous")
    ap.add_argument("--explain", action="store_true", help="what this tool does not decide")
    a = ap.parse_args(argv)
    if a.explain:
        print(EXPLAIN)
        return 0
    if not a.input:
        ap.error("an input is required")
    main_exe, also = from_files(a.input, a.base, a.also) if a.base is not None else from_image(a.input, a.exe, a.also)
    r = scan(main_exe, also)
    print(json.dumps(r, indent=1) if a.json else text(r))
    return 1 if a.strict and problems(r) else 0


if __name__ == "__main__":
    sys.exit(main())
