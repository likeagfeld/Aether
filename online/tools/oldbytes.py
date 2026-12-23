#!/usr/bin/env python3
"""oldbytes.py: does a disc image hold any run of the old boot files' bytes? A second check, independent of mkaether's
scan: it shares none of its code or data and reads the built image, not the patch.

    python3 oldbytes.py scan --ref FILE [--ref FILE ...] [--runtime LIB ...] [--source IMAGE] [--min N] IMAGE ...
    python3 oldbytes.py apply SOURCE PATCH.bps OUT     a BPS patch applied (its CRCs checked), to scan the result

IMAGE is a .cue (its data tracks), a .iso (2048-byte sectors) or a raw .bin (2352-byte sectors, Mode 1 or Mode 2).
Each data track's user data is read as one stream, so a run across a sector boundary is still one run.

A run is a maximal stretch of the image's user data equal to a stretch of a reference file, MIN_RUN bytes or longer.
It does not count when it is "filler" (one byte value but for fewer than WINDOW bytes) or "runtime" (a --runtime blob,
the toolchain's libgcc.a or libc.a, holds all of it but for fewer than WINDOW bytes at one end: generic compiler code
our programs link too); otherwise it is "old". References are indexed at every offset by WINDOW-byte
keys, less filler (a window repeating with a period of FILLER_PERIOD bytes or less), and the image is probed every
STRIDE bytes; as MIN_RUN >= WINDOW + STRIDE - 1, every run that is not all filler at the probes is found.

With --source (the image the scanned ones were built from) an "old" run the source also holds is reported, not failed.
Prints per image the matched bytes and each run's offsets and ISO 9660 file; exits 1 if any image has a failing run,
2 on a usage or input error. It prints hashes and offsets, never bytes.
"""
import argparse
import bisect
import hashlib
import os
import struct
import sys
import zlib

WINDOW, STRIDE = 16, 16
MIN_RUN = 32
FILLER_PERIOD = 8
SYNC = b"\x00" + b"\xff" * 10 + b"\x00"


class InputError(Exception):
    pass


# --- reading images -------------------------------------------------------------------------------------------------

def _sector_layout(raw: bytes, at: int = 0):
    """(sector size, user data offset) of a raw track from its first sector's sync and mode."""
    if raw[at:at + 12] != SYNC:
        raise InputError("no sector sync at %d: not a 2352-byte data track" % at)
    mode = raw[at + 15]
    if mode == 1:
        return 2352, 16
    if mode == 2:
        return 2352, 24
    raise InputError("sector mode %d" % mode)


def _user_data(raw: bytes, size: int, off: int) -> bytes:
    if size == 2048:
        return raw
    return b"".join(raw[i + off:i + off + 2048] for i in range(0, len(raw) - size + 1, size))


