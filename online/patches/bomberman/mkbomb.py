#!/usr/bin/env python3
"""Build Saturn Bomberman's online disc from the retail disc, Saturn Bomberman (USA) MK-81070 V1.003 as Redump has it.

  mkbomb.py SRC.cue OUTDIR [--hook build/hook.bin] [--name BM8] [--loader build/loader.bin]

No retail file is written and none moves: 0KRNL.BIN, Hudson's network library XBAND/H2HLIBUS.BIN, FLD_KNL.BIN, the
retail front end and every other file stay byte for byte at their retail LBAs, unreferenced where they are old network
files (nothing loads the library or boots the old launcher). New files go after the last retail file, with a fresh
postgap, in a new root (the PVD names it; the retail root's sector stays as it was):

  0            our loader (sb/build/loader.bin), the root's first file (the IP's first read, now 0x00280000); the
               retail root's other records follow in their order (no file id moves), then ours
  OLDBOOT/0    the retail launcher `0` (the NetLink front end), its record only: its extent is the retail one
  AETHER/SB.BIN an empty slot for the switchboard (mkdisc.py --own-boot --keep-retail fills it)
  AETHER.DSC   the description: game BOMSS, IP BOMBIP.BIN, no library, our launcher
  HOOK.BIN     the hook image (.text and .data of build/hook.bin, to _image_end), read to its home by hook_boot
  BOMBIP.BIN   SAMPLEIP.BIN with hook_boot (.text2) in its tail, the IP's last jump (literal IP+0xEA8) on hook_boot and
               HOOK.BIN's LBA, size and CRC-32 in .text2's last 12 bytes (bomb_hookfile)

hook_boot reads HOOK.BIN, puts 0KRNL.BIN's words in RAM (bomb_sites.h bomb_boot: the per-get and input-step literals,
the save names, and the 26 literals that name the library's table slots, which name the hook's bomb_lib instead) and
enters the kernel. Every changed sector gets fresh EDC/ECC; the audio tracks are linked or copied. Never writes to SRC.
"""

import argparse
import hashlib
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
sys.path.insert(0, str(HERE.parent / "guardian-heroes"))
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import mkdisc  # noqa: E402
from mkdisc import SECTOR, USER, Track, find, link_or_copy, mode1_sector, parse_cue, records  # noqa: E402

RETAIL_MD5 = "b0911243c1b96bdab6ecb5a641e81b4b"     # Redump Saturn Bomberman (USA) (1S), Track 01
KRNL_MD5 = "1838edbb4add33a42f379a8f5e23e1ff"       # BOMSS/0KRNL.BIN
IP_MD5 = None                                       # SAMPLEIP.BIN: checked by its first read and last jump below
KRNL_BASE = 0x06006000
IP_BASE = 0x06002000
IP_FIRST_READ = 0xF0
IP_JUMP_LIT = 0xEA8                                 # SAMPLEIP.BIN's last jump: mov.l @(lit),r3; jmp @r3 (0x06002EA0)
SYS_JUMP_LIT = 0xE28                                # the system IP's own code: `jmp` through this literal
LOADER_ADDR = 0x00280000
GAME_DIR, IP_NAME, NEW_IP, HOOK_NAME, OLD_DIR = "BOMSS", "SAMPLEIP.BIN", "BOMBIP.BIN", "HOOK.BIN", "OLDBOOT"
POSTGAP = 150


