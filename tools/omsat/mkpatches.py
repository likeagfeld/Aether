"""The Aether Online games list's patches: from a retail image and its built Aether Online disc, the BPS patch that the
Card Manager's "Make Aether Online discs from my images" applies (manager/.../Online/OnlinePatcher.cs, Bps.cs), and the
game's `patches` entry in online/games/aether_online_games.json.

    python -m omsat.mkpatches make --title "DIE HARD ARCADE 2P" --base RETAIL.cue --built OUT/online/SBDHL/SBDHL.cue \\
        --dat redump.dat [--dat tosec.dat] [--scrub --disc-out DIR] [--json ...] [--patches ...]
    python -m omsat.mkpatches check [--json ...] [--patches ...]     every listed patch against its file
    python -m omsat.mkpatches stamp [--switchboard COMMIT]             a new revision (after a hand edit); move the pin
    python -m omsat.mkpatches apply SOURCE PATCH OUT                   Bps.cs's rules, in Python

make (--built: a disc switchboard made, python -m omsat.sbdiscs make: its Track 01 must be the one the vendored
switchboard's games.json lists for its match id, so every patch makes switchboard's own disc):
1. Both cues are read as tracks (a single-file image is cut where Redump cuts: a track starts at its INDEX 00, else 01).
   The tracks after Track 01 must be the retail image's, byte for byte: the Card Manager copies the user's own.
2. With --dat, every retail track must be one game's in a Redump DAT (size and CRC32); the entry's `base` records the
   DAT name and Track 01's size, CRC32, MD5 and SHA-1, and the TOSEC name whose ISO is Track 01's user data, if any.
3. The XBAND interface (XBAND OS's XBAND/XBAND.DAT, XBAND/DRAMDB.BIN and THEME files, and the old XBAND OS mkdisc.py
   leaves in the unused sectors right after XBAND/XBAND.BIN's new end) must not come from the patch: a target sector there that is not zero and whose data the retail disc does not
   have refuses the patch. --scrub zeroes them first (fresh EDC/ECC; --disc-out writes that disc, to test it).
4. The disc's match id is read as the helper reads it (online/switchboard/helper/sbhelper.py read_disc, the vendored switchboard helper); a different one than
   the entry's replaces it, and says so (the helper and ONLINE.IDX use it).
5. The patch is written to <patches>/<title slug>.bps, applied back (Bps.cs's checks) and compared with the target;
   the entry gets one patch per retail Track 01 (an entry for the same source is replaced) and build.track01_md5.
The output is deterministic: the same images make the same patch and the same json.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import struct
import sys
import time
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from . import sbdiscs, sbmanifest, sbvendor

ROOT = Path(__file__).resolve().parents[2]
JSON = ROOT / "online" / "games" / "aether_online_games.json"
PATCHES = ROOT / "online" / "games" / "patches"
PATCH_URL = "patches/"
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.()!',&+\-]{0,63}$")                  # OnlineGames.SafeName
SECTOR, USER = 2352, 2048
MAX_PATCH = 64 << 20                                                                    # OnlinePatcher.MaxPatch
INTERFACE = ("XBAND/XBAND.DAT", "XBAND/DRAMDB.BIN")                                     # XBAND OS screens, sounds, text
INTERFACE_DIRS = ("XBAND/THEME",)


class PatchError(Exception):
    pass


# --- BPS -------------------------------------------------------------------------------------------------------------

def crc32(b) -> int:
    return zlib.crc32(b) & 0xFFFFFFFF


def _num(x: int) -> bytes:
    out = bytearray()
    while True:
        b = x & 0x7F
        x >>= 7
        if x == 0:
            out.append(0x80 | b)
            return bytes(out)
        out.append(b)
        x -= 1


def _read_num(p, at: int, end: int) -> tuple[int, int]:
    data, shift = 0, 1
    while True:
        if at >= end:
            raise PatchError("the patch ends inside a number")
        x = p[at]
        at += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            return data, at
        if shift > 1 << 49:
            raise PatchError("a number in the patch is too large")
        shift <<= 7
        data += shift


class _Ops:
    """Actions in target order, merged where they continue each other: ('S', source offset, n), ('T', target offset,
    n) and ('L', bytes)."""

    def __init__(self):
        self.ops: list = []
        self.o = 0

    def source(self, s: int, n: int):
        if n <= 0:
            return
        last = self.ops[-1] if self.ops else None
        if last and last[0] == "S" and last[1] + last[2] == s:
            self.ops[-1] = ("S", last[1], last[2] + n)
        else:
            self.ops.append(("S", s, n))
        self.o += n

    def literal(self, b: bytes):
        if not b:
            return
        last = self.ops[-1] if self.ops else None
        if last and last[0] == "L":
            last[1].extend(b)
        else:
            self.ops.append(("L", bytearray(b)))
        self.o += len(b)

    def zeros(self, n: int, target_before_zero: bool):
        """n zero bytes: a TargetCopy of the byte before when it is zero, else one literal zero first."""
        if n <= 0:
            return
        if not target_before_zero:
            self.literal(b"\x00")
            n -= 1
            if n == 0:
                return
        d = self.o - 1
        last = self.ops[-1] if self.ops else None
        if last and last[0] == "T" and last[1] + last[2] == d:
            self.ops[-1] = ("T", last[1], last[2] + n)
        else:
            self.ops.append(("T", d, n))
        self.o += n


def _diff_into(ops: _Ops, t, t0: int, n: int, s, s0: int | None, tprev_zero: bool):
    """t[t0:t0+n] against s[s0:s0+n] (None: nothing to compare): equal runs of 8 bytes or more are copied, zero runs of
    16 or more repeated, the rest read from the patch."""
    i = 0
    lit_from = 0
    while i < n:
        if s0 is not None and t[t0 + i] == s[s0 + i]:
            j = i
            while j < n and t[t0 + j] == s[s0 + j]:
                j += 1
            if j - i >= 8:
                ops.literal(bytes(t[t0 + lit_from:t0 + i]))
                ops.source(s0 + i, j - i)
                i = lit_from = j
                continue
            i = j
            continue
        if t[t0 + i] == 0:
            j = i
            while j < n and t[t0 + j] == 0:
                j += 1
            if j - i >= 16:
                ops.literal(bytes(t[t0 + lit_from:t0 + i]))
                before = t[t0 + i - 1] == 0 if t0 + i > 0 else False
                ops.zeros(j - i, before)
                i = lit_from = j
                continue
            i = j
            continue
        i += 1
    ops.literal(bytes(t[t0 + lit_from:t0 + n]))


def _key(user) -> bytes:
    return hashlib.blake2b(user, digest_size=12).digest()


def encode(source: bytes, target: bytes, metadata: bytes = b"") -> bytes:
    index: dict[bytes, int] = {}
    for k in range(len(source) // SECTOR):
        index.setdefault(_key(source[k * SECTOR + 16:k * SECTOR + 16 + USER]), k)
    ops = _Ops()
    zero = bytes(SECTOR)
    o = 0
    while o < len(target):
        n = min(SECTOR, len(target) - o)
        same = o + n <= len(source)
        if same and target[o:o + n] == source[o:o + n]:
            ops.source(o, n)
        elif n == SECTOR and target[o:o + n] == zero:
            ops.zeros(n, o > 0 and target[o - 1] == 0)
        else:
            ref = o if same else None
            if n == SECTOR:
                k = index.get(_key(target[o + 16:o + 16 + USER]))
                if k is not None and source[k * SECTOR + 16:k * SECTOR + 16 + USER] == target[o + 16:o + 16 + USER]:
                    ref = k * SECTOR
            _diff_into(ops, target, o, n, source, ref, o > 0 and target[o - 1] == 0)
        o += n
    assert ops.o == len(target)

    out = bytearray(b"BPS1")
    out += _num(len(source)) + _num(len(target)) + _num(len(metadata)) + metadata
    o = src_rel = dst_rel = 0
    for op in ops.ops:
        if op[0] == "S":
            _, s, n = op
            if s == o:
                out += _num(((n - 1) << 2) | 0)
            else:
                d = s - src_rel
                out += _num(((n - 1) << 2) | 2) + _num((abs(d) << 1) | (d < 0))
                src_rel = s + n
        elif op[0] == "L":
            n = len(op[1])
            out += _num(((n - 1) << 2) | 1) + op[1]
        else:
            _, s, n = op
            d = s - dst_rel
            out += _num(((n - 1) << 2) | 3) + _num((abs(d) << 1) | (d < 0))
            dst_rel = s + n
        o += op[2] if op[0] != "L" else len(op[1])
    out += struct.pack("<II", crc32(source), crc32(target))
    out += struct.pack("<I", crc32(out))
    return bytes(out)


def header(patch: bytes) -> dict:
    """Bps.Header: sizes, metadata and CRCs; refuses a patch whose own CRC does not match."""
    if len(patch) < 4 + 3 + 12 or patch[:4] != b"BPS1":
        raise PatchError("not a BPS patch")
    pc = struct.unpack_from("<I", patch, len(patch) - 4)[0]
    if crc32(patch[:-4]) != pc:
        raise PatchError("the patch's CRC32 is not %08X" % pc)
    end, at = len(patch) - 12, 4
    src, at = _read_num(patch, at, end)
    dst, at = _read_num(patch, at, end)
    meta, at = _read_num(patch, at, end)
    if meta > end - at:
        raise PatchError("the patch's metadata runs past its end")
    sc, tc = struct.unpack_from("<II", patch, len(patch) - 12)
    return {"source_size": src, "target_size": dst, "metadata": patch[at:at + meta], "source_crc": sc,
            "target_crc": tc, "patch_crc": pc, "actions_at": at + meta}


def apply(source: bytes, patch: bytes) -> bytes:
    """Bps.Apply, check for check."""
    h = header(patch)
    if len(source) != h["source_size"]:
        raise PatchError("the source is %d B, the patch is for %d B" % (len(source), h["source_size"]))
    if crc32(source) != h["source_crc"]:
        raise PatchError("the source's CRC32 is %08X, the patch is for %08X" % (crc32(source), h["source_crc"]))
    end, at = len(patch) - 12, h["actions_at"]
    target = bytearray(h["target_size"])
    o = src_rel = dst_rel = 0
    while at < end:
        n, at = _read_num(patch, at, end)
        ln = (n >> 2) + 1
        if ln > len(target) - o:
            raise PatchError("an action writes past the target's end")
        cmd = n & 3
        if cmd == 0:
            if o + ln > len(source):
                raise PatchError("a SourceRead reads past the source's end")
            target[o:o + ln] = source[o:o + ln]
        elif cmd == 1:
            if ln > end - at:
                raise PatchError("a TargetRead runs past the patch's end")
            target[o:o + ln] = patch[at:at + ln]
            at += ln
        elif cmd == 2:
            d, at = _read_num(patch, at, end)
            src_rel += -(d >> 1) if d & 1 else d >> 1
            if src_rel < 0 or src_rel + ln > len(source):
                raise PatchError("a SourceCopy reads outside the source")
            target[o:o + ln] = source[src_rel:src_rel + ln]
            src_rel += ln
        else:
            d, at = _read_num(patch, at, end)
            dst_rel += -(d >> 1) if d & 1 else d >> 1
            if dst_rel < 0 or dst_rel >= o:
                raise PatchError("a TargetCopy reads outside what is written")
            if dst_rel + ln <= o:
                target[o:o + ln] = target[dst_rel:dst_rel + ln]
            else:                                   # overlapping: Bps.cs copies a byte at a time, which repeats
                p = o - dst_rel                     # the last p bytes
                target[o:o + ln] = (bytes(target[dst_rel:o]) * (ln // p + 1))[:ln]
            dst_rel += ln
        o += ln
    if o != len(target):
        raise PatchError("the patch writes %d B of a %d B target" % (o, len(target)))
    if crc32(target) != h["target_crc"]:
        raise PatchError("the result's CRC32 is %08X, the patch makes %08X" % (crc32(target), h["target_crc"]))
    return bytes(target)


# --- Mode 1 sectors (EDC/ECC: ECM's tables, the CD-ROM standard's polynomials) ---------------------------------------

_ECC_F = [0] * 256
_ECC_B = [0] * 256
_EDC = [0] * 256
for _i in range(256):
    _j = ((_i << 1) ^ (0x11D if _i & 0x80 else 0)) & 0xFF
    _ECC_F[_i] = _j
    _ECC_B[_i ^ _j] = _i
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    _EDC[_i] = _e


def _edc(data) -> int:
    e = 0
    for b in data:
        e = (e >> 8) ^ _EDC[(e ^ b) & 0xFF]
    return e


def _ecc(sec, major_count, minor_count, major_mult, minor_inc, dst):
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = sec[12 + index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = _ECC_F[a]
        a = _ECC_B[_ECC_F[a] ^ b]
        sec[dst + major] = a
        sec[dst + major + major_count] = a ^ b


def mode1_sector(lba: int, user: bytes) -> bytes:
    def bcd(v):
        return ((v // 10) << 4) | (v % 10)
    sec = bytearray(SECTOR)
    sec[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
    f = lba + 150
    sec[12:16] = bytes([bcd(f // 4500), bcd((f // 75) % 60), bcd(f % 75), 1])
    sec[16:16 + USER] = user
    sec[2064:2068] = struct.pack("<I", _edc(sec[0:2064]))
    _ecc(sec, 86, 24, 2, 86, 0x81C)
    _ecc(sec, 52, 43, 86, 88, 0x8C8)
    return bytes(sec)


# --- ISO 9660 --------------------------------------------------------------------------------------------------------

def _user(t, lba: int) -> bytes:
    return bytes(t[lba * SECTOR + 16:lba * SECTOR + 16 + USER])


def _extent(t, lba: int, size: int) -> bytes:
    return b"".join(_user(t, lba + k) for k in range(-(-size // USER)))[:size]


def iso_extents(t) -> tuple[dict[str, tuple[int, int]], set[int]]:
    """Every file's (lba, size) by path ('XBAND/XBAND.BIN'), and every sector the volume uses: the system area,
    the volume descriptors, the path tables, the directories and the files."""
    pvd = _user(t, 16)
    if pvd[1:6] != b"CD001":
        raise PatchError("Track 01 is not ISO 9660")
    used = set(range(16))
    lba = 16
    while lba < len(t) // SECTOR:
        used.add(lba)
        if _user(t, lba)[0] == 255:
            break
        lba += 1
    pt_size = struct.unpack_from("<I", pvd, 132)[0]
    for at, fmt in ((140, "<I"), (144, "<I"), (148, ">I"), (152, ">I")):
        p = struct.unpack_from(fmt, pvd, at)[0]
        if p:
            used.update(range(p, p + -(-pt_size // USER)))
    files: dict[str, tuple[int, int]] = {}

    def walk(lba, size, path, depth):
        if depth > 16:
            return
        used.update(range(lba, lba + -(-size // USER)))
        raw = _extent(t, lba, size)
        i = 0
        while i < len(raw):
            n = raw[i]
            if n == 0:
                i = (i // USER + 1) * USER
                continue
            e = raw[i:i + n]
            i += n
            name = e[33:33 + e[32]]
            if name in (b"\x00", b"\x01") or n < 34:
                continue
            name = name.decode("latin-1").split(";")[0].upper()
            el, es = struct.unpack_from("<I", e, 2)[0], struct.unpack_from("<I", e, 10)[0]
            if e[25] & 2:
                walk(el, es, path + name + "/", depth + 1)
            else:
                files[path + name] = (el, es)
                used.update(range(el, el + -(-es // USER)))

    walk(struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0], "", 0)
    return files, used


def interface_sectors(t) -> dict[int, str]:
    """The sectors of XBAND OS's interface files, and every sector the volume does not use, by what they are."""
    files, used = iso_extents(t)
    out: dict[int, str] = {}
    other: set[int] = set()                 # a sector another file also names is that file's (mkbomb.py puts the
    for path, (lba, size) in files.items():  # library and hook in XBAND/THEME00/XBANDSET.BMP's extent)
        mine = range(lba, lba + -(-size // USER))
        if path in INTERFACE or any(path.startswith(d) for d in INTERFACE_DIRS):
            for k in mine:
                out[k] = path
        else:
            other.update(mine)
    for k in other:
        out.pop(k, None)
    # The old XBAND OS left past XBAND/XBAND.BIN's new end (mkdisc.py writes the front end over its start and
    # shortens the record): the unused sectors right after it.
    if "XBAND/XBAND.BIN" in files:
        lba, size = files["XBAND/XBAND.BIN"]
        k = lba + -(-size // USER)
        while k < len(t) // SECTOR and k not in used:
            out.setdefault(k, "(no file)")
            k += 1
    return out


def interface_added(source: bytes, target: bytes) -> dict[str, int]:
    """Interface sectors of the target that are not zero and whose user data the source does not have: by file."""
    have = {_key(source[k * SECTOR + 16:k * SECTOR + 16 + USER]) for k in range(len(source) // SECTOR)}
    zero = bytes(USER)
    out: dict[str, int] = {}
    for lba, what in sorted(interface_sectors(target).items()):
        u = _user(target, lba)
        if u != zero and _key(u) not in have:
            out[what] = out.get(what, 0) + 1
    return out


def scrub(source: bytes, target: bytes) -> tuple[bytes, dict[str, int]]:
    """The target with every added interface sector's user data zeroed (fresh EDC/ECC)."""
    have = {_key(source[k * SECTOR + 16:k * SECTOR + 16 + USER]) for k in range(len(source) // SECTOR)}
    zero = bytes(USER)
    t = bytearray(target)
    done: dict[str, int] = {}
    for lba, what in sorted(interface_sectors(target).items()):
        u = _user(target, lba)
        if u != zero and _key(u) not in have:
            t[lba * SECTOR:(lba + 1) * SECTOR] = mode1_sector(lba, zero)
            done[what] = done.get(what, 0) + 1
    return bytes(t), done


# --- cues and DATs ---------------------------------------------------------------------------------------------------

_FILE = re.compile(r'^\s*FILE\s+"([^"]+)"', re.I)
_TRACK = re.compile(r"^\s*TRACK\s+(\d+)\s+(\S+)", re.I)
_INDEX = re.compile(r"^\s*INDEX\s+(\d+)\s+(\d+):(\d+):(\d+)", re.I)


def tracks(cue: Path) -> list[dict]:
    """The image's tracks as Redump cuts them: [{no, mode, path, offset, size}]."""
    files: list = []
    for line in Path(cue).read_text(encoding="latin-1").splitlines():
        if m := _FILE.match(line):
            files.append([Path(cue).parent / m.group(1), []])
        elif (m := _TRACK.match(line)) and files:
            files[-1][1].append({"no": int(m.group(1)), "mode": m.group(2).upper(), "index": {}})
        elif (m := _INDEX.match(line)) and files and files[-1][1]:
            f = (int(m.group(2)) * 60 + int(m.group(3))) * 75 + int(m.group(4))
            files[-1][1][-1]["index"][int(m.group(1))] = f * SECTOR
    out = []
    for path, ts in files:
        size = path.stat().st_size
        starts = [0 if i == 0 else t["index"].get(0, t["index"].get(1, 0)) for i, t in enumerate(ts)]
        for i, t in enumerate(ts):
            end = starts[i + 1] if i + 1 < len(ts) else size
            out.append({"no": t["no"], "mode": t["mode"], "path": path, "offset": starts[i], "size": end - starts[i]})
    if not out:
        raise PatchError("%s names no tracks" % cue)
    return out


def read_track(t: dict) -> bytes:
    with open(t["path"], "rb") as f:
        f.seek(t["offset"])
        b = f.read(t["size"])
    if len(b) != t["size"]:
        raise PatchError("%s is shorter than its cue says" % t["path"])
    return b


def track_crc(t: dict) -> int:
    c = 0
    with open(t["path"], "rb") as f:
        f.seek(t["offset"])
        left = t["size"]
        while left:
            b = f.read(min(1 << 22, left))
            if not b:
                raise PatchError("%s is shorter than its cue says" % t["path"])
            c = zlib.crc32(b, c)
            left -= len(b)
    return c & 0xFFFFFFFF


def load_dat(path: Path) -> list[tuple[str, list[dict]]]:
    """(game name, roms) from a Logiqx XML DAT (Redump, TOSEC)."""
    out = []
    for g in ET.parse(path).getroot().iter("game"):
        roms = [{k: r.get(k) for k in ("name", "size", "crc", "md5", "sha1")} for r in g.iter("rom")]
        out.append((g.get("name"), roms))
    return out


def dat_game(dats: list, sizes_crcs: list[tuple[int, int]]) -> str | None:
    """The DAT game whose roms are these tracks in order (size and CRC32)."""
    want = [(s, "%08x" % c) for s, c in sizes_crcs]
    for name, roms in dats:
        got = [(int(r["size"]), (r["crc"] or "").lower()) for r in roms if r["name"].lower().endswith((".bin", ".raw"))]
        if got == want:
            return name
    return None


def dat_iso(dats: list, size: int, crc: int) -> str | None:
    """The DAT game with an .iso of this size and CRC32 (TOSEC's 2048-byte data track)."""
    for name, roms in dats:
        for r in roms:
            if r["name"].lower().endswith(".iso") and int(r["size"]) == size and (r["crc"] or "").lower() == "%08x" % crc:
                return name
    return None


# --- the games list --------------------------------------------------------------------------------------------------

def read_disc(cue: Path):
    spec = importlib.util.spec_from_file_location("sbhelper", ROOT / "online" / "switchboard" / "helper" / "sbhelper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read_disc(str(cue))


def switchboard_disc(cue: Path, track01: bytes) -> dict:
    """The pinned switchboard games.json's entry for the built disc: its match id there, and its Track 01 exactly the
    one listed (the disc mkonline.py makes at the pin), else PatchError."""
    got = read_disc(cue)
    if not got:
        raise PatchError("%s has no switchboard payload (no match id)" % cue)
    mid = "%08X" % got[0]
    e = sbdiscs.entry_by_match(mid)
    if e is None:
        raise PatchError("%s: match id %s is not in switchboard's games.json at %s" % (cue, mid, sbvendor.short()))
    md5 = hashlib.md5(track01).hexdigest()
    front = sbmanifest.front_of(e, md5)        # the default front's or (schema 2) FRONT=aether's; an absent md5 never
    if front is None:
        raise PatchError("%s: Track 01 %s is not %s's at switchboard %s (%s%s): make it with python -m omsat.sbdiscs make"
                         % (cue, md5, e["disc"], sbvendor.short(), e.get("track01_md5"),
                            ", FRONT=aether %s" % e["track01_md5_aether"] if e.get("track01_md5_aether") else ""))
    return dict(e, front=front, built_md5=e["track01_md5_aether"] if front == "aether" else e["track01_md5"])


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


COMMIT = re.compile(r"^[0-9a-f]{7,40}$")


def stamp(doc: dict, switchboard: str | None = None, now: float | None = None) -> dict:
    rev = max(int(time.strftime("%Y%m%d%H%M", time.gmtime(now))), int(doc.get("revision", 0)) + 1)
    pin = switchboard or doc.get("switchboard")
    out = {"version": doc.get("version", 1), "revision": rev}
    if pin:
        if not COMMIT.match(pin):
            raise PatchError("%r is not a switchboard commit" % pin)
        out["switchboard"] = pin
    out.update((k, v) for k, v in doc.items() if k not in out)
    return out


def save_json(path: Path, doc: dict):
    """Written with a new revision (stamp)."""
    path.write_bytes((json.dumps(stamp(doc), indent=2) + "\n").encode("utf-8"))


def patch_entry(game: dict, patch: bytes, source: bytes, target: bytes) -> dict:
    h = header(patch)
    name = slug(game["title"]) + ".bps"
    return {"url": PATCH_URL + name, "patch_crc32": "%08X" % h["patch_crc"],
            "source": {"crc32": "%08X" % crc32(source), "size": len(source)},
            "target": {"crc32": "%08X" % crc32(target), "size": len(target)},
            "file": game["folder"] + " (Track 01).bin"}


def check(doc: dict, patches: Path) -> list[str]:
    """Every listed patch: its file is there, reads, and is what the list says; the list has a revision and a pin."""
    bad = []
    if not isinstance(doc.get("revision"), int) or doc["revision"] <= 0:
        bad.append("the list has no revision: run mkpatches stamp")
    if not COMMIT.match(str(doc.get("switchboard", ""))):
        bad.append("the list pins no switchboard commit (\"switchboard\")")
    for g in doc["games"]:
        for p in g.get("patches", []):
            if not p["url"].startswith(PATCH_URL) or "/" in p["url"][len(PATCH_URL):] or ".." in p["url"]:
                bad.append("%s: %s is not in %s" % (g["title"], p["url"], PATCH_URL))
                continue
            if not SAFE_NAME.match(p["file"]):
                bad.append("%s: file %r is not a FAT-safe name" % (g["title"], p["file"]))
            f = patches / p["url"][len(PATCH_URL):]
            if not f.is_file():
                bad.append("%s: %s is missing" % (g["title"], f))
                continue
            b = f.read_bytes()
            try:
                h = header(b)
            except PatchError as e:
                bad.append("%s: %s: %s" % (g["title"], f.name, e))
                continue
            if len(b) > MAX_PATCH:
                bad.append("%s: %s is larger than the Card Manager takes" % (g["title"], f.name))
            got = ("%08X" % h["patch_crc"], "%08X" % h["source_crc"], h["source_size"], "%08X" % h["target_crc"], h["target_size"])
            want = (p["patch_crc32"], p["source"]["crc32"], p["source"]["size"], p["target"]["crc32"], p["target"]["size"])
            if got != want:
                bad.append("%s: %s is %s, the list says %s" % (g["title"], f.name, got, want))
    return bad


def make(a) -> int:
    doc = load_json(a.json)
    game = next((g for g in doc["games"] if g["title"] == a.title), None)
    if game is None:
        raise PatchError("no game titled %r in %s" % (a.title, a.json))
    base, built = tracks(a.base), tracks(a.built)
    if [(t["no"], t["mode"]) for t in base] != [(t["no"], t["mode"]) for t in built]:
        raise PatchError("the built disc's tracks are not the retail image's: %s vs %s"
                         % ([(t["no"], t["mode"]) for t in built], [(t["no"], t["mode"]) for t in base]))
    if base[0]["mode"] != "MODE1/2352":
        raise PatchError("Track 01 is %s, not MODE1/2352" % base[0]["mode"])
    crcs = [track_crc(t) for t in base]
    for t, c in zip(built[1:], crcs[1:]):
        b = next(x for x in base if x["no"] == t["no"])
        if t["size"] != b["size"] or track_crc(t) != c:
            raise PatchError("Track %02d of the built disc is not the retail image's" % t["no"])
    source, target = read_track(base[0]), read_track(built[0])
    sb = switchboard_disc(a.built, target)
    print("built    %s: %s at switchboard %s (%s front), Track 01 %s" % (a.built, sb["disc"], sbvendor.short(), sb["front"],
                                                                     sb["built_md5"]))

    info = {}
    if a.dat:
        dats = [g for d in a.dat for g in load_dat(d)]
        name = dat_game(dats, [(t["size"], c) for t, c in zip(base, crcs)])
        if name is None:
            raise PatchError("the retail image is not a game of %s (every track's size and CRC32)" % ", ".join(map(str, a.dat)))
        info["redump"] = name
        info["track01"] = {"size": len(source), "crc32": "%08X" % crcs[0], "md5": hashlib.md5(source).hexdigest(),
                           "sha1": hashlib.sha1(source).hexdigest()}
        users = b"".join(source[k * SECTOR + 16:k * SECTOR + 16 + USER] for k in range(len(source) // SECTOR))
        if (tosec := dat_iso(dats, len(users), crc32(users))) is not None:
            info["tosec"] = tosec

    if a.scrub:
        target, done = scrub(source, target)
        for what, n in sorted(done.items()):
            print("scrubbed %-22s %5d sectors" % (what, n))
    added = interface_added(source, target)
    if added:
        for what, n in sorted(added.items()):
            print("interface %-22s %5d sectors not on the retail disc" % (what, n))
        if not a.allow_interface:
            raise PatchError("the patch would carry the XBAND interface (--scrub zeroes it)")

    cue = a.built
    if a.disc_out:
        out = Path(a.disc_out)
        out.mkdir(parents=True, exist_ok=True)
        t1 = game["folder"] + " (Track 01).bin"
        (out / t1).write_bytes(target)
        text = Path(a.built).read_text(encoding="latin-1")
        names = re.findall(r'FILE\s+"([^"]+)"', text)
        text = text.replace('"%s"' % names[0], '"%s"' % t1, 1)
        for n in names[1:]:
            if not (out / n).exists():
                shutil.copyfile(Path(a.built).parent / n, out / n)
        cue = out / (game["folder"] + ".cue")
        cue.write_bytes(text.encode("latin-1"))
        print("disc     %s" % cue)
    got = read_disc(cue)
    if not got:
        raise PatchError("%s has no Aether Online payload (no match id)" % cue)
    mid = "%08X" % got[0]
    if mid != game["match_id"]:
        print("MATCH ID CHANGED  %s: %s -> %s (the helper and ONLINE.IDX use it)" % (game["title"], game["match_id"], mid))
        game["match_id"] = mid

    patch = encode(source, target, b"")
    if apply(source, patch) != target:
        raise PatchError("the patch does not make the target")
    if len(patch) > MAX_PATCH:
        raise PatchError("the patch is %d B, more than the Card Manager takes" % len(patch))
    entry = patch_entry(game, patch, source, target)
    if not SAFE_NAME.match(entry["file"]):
        raise PatchError("%r is not a FAT-safe file name" % entry["file"])
    a.patches.mkdir(parents=True, exist_ok=True)
    (a.patches / entry["url"].rsplit("/", 1)[1]).write_bytes(patch)
    game["patches"] = [p for p in game.get("patches", []) if p["source"]["crc32"] != entry["source"]["crc32"]] + [entry]
    for b in game.get("base", []):
        b.update(info)
    game["build"] = {"name": "%s at switchboard %s%s" % (sb["disc"], sbvendor.short(),
                                                          ", FRONT=aether" if sb["front"] == "aether" else ""),
                     "disc_track01_md5": sb["built_md5"], "track01_md5": hashlib.md5(target).hexdigest()}
    save_json(a.json, doc)
    print("%-24s match %s  source %s %d B (%s)  target %s %d B  patch %s %d B  round trip OK"
          % (game["title"], mid, entry["source"]["crc32"], len(source), info.get("redump", "no DAT"),
             entry["target"]["crc32"], len(target), entry["patch_crc32"], len(patch)))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--title", required=True, help="the game's title in the list")
    m.add_argument("--base", required=True, type=Path, help="the retail image's .cue")
    m.add_argument("--built", required=True, type=Path, help="the built Aether Online disc's .cue")
    m.add_argument("--dat", action="append", type=Path, default=[], help="a Redump or TOSEC DAT (repeatable)")
    m.add_argument("--scrub", action="store_true", help="zero the XBAND interface sectors the retail disc lacks")
    m.add_argument("--allow-interface", action="store_true", help=argparse.SUPPRESS)
    m.add_argument("--disc-out", type=Path, help="write the patched disc here (with --scrub: the disc to test)")
    for p in (m, c := sub.add_parser("check")):
        p.add_argument("--json", type=Path, default=JSON)
        p.add_argument("--patches", type=Path, default=PATCHES)
    st = sub.add_parser("stamp")
    st.add_argument("--json", type=Path, default=JSON)
    st.add_argument("--switchboard", help="pin R11's games manifest at this switchboard commit")
    ap_ = sub.add_parser("apply")
    ap_.add_argument("source", type=Path)
    ap_.add_argument("patch", type=Path)
    ap_.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "make":
            return make(a)
        if a.cmd == "stamp":
            doc = stamp(load_json(a.json), a.switchboard)
            a.json.write_bytes((json.dumps(doc, indent=2) + "\n").encode("utf-8"))
            print("revision %d, switchboard %s" % (doc["revision"], doc.get("switchboard")))
            return 0
        if a.cmd == "check":
            bad = check(load_json(a.json), a.patches)
            for b in bad:
                print(b)
            print("%d problem(s)" % len(bad))
            return 1 if bad else 0
        a.out.write_bytes(apply(a.source.read_bytes(), a.patch.read_bytes()))
        return 0
    except PatchError as e:
        print("mkpatches: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
