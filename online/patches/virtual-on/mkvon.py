#!/usr/bin/env python3
"""Virtual-On's rig disc for now: the network game as the BIOS's own first file, the hook in the system IP."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from disclayout import Disc, parse_args, put32, put_hook, records, rewrite_file, symbols, u32  # noqa: E402

GAME_DIR, IP_BASE, HOOK_BASE = "VO", 0x06002000, 0x06003000
JUMP = bytes.fromhex("d001402b00090009")
JUMP2 = bytes.fromhex("d001402b0009")
VOX = 0x06010E00

a = parse_args(HERE / "build" / "hook.bin", "SBVON", "rig")
disc = Disc(a.cue)
hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
rec, vox = disc.file("VOX.BIN", GAME_DIR)
for addr, name in ((0x06012392, "_hook_config"),):
    j = JUMP if addr % 4 == 0 else JUMP2
    vox[addr - VOX:addr - VOX + len(j)] = j
    put32(vox, addr - VOX + len(j), sym[name])
rewrite_file(disc.t1, rec, vox)
ip = disc.file("VOXIP.BIN")[1]
ip += bytes(0x2000 - len(ip))
put_hook(ip, HOOK_BASE - IP_BASE, hook)
assert u32(ip, 0xEA8) == 0x06007600
put32(ip, 0xEA8, sym["_hook_boot"])
put32(ip, 0xE0, 0x2000)
fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
ip[0x1DFC:0x1DFE] = fid.to_bytes(2, "big")
disc.write_ip(ip)
disc.set_extent(disc.record("0"), *disc.record("0.BIN", GAME_DIR)[2:4])
print(disc.write(a.outdir, a.name), fid)