def symbols(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        w = line.split()
        if len(w) == 3:
            out[w[2]] = int(w[0], 16)
    return out


def rewrite_file(t1, rec, data):
    """Write data over a file's extent (must fit its sectors) and set its directory size (the other patch steps')."""
    _, _, lba, size, _, rsec, roff = rec
    if len(data) > -(-size // USER) * USER:
        raise SystemExit("%s: %d bytes do not fit the extent" % (rec[1], len(data)))
    padded = data + b"\x00" * (-len(data) % USER)
    for k in range(len(padded) // USER):
        t1.write_user(lba + k, padded[k * USER:(k + 1) * USER])
    sec = bytearray(t1.user(rsec))
    sec[roff + 10:roff + 18] = struct.pack("<I", len(data)) + struct.pack(">I", len(data))
    t1.write_user(rsec, bytes(sec))


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def check_source(md5):
    """Only the vanilla Redump Track 01: never a modified or classic build."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Saturn Bomberman (USA)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def split_hook(hook, sym):
    """build/hook.bin (hook.mk TEXT2) -> (HOOK.BIN: .text+.data padded to _image_end, .text2)."""
    n2 = sym["_text2_end"] - sym["_text2"]
    tail = hook[:len(hook) - n2]
    n = sym["_image_end"] - sym["_hook_start"]
    if n2 <= 0 or len(tail) > n or len(hook) <= n2:
        raise SystemExit("hook.bin does not match its hook.sym (.text2 %d bytes, image %d)" % (n2, n))
    return tail + bytes(n - len(tail)), hook[len(hook) - n2:]


def bomb_ip(ip, text2, sym, hook_lba, hook_size, hook_crc):
    """BOMBIP.BIN: SAMPLEIP.BIN, hook_boot (.text2) at its link address after it, the last jump on hook_boot and
    bomb_hookfile (.text2's last 12 bytes) naming HOOK.BIN."""
    if u32(ip, IP_FIRST_READ) != KRNL_BASE or u32(ip, IP_JUMP_LIT) != KRNL_BASE:
        raise SystemExit("SAMPLEIP.BIN's first read / last jump are not the retail ones (%08X)" % KRNL_BASE)
    lits = [o for o in range(0x100, len(ip) - 3, 2) if u32(ip, o) == KRNL_BASE]
    if lits != [IP_JUMP_LIT]:
        raise SystemExit("SAMPLEIP.BIN names %08X at %s, not at %X alone" % (KRNL_BASE, [hex(x) for x in lits],
                                                                             IP_JUMP_LIT))
    t2 = sym["_text2"]
    if t2 < IP_BASE + len(ip) or not t2 <= sym["_hook_boot"] < sym["_text2_end"] or len(text2) != sym["_text2_end"] - t2:
        raise SystemExit("hook .text2 is not linked after SAMPLEIP.BIN (%08X)" % (IP_BASE + len(ip)))
    d = sym["_bomb_hookfile"] - t2
    if sym["_bomb_hookfile"] + 12 != sym["_text2_end"] or any(text2[d:]):
        raise SystemExit("bomb_hookfile is not .text2's last 12 bytes, zero in the build")
    k = bytearray(ip) + bytes(t2 - IP_BASE - len(ip)) + bytearray(text2)
    struct.pack_into(">III", k, t2 - IP_BASE + d, hook_lba, hook_size, hook_crc)
    struct.pack_into(">I", k, IP_JUMP_LIT, sym["_hook_boot"])
    return bytes(k)


def main():
    from mkgh import dir_record, iso_key     # mkgh imports this module's symbols and rewrite_file
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"))
    ap.add_argument("--name", default="BM8")
    front.args(ap)                  # --loader: ours; mkdisc.py --own-boot --keep-retail then fills AETHER/SB.BIN
    a = ap.parse_args()

    src_cue = Path(a.cue).resolve()
    files = parse_cue(src_cue)
    t1 = Track(src_cue.parent / files[0])
    check_source(hashlib.md5(t1.data).hexdigest())
    root = mkdisc.root_of(t1)
    recs = [r for r in records(t1, *root) if r[1] not in (".", "..")]
    names = {r[1]: r for r in recs}
    if recs[0][1] != "0" or recs[0][4]:
        raise SystemExit("the retail root's first file is not 0")
    for n in (OLD_DIR, "AETHER", mkdisc.DESC_NAME, NEW_IP, HOOK_NAME):
        if n in names:
            raise SystemExit("the retail root already has %s" % n)
    bom = names[GAME_DIR]
    krec = find(t1, bom[2], bom[3], "0KRNL.BIN")
    if hashlib.md5(t1.extent(*krec[2:4])).hexdigest() != KRNL_MD5:
        raise SystemExit("0KRNL.BIN is not the MK-81070 V1.003 one this port was written for")
    if next(r for r in records(t1, bom[2], bom[3]) if r[1] not in (".", ".."))[1] != "0KRNL.BIN":
        raise SystemExit("0KRNL.BIN is not BOMSS's first file: the launcher loads the game directory's first file")
    ip = t1.extent(*names[IP_NAME][2:4])
    o = root[0] * SECTOR
    if mode1_sector(root[0], t1.user(root[0])) != bytes(t1.data[o:o + SECTOR]):
        raise SystemExit("EDC/ECC rebuild does not reproduce the original sector; refusing")

    hook = Path(a.hook).read_bytes()
    sym = symbols(Path(a.hook).with_suffix(".sym"))
    hf, text2 = split_hook(hook, sym)
    blobs = front.blobs(a)
    desc, _, _ = mkdisc.disc_desc(t1, root)
    dsc = mkdisc.desc_text(dict(desc, info=None, ip=NEW_IP, lib=None, launcher=None))
    date = bytes(t1.user(root[0])[18:25])

    # New sectors after the last retail file, in the old postgap's place; a fresh postgap after them.
    every = mkdisc.iso_extents(t1.data)[0]
    last = max(lb + max(1, -(-sz // USER)) for lb, sz in every.values())
    old_end = len(t1.data) // SECTOR
    if any(any(t1.user(n)) for n in range(last, old_end)):
        raise SystemExit("sectors after the last file are not empty")
    nxt = [last]
    content = {}

    def put(data):
        lba = nxt[0]
        nxt[0] += max(1, -(-len(data) // USER))
        content[lba] = data
        return lba

    root_new, old_dir, sb_dir = put(bytes(USER)), put(bytes(USER)), put(bytes(USER))
    hook_lba = put(hf)
    bip = bomb_ip(ip, text2, sym, hook_lba, len(hf), zlib.crc32(hf))
    where = {"0": (put(blobs["LOADER.BIN"]), len(blobs["LOADER.BIN"])), mkdisc.DESC_NAME: (put(dsc), len(dsc)),
             NEW_IP: (put(bip), len(bip)), HOOK_NAME: (hook_lba, len(hf))}
    sb_lba = put(blobs["XBAND.BIN"])

    def pack(self_lba, parent_lba, raws):
        out = bytearray()
        for r in [dir_record("\x00", self_lba, USER, True, date), dir_record("\x01", parent_lba, USER, True, date)] + raws:
            if len(out) % USER + len(r) > USER:
                out += bytes(-len(out) % USER)
            out += r
        if len(out) > USER:
            raise SystemExit("a directory needs %d bytes, has %d" % (len(out), USER))
        return bytes(out) + bytes(USER - len(out))

    # The retail root's records in their order, so no file id moves (BOMSS stays record 3, the boot directory), `0`
    # ours in place; our new records appended after them, as mkdisc.py appends COVER.BIN.
    raw0 = next(raw for r, raw in mkdisc.raw_records(t1, *root) if r[1] == "0")
    kept = [dir_record("0", where["0"][0], where["0"][1], False, date) if r[1] == "0" else raw
            for r, raw in mkdisc.raw_records(t1, *root) if r[1] not in (".", "..")]
    ours = ([dir_record("AETHER", sb_dir, USER, True, date)] +
            [dir_record(n, *where[n], False, date) for n in sorted((mkdisc.DESC_NAME, NEW_IP, HOOK_NAME), key=iso_key)] +
            [dir_record(OLD_DIR, old_dir, USER, True, date)])
    content[root_new] = pack(root_new, root_new, kept + ours)
    content[old_dir] = pack(old_dir, root_new, [raw0])
    content[sb_dir] = pack(sb_dir, root_new, [dir_record(mkdisc.IMAGE, sb_lba, len(blobs["XBAND.BIN"]), False, date)])
    # `..` of the retail root's subdirectories names the retail root: they stay as they were (no retail sector moves)

    end = nxt[0]
    t1.data = bytearray(t1.data[:last * SECTOR]) + bytearray((end + POSTGAP - last) * SECTOR)
    for lba, blob in content.items():
        padded = blob + bytes(-len(blob) % USER)
        for k in range(len(padded) // USER):
            t1.write_user(lba + k, padded[k * USER:(k + 1) * USER])
    for n in range(end, end + POSTGAP):
        t1.write_user(n, bytes(USER))
    sysip = bytearray(t1.user(0) + t1.user(1))
    if u32(sysip, IP_FIRST_READ) != 0x06010000 or u32(sysip, SYS_JUMP_LIT) != 0x06010000:
        raise SystemExit("the system IP's first read / jump are not the retail launcher's 06010000")
    for off in (IP_FIRST_READ, SYS_JUMP_LIT):
        struct.pack_into(">I", sysip, off, LOADER_ADDR)
    t1.write_user(0, bytes(sysip[:USER]))
    t1.write_user(1, bytes(sysip[USER:]))
    pvd = bytearray(t1.user(16))
    pvd[156:156 + 34] = dir_record("\x00", root_new, USER, True, date)
    space = struct.unpack("<I", pvd[80:84])[0] + (end + POSTGAP - old_end)
    pvd[80:88] = struct.pack("<I", space) + struct.pack(">I", space)
    t1.write_user(16, bytes(pvd))
    mkdisc.path_tables(t1)

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    t1_name = "%s (Track 01).bin" % a.name
    (out / t1_name).write_bytes(t1.data)
    for f in files[1:]:
        if not (out / f).exists():
            link_or_copy(src_cue.parent / f, out / f)
    with open(str(out / ("%s.cue" % a.name)), "w", newline="\n") as f:
        f.write(src_cue.read_text().replace('"%s"' % files[0], '"%s"' % t1_name, 1))
    front.finish(a, out / t1_name, keep=True)

    check = Track(out / t1_name)
    croot = mkdisc.root_of(check)
    first = next(r for r in records(check, *croot) if r[1] not in (".", ".."))
    assert first[1] == "0" and check.extent(*first[2:4]) == blobs["LOADER.BIN"], "verify failed (loader first)"
    assert check.extent(*find(check, *croot, HOOK_NAME)[2:4]) == hf, "verify failed (HOOK.BIN)"
    assert check.extent(*find(check, *croot, NEW_IP)[2:4]) == bip, "verify failed (BOMBIP.BIN)"
    src = Track(src_cue.parent / files[0])
    for p, (lb, sz) in mkdisc.iso_extents(src.data)[0].items():
        assert check.extent(lb, sz) == src.extent(lb, sz), "verify failed (retail %s changed)" % p
    print("HOOK.BIN     hook image %d bytes at %08X, lba %d, crc32 %08X" % (len(hf), sym["_hook_start"], hook_lba,
                                                                         zlib.crc32(hf)))
    print("BOMBIP.BIN   SAMPLEIP.BIN + hook_boot %d bytes at %08X; its last jump %08X -> %08X" % (
        len(text2), sym["_text2"], KRNL_BASE, sym["_hook_boot"]))
    print("0            our loader (%d bytes); OLDBOOT/0 the retail launcher, unreferenced" % len(blobs["LOADER.BIN"]))
    print("retail       every file unchanged at its retail LBA (%d files)" % len(mkdisc.iso_extents(src.data)[0]))
    print("wrote        %s" % (out / ("%s.cue" % a.name)))
    print("track01      md5 %s" % hashlib.md5(check.data).hexdigest())


if __name__ == "__main__":
    main()
