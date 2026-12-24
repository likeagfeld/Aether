#!/usr/bin/env python3
"""Keriotosse for the rig, no switchboard: the retail disc with KERIIP.BIN as the system IP (the BIOS loads /0, then its
AIP enters hook_boot) and the hook file after the last retail file. twocon.py / lsharness.py play it (--bdir: the same
HARNESS=1 build).

  /usr/bin/python3 kerplain.py RETAIL.cue OUTDIR [--hook patches/keriotosse/build-harness/hook.bin]      -> OUTDIR/LSH.cue"""

import argparse
import shutil
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "patches" / "keriotosse"))
import mkker4 as mk  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE.parent / "patches" / "keriotosse" / "build-harness" / "hook.bin"))
    a = ap.parse_args()
    cue, out = Path(a.cue).resolve(), Path(a.outdir)
    names = mk.parse_cue(cue)
    t1 = mk.Track(cue.parent / names[0])
    sym = mk.symbols(Path(a.hook).with_suffix(".sym"))
    tail, text2 = mk.split_hook(Path(a.hook).read_bytes(), sym)
    hf = mk.hook_file(tail, sym)
    last = max(r[2] + max(1, -(-r[3] // mk.USER)) for r in mk.records(t1, *mk._root(t1)) if r[1] not in (".", ".."))
    ip = b"".join(t1.user(n) for n in range(16))
    kip = bytearray(mk.keri_ip(ip, text2, sym, last, len(hf), zlib.crc32(hf)))
    kip[0xE0:0xE4] = mk.IP_FILE.to_bytes(4, "big")              # the BIOS loads all of it
    data = bytearray(t1.data)
    for lba, blob in ((0, bytes(kip)), (last, hf)):
        for k in range(-(-len(blob) // mk.USER)):
            n = lba + k
            assert lba == 0 or not any(t1.user(n))              # the empty postgap
            user = blob[k * mk.USER:(k + 1) * mk.USER].ljust(mk.USER, b"\0")
            data[n * mk.SECTOR:(n + 1) * mk.SECTOR] = mk.mode1_sector(n, user)
    out.mkdir(parents=True, exist_ok=True)
    (out / "LSH (Track 01).bin").write_bytes(data)
    for n in names[1:]:
        if not (out / n).exists():
            shutil.copy(str(cue.parent / n), str(out / n))
    (out / "LSH.cue").write_text(cue.read_text().replace(names[0], "LSH (Track 01).bin"))
    print("hook file %d bytes at lba %d" % (len(hf), last))


if __name__ == "__main__":
    main()
