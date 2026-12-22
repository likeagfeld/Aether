"""online/tools/test_patchscan.py -- patchscan finds what the shipped hooks were written against.

  python3 online/tools/test_patchscan.py                       unit tests on synthetic code; ground truth SKIPPED
  PATCHSCAN_IMAGES=DIR python3 online/tools/test_patchscan.py  also the 15 patched games, from DIR/<game>/: a .cue
                                                               (Track 01 beside it) or the main executable itself
Nothing is fetched; retail data never goes in the repo.
"""
import contextlib
import glob
import io
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import patchscan as ps  # noqa: E402

BASE = 0x06004000


def blob(n, at):
    """n zero bytes with {offset: hex halfwords} written in."""
    b = bytearray(n)
    for off, h in at.items():
        h = h.replace(" ", "").replace("?", "0")
        b[off:off + len(h) // 2] = bytes.fromhex(h)
    return bytes(b)


def lit(value):
    return struct.pack(">I", value).hex()


class Signatures(unittest.TestCase):
    def test_wildcards_are_nibbles(self):
        s = ps.Sig("t", "D1?? B???")
        self.assertEqual((s.val, s.mask), (bytes.fromhex("D1 00 B0 00"), bytes.fromhex("FF 00 F0 00")))

    def test_unique_none_ambiguous(self):
        s = ps.Sig("t", "C412 70FF ??13")
        one = blob(64, {8: "C412 70FF C013"})
        self.assertEqual(s.find(one), [8])
        self.assertEqual(s.find(blob(64, {8: "C412 70FF C012"})), [])           # a fixed nibble differs
        self.assertEqual(s.find(blob(64, {8: "C412 70FF C013", 40: "C412 70FF 0013"})), [8, 40])

    def test_odd_offsets_are_not_code(self):
        self.assertEqual(ps.Sig("t", "C412 70FF").find(blob(32, {9: "C412 70FF"})), [])


class Literals(unittest.TestCase):
    def setUp(self):
        # mov.l @(2,PC),r1 at +0 reads +0xC; +0x20 holds the value with no loader; +0x26 is unaligned
        self.e = ps.Exe("t", blob(0x40, {0: "D102", 2: "D201", 0xC: lit(0x060FFC22), 0x20: lit(0x060FFC22),
                                         0x26: lit(0x060FFC22)}), BASE)

    def test_census(self):
        self.assertEqual(self.e.literals(0x060FFC22), [(BASE + 0xC, [BASE]), (BASE + 0x20, [])])

    def test_odd_halfword_loader(self):           # a mov.l at pc = 2 mod 4 rounds pc down first
        self.assertEqual(self.e.loaders(8), [2])
        self.assertEqual(self.e.lit_at(0), 0x060FFC22)


class CallSites(unittest.TestCase):
    def test_bsr_both_directions_bsrf_and_literals(self):
        tgt = BASE + 0x100
        e = ps.Exe("t", blob(0x400, {0x10: "B076", 0x200: "BF7E", 0x300: "D301", 0x302: "0009", 0x304: "0303",
                                     0x308: lit((tgt - (BASE + 0x308)) & 0xFFFFFFFF), 0x30C: "D0??", 0x380: lit(tgt)}), BASE)
        cs = ps.call_sites([e], tgt)
        self.assertEqual(cs["bsr"], [BASE + 0x10, BASE + 0x200])
        self.assertEqual([(r["at"], r["offset_literal"]) for r in cs["bsrf"]], [(BASE + 0x304, BASE + 0x308)])
        self.assertEqual([(r["at"], r["loads"]) for r in cs["literal"]], [(BASE + 0x380, [])])

    def test_bsr_only_from_the_file_holding_the_target(self):
        other = ps.Exe("o", blob(0x200, {0: "B07E"}), 0x00200000)             # lands on 0x00200100
        self.assertEqual(ps.call_sites([other], 0x00200100)["bsr"], [0x00200000])
        self.assertEqual(ps.call_sites([other], BASE + 0x100)["bsr"], [])


def sgl_blob(pads=1):
    """Synthetic SGL: slSetResultData (newer layout), slSynch (0xEA body, idle callback gbr+972), slRandom."""
    at, rd = {}, 0x100
    for k in range(pads):
        r = rd + 0x400 * k
        at.update({r: "2F46 2F56 4F22 D4?? D5?? D0?? D101", r + 0x42: ps.PAD_TAIL.pattern, r + 0x14: lit(0x0600C5A0)})
    e = 0x1000
    at.update({e - 6: "C412 70FF C013", e: "4F22", e + 0x1A: "B???", e + 0x1C: "C6F3 400B 0009 C413 4011 89FE",
               e + 0xDE: ps.SYNCH_EXIT.pattern, 0x1100: ps.RANDOM.pattern.replace("C6??", "C6CF"),
               0x1800: "D000 D101", 0x1804: lit(BASE + e), 0x1808: lit(0x060FFC22), 0x1810: "C511"})
    b = bytearray(blob(0x2000, at))
    struct.pack_into(">H", b, e + 0x1A, 0xB000 | ((0x1100 - (e + 0x1A + 4)) // 2))       # bsr slRandom
    return ps.Exe("SGL.BIN", bytes(b), BASE)


class Scan(unittest.TestCase):
    def test_synthetic_sgl(self):
        r = ps.scan(sgl_blob())
        it = {i["name"]: i for i in r["items"]}
        self.assertEqual(r["family"], "SGL newer")
        self.assertEqual(it["slSetResultData (pad routine)"]["address"], BASE + 0x100)
        self.assertEqual(it["peripheral-table pointer (Smpc_Peripheral)"]["address"], 0x0600C5A0)
        s = it["slSynch"]
        self.assertEqual((s["address"], s["variant"]["length"], s["variant"]["wait"], s["bsr_slRandom"]),
                         (BASE + 0x1000, 0xEA, "idle callback gbr+972", [0x1A]))
        self.assertEqual([x["at"] for x in s["call_sites"]["literal"]], [BASE + 0x1804])
        self.assertEqual((it["slRandom"]["address"], it["slRandom"]["seed"]), (BASE + 0x1100, 0x060FFF3C))
        self.assertEqual([x["at"] for x in it["_IntCount (vblank count)"]["references"]], [BASE + 0x1808])
        self.assertEqual(it["_IntCount (vblank count)"]["gbr_reads"], [BASE + 0x1810])
        self.assertEqual(ps.problems(r), [])

    def test_two_pad_routines_are_ambiguous(self):
        r = ps.scan(sgl_blob(pads=2))
        pad = r["items"][0]
        self.assertEqual((pad["match"], pad["candidates"]), ("ambiguous", [BASE + 0x100, BASE + 0x500]))
        self.assertIn("slSetResultData (pad routine)", ps.problems(r))

    def test_sbl_rule(self):
        # pushes interleaved with another instruction (Die Hard's shape), sts.l pr, then three SMPC_SF loads
        f = 0x200
        at = {f: "2FE6 2FD6 ED00 D3?? 2FB6 4F22", f + 0x20: "D1??", 0x240: lit(ps.SMPC_SF), 0x300: "D2??",
              0x340: lit(ps.SMPC_SF), 0x600: "D3??", 0x640: lit(ps.SMPC_SF), 0x3000: lit(ps.SMPC_SF)}
        b = bytearray(blob(0x4000, at))
        for ld, lo in ((f + 0x20, 0x240), (0x300, 0x340), (0x600, 0x640)):
            b[ld + 1] = (lo - (ld & ~3) - 4) // 4
        r = ps.scan(ps.Exe("SBL.BIN", bytes(b), BASE))
        self.assertEqual((r["family"], r["items"][0]["address"]), ("SBL", BASE + f))

    def test_unknown_says_so_and_strict_fails(self):
        r = ps.scan(ps.Exe("X.BIN", bytes(0x1000), BASE))
        self.assertEqual((r["family"], r["items"], ps.problems(r)), ("unknown", [], ["library family"]))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "X.BIN")
            with open(p, "wb") as fh:
                fh.write(bytes(0x1000))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(ps.main([p, "--base", "06004000"]), 0)
                self.assertEqual(ps.main([p, "--base", "06004000", "--strict"]), 1)
            self.assertIn("library: unknown", out.getvalue())

    def test_explain(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ps.main(["--explain"]), 0)
        self.assertIn("slSynch call sites", out.getvalue())


# ---- ground truth: what each shipped hook uses (online/patches/<game>/, cited file:line) -------------------------
# exe/also: NAME@ADDR on the retail image (None = the IP's first read). Address keys must equal the scan;
# *_has keys must be a subset of what the scan lists.
FV_VLIT = [0x0601E0A8, 0x0601F570, 0x0601F63C, 0x0602475C, 0x060247D4, 0x0602ED20, 0x06035808, 0x06035AC8, 0x06035C1C,
           0x06036450, 0x060386DC, 0x0603A7E8, 0x060402D0, 0x06042A58,
           0x05C780A4, 0x05C78CD4, 0x05C79888, 0x05C7993C, 0x05C7996C]                  # fighting-vipers/hook.c:52-56
MM_VLIT = [0x06020000 + 4 * x for x in (0x008A, 0x0953, 0x288A, 0x28AD, 0x28D6, 0x28FA, 0x2951, 0x320D, 0x3458,
                                        0x3490, 0x34CF, 0x5082, 0x50A3, 0x611D, 0x6168, 0x620E, 0x6C78, 0x7D6D,
                                        0x852E, 0x9483)] + [0x06014990]                 # megamix/hook.c:46-53
TRUTH = {
    "blast-chamber": dict(exe=None, also=["2NDPROG.BIN@00200100"],                       # mkbc.py:40-41
                          family="SGL newer", per=0x0600C5A0,                            # hook.c:8
                          synch=0x0600D88A, synch_lits_has=[0x06014C64, 0x0020EFB8]),    # hook.c:4, mkbc.py:50-51
    "cotton-boomerang": dict(exe=None, family="SGL newer", per=0x06037F84,               # mkcb.py:39, hook.c:20
                             synch_loaded_in=(0x06004994, 0x06004A94)),                  # its step calls it, NOTES.md:55
    "dodonpachi": dict(exe="01AAAAAA.BIN@06004000", family="SGL newer",                  # mkddp.py:38-40
                       per=0x06005718, synch=0x06004676, rnd=0x0600476C, seed=0x060FFF3C),  # mkddp.py:70, NOTES.md:134,157
    "fighting-vipers": dict(exe=None, also=["SELEPROG.BIN@05C78000"], family="SGL older",    # mkfv.py:37-39,57
                            per=0x06058C18, synch=0x06057C32, rnd=0x06057D04,           # hook.c:62, NOTES.md:99, hook.c:7
                            rnd_bsr=0x06057C38, intcount=FV_VLIT,                        # hook.c:38, hook.c:52-56
                            per_refs_has=[0x0602BA70, 0x0602BAD8, 0x0603A138, 0x0603E054, 0x0603ECDC, 0x06042EF4,
                                          0x05C79C24, 0x05C79DC8]),                      # hook.c:58-60
    "virtua-fighter-2": dict(exe=None, family="SGL older", per=0x060F9C5C,               # mkvf2.py:34, hook.c:68
                             synch=0x0604D2C2, rnd=0x0604D3A0, seed=0x060FFF34,          # NOTES.md:77, hook.c:7,10
                             rnd_bsr=0x0604D2C8, intcount_low_has=[0x0603DF48]),         # hook.c:42, mkvf2.py:59
    "megamix": dict(exe=None, family="SGL older", per=0x0605C6F8, synch=0x0605B62A,      # mkfm.py:37, hook.c:12, NOTES.md:106
                    rnd=0x0605B6F8, rnd_bsr=0x0605B630, intcount=MM_VLIT),               # hook.c:10, hook.c:36
    "radiant-silvergun": dict(exe=None, family="SGL newer", per=0x06003C40,              # mkrsg.py:38-41, hook.c:15
                              synch=0x0600605A, rnd=0x06006164, seed=0x060FFF3C),        # NOTES.md:41,52
    "winter-heat": dict(exe=None, family="SGL newer", per=0x0600FA6C,                    # mkwh.py:43, mkwh.py:61
                        per_refs_has=[0x06042DA0, 0x0604336C, 0x060437CC, 0x06043D38, 0x0604C840],  # mkwh.py:61
                        synch=0x06010796, rnd=0x0601088C, seed=0x060FFF3C),              # mkwh.py:53, NOTES.md:102, hook.c:247
    "keriotosse": dict(exe=None, family="SGL newer", per=0x0601303C,                     # keriotosse.h:21
                       synch=0x0601217A, rnd=0x06012270, seed=0x060FFF3C),               # keriotosse.h:17, NOTES.md:124
    "guardian-force": dict(exe=None, also=["KERNEL.BIN@06016000"], family="SGL newer",   # mkgf.py:37-40
                           per=0x0600E6F0, synch=0x060108E6, rnd=0x060109DC,             # hook.c:18, hook.c:14, NOTES.md:115
                           synch_lits_has=[0x06016B68, 0x0601FD30, 0x0602AA44]),         # test_gf.py:446
    "bomberman": dict(exe="0KRNL.BIN@06006000", family="SBL", getper=0x06098EA4,         # mkbomb.py:30, hook.c:10
                      getper_site=0x06007514),                                           # mkbomb.py:33
    "death-tank": dict(exe="BONUS.BIN@06004000", family="SBL", getper=0x06026910,        # mkdt.py:37, hook.c:5
                       getper_site=0x06004174),                                          # mkdt.py:54
    "die-hard": dict(exe="0.BIN@06004000", family="SBL", getper=0x0604F114,              # mkdh.py:33,43, hook.c:5
                     getper_site=0x0601597C),                                            # mkdh.py:48 (bsrf offset)
    "fire-pro-s": dict(exe="1ST.BIN@06004000", family="SBL", getper=0x0602DB24,          # mkfps.py:54,61, hook.c:6
                       getper_site=0x06005844),                                          # mkfps.py:71
    "guardian-heroes": dict(exe="0KRNL.BIN@06004000", family="SBL", getper=0x060155C2,   # mkgh.py:37, hook.c:12
                            getper_site=0x06007374),                                     # mkgh.py:49
}


def fmt(v):
    return "%08X" % v if isinstance(v, int) else str(v)


def compare(r, t):
    """What the scan r gets wrong against the ground truth t (empty: all of it reproduced)."""
    it = {i["name"].split(" ")[0]: i for i in r["items"]}
    bad = [] if r["family"] == t["family"] else ["family %s, hook's %s" % (r["family"], t["family"])]

    def eq(key, got):
        if key in t and got != t[key]:
            bad.append("%s: scan %s, hook %s" % (key, fmt(got), fmt(t[key])))

    def has(key, got):
        if key in t and not set(t[key]) <= set(got):
            bad.append("%s: not found %s" % (key, [fmt(a) for a in sorted(set(t[key]) - set(got))]))

    get = lambda n, k="address": it.get(n, {}).get(k)                                   # noqa: E731
    sy = get("slSynch", "call_sites") or {"literal": [], "bsr": []}
    eq("per", get("peripheral-table"))
    has("per_refs_has", [x["at"] for x in get("peripheral-table", "references") or []])
    eq("synch", get("slSynch"))
    has("synch_lits_has", [x["at"] for x in sy["literal"]])
    if "synch_loaded_in" in t:
        lo, hi = t["synch_loaded_in"]
        if not any(lo <= a < hi for x in sy["literal"] for a in x["loads"]) and not any(lo <= a < hi for a in sy["bsr"]):
            bad.append("synch_loaded_in: no slSynch call in %08X-%08X" % (lo, hi))
    eq("rnd", get("slRandom"))
    eq("seed", get("slRandom", "seed"))
    if "rnd_bsr" in t:
        bsrs = [get("slSynch") + k for k in get("slSynch", "bsr_slRandom") or []]
        if t["rnd_bsr"] not in bsrs:
            bad.append("rnd_bsr: scan %s, hook %08X" % (["%08X" % a for a in bsrs], t["rnd_bsr"]))
    ic = it.get("_IntCount", {})
    if "intcount" in t and sorted(x["at"] for x in ic.get("references", [])) != sorted(t["intcount"]):
        got = set(x["at"] for x in ic.get("references", []))
        bad.append("intcount: only in scan %s, only in hook %s" % ([fmt(a) for a in sorted(got - set(t["intcount"]))],
                                                                  [fmt(a) for a in sorted(set(t["intcount"]) - got)]))
    has("intcount_low_has", [x["at"] for x in ic.get("low_byte_references", [])])
    eq("getper", get("PER_GetPer"))
    if "getper_site" in t:
        cs = get("PER_GetPer", "call_sites") or {"literal": [], "bsrf": []}
        sites = [x["at"] for x in cs["literal"]] + [x["offset_literal"] for x in cs["bsrf"]]
        if t["getper_site"] not in sites:
            bad.append("getper_site: %08X not among %s" % (t["getper_site"], ["%08X" % s for s in sites]))
    return bad


IMAGES = os.environ.get("PATCHSCAN_IMAGES")
_cache = {}


def run(game):
    """The scan of game's retail data under PATCHSCAN_IMAGES (cached), or None if it is not there."""
    if game in _cache:
        return _cache[game]
    t, d = TRUTH[game], os.path.join(IMAGES or "", game)
    img = sorted(glob.glob(os.path.join(d, "*.cue"))) or sorted(glob.glob(os.path.join(d, "*Track 1*.bin")) +
                                                                  glob.glob(os.path.join(d, "*Track 01*.bin")))
    r = None
    if IMAGES and img:
        r = ps.scan(*ps.from_image(img[0], t["exe"], t.get("also", [])))
    elif IMAGES and t["exe"] and os.path.exists(os.path.join(d, ps.name_at(t["exe"])[0])):
        n, base = ps.name_at(t["exe"])
        also = ["%s@%X" % (os.path.join(d, a), b) for a, b in map(ps.name_at, t.get("also", []))]
        r = ps.scan(*ps.from_files(os.path.join(d, n), base, also))
    _cache[game] = r
    return r


def need(test, game):
    r = run(game)
    if r is None:
        test.skipTest("no retail data for %s: set PATCHSCAN_IMAGES=DIR with DIR/%s/ (NOT checked)" % (game, game))
    return r


class GroundTruth(unittest.TestCase):
    pass


class ProveFail(unittest.TestCase):
    """Every ground-truth comparison can fail: a moved expected address, or a broken signature, is caught."""


def _truth_test(game):
    def test(self):
        self.assertEqual(compare(need(self, game), TRUTH[game]), [])
    return test


def _moved_test(game):
    def test(self):
        r = need(self, game)
        for key, v in TRUTH[game].items():
            if key in ("exe", "also"):
                continue
            if key == "family":
                moved = "unknown"
            elif key == "synch_loaded_in":
                moved = (v[0] + 0x1000, v[1] + 0x1000)
            elif isinstance(v, list):
                moved = v[:-1] + [v[-1] + 4]
            else:
                moved = v + 2
            self.assertTrue(compare(r, dict(TRUTH[game], **{key: moved})), "%s: %s moved, still passes" % (game, key))
    return test


def _broken_sig_test(game):
    def test(self):
        need(self, game)
        t = TRUTH[game]
        if t["family"] == "SBL":
            saved, ps.SMPC_SF = ps.SMPC_SF, ps.SMPC_SF ^ 0x100
            sigs = []
        else:
            saved = None
            uses = {"PAD_TAIL": ("per",), "SYNCH_EXIT": ("synch", "synch_loaded_in"), "RANDOM": ("rnd",)}
            sigs = [(n, getattr(ps, n)) for n, keys in uses.items() if any(k in t for k in keys)]
        try:
            for name, sig in sigs or [(None, None)]:
                if sig is not None:
                    setattr(ps, name, ps.Sig(sig.name, ("F" if sig.pattern[0] != "F" else "E") + sig.pattern[1:]))
                try:
                    _cache.pop(game, None)
                    self.assertTrue(compare(run(game), t), "%s: broken %s, still passes" % (game, name or "SMPC_SF"))
                finally:
                    if sig is not None:
                        setattr(ps, name, sig)
        finally:
            if saved is not None:
                ps.SMPC_SF = saved
            _cache.pop(game, None)
    return test


for _g in TRUTH:
    _n = _g.replace("-", "_")
    setattr(GroundTruth, "test_" + _n, _truth_test(_g))
    setattr(ProveFail, "test_moved_" + _n, _moved_test(_g))
    setattr(ProveFail, "test_broken_signature_" + _n, _broken_sig_test(_g))


if __name__ == "__main__":
    unittest.main()