def _cue_tracks(cue_path):
    """[(bin path, track number, mode, first byte)] for each data track of a cue sheet."""
    base, out, cur, track = os.path.dirname(cue_path), [], None, None
    with open(cue_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            w = line.strip().split()
            if not w:
                continue
            k = w[0].upper()
            if k == "FILE":
                cur = os.path.join(base, line.strip()[5:].rsplit(" ", 1)[0].strip().strip('"'))
            elif k == "TRACK":
                track = (int(w[1]), w[2].upper())
            elif k == "INDEX" and w[1] == "01" and track and track[1] != "AUDIO":
                m, s, fr = (int(x) for x in w[2].split(":"))
                out.append((cur, track[0], track[1], ((m * 60 + s) * 75 + fr)))
                track = None
    return out


def streams(path):
    """[(label, user data, sector size, first LBA in the file)]: each data track of an image as one user-data stream."""
    low = path.lower()
    if low.endswith(".cue"):
        out = []
        for bin_path, n, mode, lba in _cue_tracks(path):
            with open(bin_path, "rb") as f:
                raw = f.read()
            size = 2048 if mode.endswith("/2048") else 2352
            start = lba * size
            if size == 2048:
                out.append(("track %02d" % n, raw[start:], size, lba))
            else:
                _, off = _sector_layout(raw, start)
                out.append(("track %02d" % n, _user_data(raw[start:], size, off), size, lba))
        if not out:
            raise InputError("%s: no data track" % path)
        return out
    with open(path, "rb") as f:
        raw = f.read()
    if low.endswith(".iso") or raw[:12] != SYNC:
        if len(raw) % 2048:
            raise InputError("%s: neither 2352-byte sectors nor a whole number of 2048-byte ones" % path)
        return [("iso", raw, 2048, 0)]
    size, off = _sector_layout(raw)
    return [("bin", _user_data(raw, size, off), size, 0)]


# --- matching -------------------------------------------------------------------------------------------------------

def is_filler(b: bytes) -> bool:
    for p in range(1, FILLER_PERIOD + 1):
        if b[p:] == b[:-p]:
            return True
    return False


def index_refs(refs: dict) -> dict:
    """{window bytes: [(label, offset), ...]} over every offset of every reference, filler windows left out."""
    idx = {}
    for label, data in refs.items():
        for o in range(len(data) - WINDOW + 1):
            w = data[o:o + WINDOW]
            if not is_filler(w):
                idx.setdefault(w, []).append((label, o))
    return idx


def _extend(a: bytes, i: int, b: bytes, j: int):
    """(start in a, start in b, length) of the maximal equal run through a[i:i+WINDOW] == b[j:j+WINDOW]."""
    lo = 0
    while i - lo > 0 and j - lo > 0 and a[i - lo - 1] == b[j - lo - 1]:
        lo += 1
    hi, step = WINDOW, 256
    while step:
        if i + hi + step <= len(a) and j + hi + step <= len(b) and a[i + hi:i + hi + step] == b[j + hi:j + hi + step]:
            hi += step
        else:
            step //= 2
    return i - lo, j - lo, lo + hi


def find_runs(data: bytes, refs: dict, idx: dict, min_run: int = MIN_RUN) -> list:
    """Each maximal run of min_run bytes or more in data and a reference: [(data offset, label, ref offset, n)]."""
    if min_run < WINDOW + STRIDE - 1:
        raise ValueError("min_run %d is below WINDOW + STRIDE - 1" % min_run)
    seen, runs, get = {}, [], idx.get
    for p in range(0, len(data) - WINDOW + 1, STRIDE):
        hits = get(data[p:p + WINDOW])
        if not hits:
            continue
        for label, o in hits:
            key = (label, p - o)
            if seen.get(key, -1) > p:
                continue
            ds, rs, n = _extend(data, p, refs[label], o)
            seen[key] = ds + n
            if n >= min_run:
                runs.append((ds, label, rs, n))
    runs.sort()
    return runs


def _held(run: bytes, blob: bytes, suffix: bool) -> int:
    """The length of the longest prefix (or suffix) of run that blob holds."""
    lo, hi = 0, len(run)
    while lo < hi:
        m = (lo + hi + 1) // 2
        if (run[-m:] if suffix else run[:m]) in blob:
            lo = m
        else:
            hi = m - 1
    return lo


def classify(run: bytes, runtime: list) -> str:
    """filler: all one byte value but for fewer than WINDOW bytes; runtime: fewer than WINDOW bytes of it lie outside
    its longest prefix or suffix a --runtime blob holds (a routine plus chance-equal neighbours); else old."""
    if len(run) - max(run.count(b) for b in set(run)) < WINDOW:
        return "filler"
    for blob in runtime:
        if run in blob:
            return "runtime"
        if run[:WINDOW] in blob or run[-WINDOW:] in blob:
            if len(run) - max(_held(run, blob, False), _held(run, blob, True)) < WINDOW:
                return "runtime"
    return "old"


def _covered(runs) -> int:
    total, end = 0, -1
    for s, n in sorted(runs):
        if s + n > end:
            total += s + n - max(s, end)
            end = s + n
    return total


def iso_files(data: bytes) -> list:
    """[(start, end, path)] of every ISO 9660 file extent in a user-data stream, [] if it has no volume descriptor."""
    if data[16 * 2048 + 1:16 * 2048 + 6] != b"CD001":
        return []
    out, seen = [], set()

    def walk(lba, size, path):
        if lba in seen:
            return
        seen.add(lba)
        d = data[lba * 2048:lba * 2048 + size]
        i = 0
        while i < len(d):
            n = d[i]
            if n == 0:
                i = (i // 2048 + 1) * 2048
                continue
            r = d[i:i + n]
            (ext,), (sz,) = struct.unpack_from("<I", r, 2), struct.unpack_from("<I", r, 10)
            flags, name = r[25], r[33:33 + r[32]]
            if name not in (b"\0", b"\1"):
                full = path + "/" + name.decode("ascii", "replace").split(";")[0]
                if flags & 2:
                    walk(ext, sz, full)
                else:
                    out.append((ext * 2048, ext * 2048 + sz, full))
            i += n

    root = data[16 * 2048 + 156:16 * 2048 + 190]
    walk(struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "")
    return sorted(out)


def _file_at(files, off: int, n: int) -> str:
    hit = [p for s, e, p in files if s < off + n and off < e]
    return ",".join(hit) if hit else "-"


def outer(intervals) -> tuple:
    """(starts, ends) of the intervals no other one holds, in order: both lists rise."""
    out = []
    for a, b in sorted(set(intervals), key=lambda t: (t[0], -t[1])):
        if not out or b > out[-1][1]:
            out.append((a, b))
    return [a for a, _ in out], [b for _, b in out]


def inside(out, x: int, y: int) -> bool:
    """True when one interval of outer()'s holds [x, y)."""
    i = bisect.bisect_right(out[0], x) - 1
    return i >= 0 and y <= out[1][i]


def scan_image(path, refs: dict, idx: dict, runtime: list, min_run: int = MIN_RUN, source=None) -> dict:
    """{tracks, runs: [{track, offset, lba, at, ref, ref_offset, length, kind, file, in_source}], matched, added}.
    matched: bytes of "old" runs; added: of those, the bytes the source image (if given) does not also hold."""
    out = {"image": path, "source": source, "tracks": [], "runs": [], "matched": 0, "added": 0}
    have = {}
    if source:
        for label, data, _, _ in streams(source):
            for _, ref, rs, n in find_runs(data, refs, idx, min_run):
                have.setdefault(ref, []).append((rs, rs + n))
    have = {ref: outer(iv) for ref, iv in have.items()}
    for label, data, size, lba in streams(path):
        out["tracks"].append({"track": label, "user_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        files, old, added = iso_files(data), [], []
        for ds, ref, rs, n in find_runs(data, refs, idx, min_run):
            kind = classify(data[ds:ds + n], runtime)
            inherited = ref in have and inside(have[ref], rs, rs + n)
            out["runs"].append({"track": label, "offset": ds, "lba": lba + ds // 2048, "at": ds % 2048, "ref": ref,
                                "ref_offset": rs, "length": n, "kind": kind, "file": _file_at(files, ds, n),
                                "in_source": inherited if source else None})
            if kind == "old":
                old.append((ds, n))
                if not inherited:
                    added.append((ds, n))
        out["matched"] += _covered(old)
        out["added"] += _covered(added)
    return out


# --- BPS --------------------------------------------------------------------------------------------------------------

def _bps_num(p: bytes, at: int):
    n, shift = 0, 1
    while True:
        x = p[at]
        at += 1
        n += (x & 0x7f) * shift
        if x & 0x80:
            return n, at
        shift <<= 7
        n += shift


def bps_apply(source: bytes, patch: bytes) -> bytes:
    """The BPS format's own definition, checked against the patch's three CRC32s."""
    if patch[:4] != b"BPS1":
        raise InputError("not a BPS patch")
    if zlib.crc32(patch[:-4]) != struct.unpack("<I", patch[-4:])[0]:
        raise InputError("patch CRC mismatch")
    src_crc, tgt_crc = struct.unpack("<II", patch[-12:-4])
    at = 4
    src_size, at = _bps_num(patch, at)
    tgt_size, at = _bps_num(patch, at)
    meta, at = _bps_num(patch, at)
    at += meta
    if len(source) != src_size or zlib.crc32(source) != src_crc:
        raise InputError("the source is not this patch's (size or CRC)")
    out, end = bytearray(tgt_size), len(patch) - 12
    o = s_rel = t_rel = 0
    while at < end:
        d, at = _bps_num(patch, at)
        cmd, n = d & 3, (d >> 2) + 1
        if cmd == 0:
            out[o:o + n] = source[o:o + n]
        elif cmd == 1:
            out[o:o + n] = patch[at:at + n]
            at += n
        else:
            v, at = _bps_num(patch, at)
            v = -(v >> 1) if v & 1 else v >> 1
            if cmd == 2:
                s_rel += v
                out[o:o + n] = source[s_rel:s_rel + n]
                s_rel += n
            else:
                t_rel += v
                for k in range(0, n, max(1, o - t_rel)):
                    m = min(n - k, o - t_rel)
                    out[o + k:o + k + m] = out[t_rel + k:t_rel + k + m]
                t_rel += n
        o += n
    if o != tgt_size or zlib.crc32(out) != tgt_crc:
        raise InputError("the result is not this patch's target (size or CRC)")
    return bytes(out)


# --- command line ---------------------------------------------------------------------------------------------------

def failed(res) -> int:
    """The bytes that fail an image: every "old" run, or with a source only those the source does not also hold."""
    return res["added"] if res["source"] else res["matched"]


def report(res) -> list:
    head = "%s: %d B match the old boot files" % (res["image"], res["matched"])
    if res["source"]:
        head += ", %d B of them not in the source %s" % (res["added"], res["source"])
    lines = [head] + ["  %s %d B user data, sha256 %s" % (t["track"], t["user_bytes"], t["sha256"][:16])
                      for t in res["tracks"]]
    for r in res["runs"]:
        src = "" if r["in_source"] is None else ("  in source" if r["in_source"] else "  NOT in source")
        lines.append("  %-7s %s user+%d (LBA %d +%d) %d B = %s+%d  file %s%s" % (
            r["kind"], r["track"], r["offset"], r["lba"], r["at"], r["length"], r["ref"], r["ref_offset"], r["file"],
            src))
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--ref", action="append", required=True, help="an old boot file (labelled by its file name)")
    s.add_argument("--runtime", action="append", default=[], help="a toolchain library: runs inside it do not count")
    s.add_argument("--source", help="the image the scanned ones were built from: runs it also holds do not fail")
    s.add_argument("--min", type=int, default=MIN_RUN)
    s.add_argument("images", nargs="+")
    a = sub.add_parser("apply")
    a.add_argument("source")
    a.add_argument("patch")
    a.add_argument("out")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "apply":
            with open(args.source, "rb") as f, open(args.patch, "rb") as g:
                out = bps_apply(f.read(), g.read())
            with open(args.out, "wb") as f:
                f.write(out)
            print("%s: %d B, crc32 %08x" % (args.out, len(out), zlib.crc32(out)))
            return 0
        refs = {}
        for p in args.ref:
            with open(p, "rb") as f:
                refs[os.path.basename(p)] = f.read()
        for label, data in refs.items():
            print("ref %s: %d B sha256 %s" % (label, len(data), hashlib.sha256(data).hexdigest()[:16]))
        runtime = []
        for p in args.runtime:
            with open(p, "rb") as f:
                runtime.append(f.read())
        idx, bad = index_refs(refs), 0
        for img in args.images:
            res = scan_image(img, refs, idx, runtime, args.min, args.source)
            print("\n".join(report(res)))
            bad += failed(res) > 0
        print("%d of %d images fail" % (bad, len(args.images)))
        return 1 if bad else 0
    except (InputError, OSError, ValueError) as e:
        print("oldbytes: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
