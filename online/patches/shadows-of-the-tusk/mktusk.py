#!/usr/bin/env python3
"""Build Shadows of the Tusk (Japan) as an online disc with the lockstep hook (2 players).

  mktusk.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBTUSK] [--plain]

The game is a folder of the retail disc, TUSK/ with three folders of its own, beside its network library, front end and
launcher. The online disc names TUSK/ alone, as the game directory: the rest is in no directory any more, and nothing
loads it. 0.BIN, which stays in memory and loads the others, and five of the six programs it loads are changed in place
(LITS, OVERLAYS); a session never sees the sixth, the title. The save has a name of its own (SAVE_NAME). TUSKIP.BIN
grows to 0x2000 bytes with the hook in its tail and its last jump through hook_boot. --plain: 0.BIN as the BIOS's own
first file, the IP with the hook as the system IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "16b7f7e39f8fabbbeadbf714b2d72945"
ENTRY, OVERLAY_BASE, IP_BASE = 0x06006000, 0x06020000, 0x06002000
HOOK_BASE, MAILBOX = 0x06003000, 0x06003FF8
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "TUSK", "TUSKINFO", "0.BIN", "TUSKIP.BIN"
GAME_VBLANK = 0x0602B3A8                        # ED.BIN, SL.BIN: the vblank code that also calls the library
GAME_ID, TITLE = 0x00545553, "SHADOWS OF THE TUSK"
RETAIL_SAVE, SAVE_NAME = b"TUSK_BACKUP", b"TUSK_ONLINE"
SAVE_NAMES = {"ED.BIN": 0x0604976C, "SL.BIN": 0x060514C8}
# ED.BIN makes a new player here, and further down one with 99 of all 40 characters, for whoever knows the game's own cheat:
# `mov.l; jsr` of its first condition become `bra 06049EBC; mov #0,r2`, so everybody is one. The cheat's story is done (8
# stages), and could only be played from its last stage: 0 instead, and Ante, which asks for the 8 in its menu, does not.
ALL_OPEN = ((0x06049E1A - 0x06020000, bytes.fromhex("d05c400b"), bytes.fromhex("a04fe200")),
            (0x06049EEC - 0x06020000, bytes.fromhex("e108"), bytes.fromhex("e100")),
            (0x0604A0E2 - 0x06020000, bytes.fromhex("8b00"), bytes.fromhex("0009")))
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT, SYS_FIRST, SYS_JUMP_LIT = 0x2000, 0xE0, 0xE28, 0x00280000, 0xE28
LITS = (                                        # 0.BIN: (literal, its stock value, hook symbol)
    (0x0600682C, 0x06006B20, "_hook_mode"), (0x06006620, 0x06006BD4, "_hook_pads_load"),
)
BUP = ((0x06020CA0, 0x06000358, "_hook_bup_init_ptr"),) + tuple((a, 0x06000354, "_hook_bup_tbl") for a in (
    0x06020C04, 0x06020D5C, 0x06020DA4, 0x06020DE8, 0x06020E14, 0x06020FA4, 0x06020FF8, 0x06021040))


def sgl(pads, smpc, loaded):
    """The menus and the duel: the vblank code, the pad code's call, SGL's Smpc_Peripheral and its two counts."""
    return ((0x06021E1C, 0x06021DF4, "game_vblank"), (0x060232E4, 0x060212C0, pads), (0x060213B8, smpc, "_hook_table"),
            (0x060212B8, smpc + 6, "_hook_port1"), (0x060213AC, smpc + 6, "_hook_port1"),
            (0x060212BC, smpc + 7, "_hook_port2"), (0x060213B4, smpc + 7, "_hook_port2")) + BUP + tuple(
                (a, 0x06021A00, "_hook_loaded") for a in loaded)


def scenes(vblank, read, conv, wait):
    """The programs without SGL: (literal, stock value) of the vblank's calls and of the two pad library calls, and
    (stock value, literals) of the wait for a picture."""
    one = (("vblank", vblank), ("read", read), ("conv", conv))
    return tuple((v[0], v[1], "_hook_" + n) for n, v in one) + tuple((a, wait[0], "_hook_wait") for a in wait[1])


LOADED_ED = (
    0x0603CE24, 0x060436C4, 0x06043744, 0x060437E8, 0x0604C79C, 0x0604C80C, 0x0604C878, 0x0604C8F0, 0x0604CC90,
    0x0604CEE4)
LOADED_SL = (
    0x06045E00, 0x0604C6A0, 0x0604C720, 0x0604C7C4, 0x0605296C, 0x060536D4, 0x06053744, 0x060537F8, 0x06053890,
    0x06058B40)
WAITS_ALL = (
    0x06020060, 0x06020274, 0x060202D4, 0x06021A20, 0x06022208, 0x060222FC, 0x06022450, 0x0602286C, 0x06022A64,
    0x06022BB0, 0x06022C80, 0x06023A1C, 0x06023C50, 0x06023D84, 0x06024124, 0x060246C0, 0x06024A4C, 0x06025234,
    0x060252E8, 0x06025468, 0x060255B4, 0x06025750, 0x060259F0, 0x06025B84, 0x06025DB0, 0x06025ECC, 0x060260E8,
    0x060262FC, 0x060265C4, 0x060267A0, 0x06026924, 0x06026AB8, 0x06026CD0, 0x06026DEC, 0x06026FCC, 0x060270E8,
    0x060272C8, 0x060273E4, 0x060275D4, 0x060277A4, 0x06027D70, 0x06027ED8, 0x060280D4, 0x060281F0, 0x060283D0,
    0x060284EC, 0x060286CC, 0x060287E8, 0x060289C8, 0x06028AE4, 0x06028CCC, 0x06028EA0, 0x06028FE8, 0x06029158,
    0x06029610, 0x06029780, 0x06029870, 0x060299E0, 0x06029ACC, 0x06029C08, 0x0602A4E4, 0x0602A724, 0x0602A83C,
    0x0602A938, 0x0602AA70, 0x0602ACA4, 0x0602AED4, 0x0602AF5C, 0x0602B118, 0x0602B15C)
WAITS_PROFILE = (
    0x060201E4, 0x060203E8, 0x06020448, 0x06022478, 0x06022658, 0x060229A8, 0x06022DA4, 0x060233F8, 0x06023D38,
    0x060240BC, 0x06024460, 0x06024C80, 0x060253E0, 0x060255F4, 0x06025B94, 0x06025EC4, 0x06025FC8, 0x06026280)
WAITS_SUMMON = (
    0x06020060, 0x060202C8, 0x0602038C, 0x06021D04, 0x06022038, 0x06022298, 0x0602250C, 0x06022678, 0x060227A4,
    0x0602297C, 0x060229FC, 0x06022BAC, 0x0602338C)
OVERLAYS = {                                    # the programs: the same
    "ED.BIN": sgl("_hook_pads_ed", 0x06062D5C, LOADED_ED) + ((0x06049B08, 0x06000354, "_hook_bup_tbl"),),
    "SL.BIN": sgl("_hook_pads_sl", 0x06069C3C, LOADED_SL),
    "ALL.BIN": scenes((0x06020330, 0x060217BC), (0x0602449C, 0x0602FD18),
                      (0x060244B0, 0x060300D0), (0x06030958, WAITS_ALL)),
    "PROFILE.BIN": scenes((0x060204A4, 0x06021C00), (0x06021E28, 0x0602A8CC),
                          (0x06021E3C, 0x0602AC84), (0x0602B50C, WAITS_PROFILE)),
    "SYOUKANN.BIN": scenes((0x060203E8, 0x06021444), (0x0602166C, 0x06027C14),
                           (0x06021680, 0x06027FCC), (0x06028854, WAITS_SUMMON)),
}


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBTUSK", "the main program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    sym["game_vblank"] = GAME_VBLANK
    rec, exe = disc.file(GAME_FILE, GAME_DIR)
    patch_lits(exe, ENTRY, LITS, sym)
    rewrite_file(disc.t1, rec, exe)
    for name, lits in OVERLAYS.items():
        rec, prg = disc.file(name, GAME_DIR)
        patch_lits(prg, OVERLAY_BASE, lits, sym)
        if name in SAVE_NAMES:
            onlinesave.rename(prg, SAVE_NAMES[name] - OVERLAY_BASE, RETAIL_SAVE, SAVE_NAME)
        if name == "ED.BIN":
            onlinesave.poke(prg, ALL_OPEN)
        rewrite_file(disc.t1, rec, prg)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != ENTRY or u32(ip, IP_FIRST_READ) != ENTRY:
        raise SystemExit("%s's first read or jump is not where this patch was written for" % IP_FILE)
    ip += bytes(IP_SIZE - len(ip))
    ip[0x20:0x60] = disc.ip(USER)[0x20:0x60]    # the disc's product, date, areas and pads
    put_hook(ip, HOOK_BASE - IP_BASE, hook)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
        ip[0x1FF4:0x1FF6] = fid.to_bytes(2, "big")
        ip[0x40:0x50] = b"U".ljust(16)          # this IP has room for one area alone: the rig's console's
        ip[0xE04:0xE20] = b"For USA and CANADA.".ljust(28)
        disc.write_ip(ip)
        disc.set_extent(disc.record("0.BIN"), *disc.record(GAME_FILE, GAME_DIR)[2:4])
        cue = disc.write(a.outdir, a.name)
    else:
        sysip = disc.ip(2 * USER)
        if u32(sysip, IP_FIRST_READ) != SYS_FIRST or u32(sysip, SYS_JUMP_LIT) != SYS_FIRST:
            raise SystemExit("the system IP's first read / jump are not the retail launcher's %08X" % SYS_FIRST)
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, SYS_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        disc.cut()
        blobs = front.blobs(a)
        disc.root = disc.dir(GAME_DIR)          # the only retail folder the online layout keeps
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        if sorted(check.names()) != sorted(["0", "AETHER", "AETHER.DSC", GAME_DIR, IP_FILE]):
            raise SystemExit("the root names more than the game and ours: %s" % check.names())
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (TUSK/0.BIN)"
    print("TUSKIP.BIN  hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(hook), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print_lits("TUSK/0.BIN", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
