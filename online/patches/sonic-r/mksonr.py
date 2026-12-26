#!/usr/bin/env python3
"""Build Sonic R (USA, Brazil) as an online disc with the lockstep hook (2 players).

  mksonr.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBSONR] [--plain]

0.BIN, the whole game, is changed in place (LITS, the end of its loops) and grows by the hook's .text2 and .tail, which
hook_boot copies into place. The game's IP grows to 0x2000 bytes with the rest of the hook in its tail and its last jump through
hook_boot: SONRIP.BIN on the online disc, whose root lists the retail files too, as the game finds its folders there. The
save has a name of its own (SAVE_NAME). --plain: the stock layout, the hook in the system IP (rig probes). Never writes
to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, symbols, u32)

T1_MD5 = "8874c43a33afb9e6799b531a387c02f2"
EXE_BASE, EXE_END, IP_BASE, HOOK_BASE = 0x06004000, 0x0603C898, 0x06002000, 0x06003480
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "0.BIN", "SONICR", "SONRINFO", "SONRIP.BIN"
GAME_ID, TITLE = 0x00534E52, "SONIC R"
RETAIL_SAVE, SAVE_NAME, SAVE_NAME_AT = b"SONICR___01", b"SONIC_R__ON", 0x0603B9C4
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT = 0x2000, 0xE0, 0xFE0
LOOP, LOOP_STOCK = 0x060184E4, bytes.fromhex("2fe64f22")
JUMP = bytes.fromhex("d001402b00090009")        # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
# "Is the race for two?", asked by what draws and by what sets a race's screen up; the race's rules keep the game's own answer
VIEW = (0x06004C4C, 0x06005858, 0x06005DDC, 0x06005E0C, 0x06008AF8, 0x060094B8, 0x06018F50, 0x060191E0, 0x060196F8,
        0x0601EC70, 0x0601F1C4, 0x060212B4, 0x06023598, 0x06023A6C, 0x06023D34, 0x06023ECC, 0x06024068, 0x06024204,
        0x060243D0, 0x06025CB4, 0x060275C0, 0x060276EC)
BACK = 0x06020DAC
LITS = tuple((a, 0x0601E728, "_hook_pads") for a in (0x0601ED5C, 0x0601EE40, 0x0601EE80, 0x0601EEC0)) + tuple(
    (a, 0x06000354, "_hook_bup_tbl") for a in (0x060363BC, 0x06036464)) + (
    (0x06036180, 0x06000358, "_hook_bup_init_ptr"), (0x06018330, 0x06018AFC, "_hook_draw"),
    (BACK, 0x0602BEE0, "_hook_back"), (0x06020D80, 0x0602139C, "_hook_lines"), (0x060275A8, 0x0600C98E, "_hook_turn"),
    (0x060276D8, 0x0600C98E, "_hook_turn"), (0x060276DC, 0x0600C98C, "_hook_tilt"), (0x06027BF8, 0x060281F4, "_hook_counts"),
    (0x06027C18, 0x06008C28, "_hook_place"), (0x0601EC74, 0x060279F8, "_hook_shown"),
    (0x06022388, 0x06028974, "_hook_label"), (0x06017C18, 0x06021B9C, "_hook_fresh"),
    (0x0603657C, 0x06021D48, "_hook_erase"),
    # the Grand Prix of people
    (0x06020190, 0x0600BCF0, "_hook_me"), (0x060229DC, 0x0600BCF0, "_hook_me"), (0x060224A0, 0x0600BCE8, "_hook_me"),
    (0x06024D00, 0x0600BCF0, "_hook_me"), (0x0601830C, 0x0600BCE8, "_hook_ender"), (0x060184A8, 0x0600BD6C, "_hook_thru"),
    (0x06020184, 0x0600CC28, "_hook_lean"), (0x0601FA24, 0x06033798, "_hook_where"), (0x0601FA28, 0x06035274, "_hook_fast"),
    (0x0601F664, 0x0602D5B8, "_hook_first"), (0x060201A4, 0x0601F838, "_hook_rest"), (0x06020134, 0x0602A7F0, "_hook_dust"),
    (0x06017C74, 0x06024A8C, "_hook_race"), (0x06018070, 0x060221F0, "_hook_finish"), (0x0601806C, 0x06022C94, "_hook_duel"),
    (0x0601818C, 0x0601C93C, "_hook_results"), (0x0601CBD0, 0x0601C434, "_hook_table"),
    (0x0601D1E0, 0x0602B400, "_hook_page"), (0x0601AD08, 0x06019FAC, "_hook_cursor")) + tuple((a, 0x0600B174, "_hook_two") for a in VIEW)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBSONR", "0.BIN first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA, Brazil one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    n = sym["_hook_end"] - HOOK_BASE
    tail, more = hook[:n], hook[n:]
    rec, exe = disc.file(GAME_FILE)
    if len(exe) != EXE_END - EXE_BASE or len(more) != sym["_more_end"] - sym["_more"] + \
            sym["_text2_end"] - sym["_text2"] + \
            sym["_tail_end"] - sym["_tail"]:
        raise SystemExit("0.BIN or the hook is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    at = LOOP - EXE_BASE
    if exe[at:at + 4] != LOOP_STOCK:
        raise SystemExit("%08X is not the stock code" % LOOP)
    exe[at:at + 12] = JUMP + sym["_hook_loop"].to_bytes(4, "big")
    exe += more
    onlinesave.rename(exe, SAVE_NAME_AT - EXE_BASE, RETAIL_SAVE, SAVE_NAME)
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip)
    put_hook(ip, HOOK_BASE - IP_BASE, tail)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    stock = disc.names()
    disc.cut()
    disc.set_extent(rec, disc.append(exe), len(exe))
    if a.plain:
        disc.write_ip(ip)
        disc.close()
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, stock: ["0"] + ours + stock)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        assert check.names()[-len(stock):] == stock and check.file(GAME_FILE)[1] == exe, "verify failed (the root)"
    print_lits("0.BIN", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
