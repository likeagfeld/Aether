"""The menu's autoboot.iso as a disc for a console with no Satiator (MiSTer, an emulator): AETHER.bin of raw 2,352-byte
sectors and its AETHER.cue, for the helper's online folder. From tools/: python -m omsat.rawdisc ISO OUTDIR"""
from __future__ import annotations

import sys
from pathlib import Path

from .mode1 import USER, mode1_sector


def write(iso: Path, out: Path) -> Path:
    data = iso.read_bytes()
    if len(data) % USER or data[:16] != b"SEGA SEGASATURN ":
        raise SystemExit(f"{iso}: not a Saturn disc image of 2,048-byte sectors")
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "AETHER.bin", "wb") as f:
        for i in range(len(data) // USER):
            f.write(mode1_sector(i, data[i * USER:(i + 1) * USER]))
    cue = out / "AETHER.cue"
    cue.write_text('FILE "AETHER.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
    return cue


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(write(Path(sys.argv[1]), Path(sys.argv[2])))
