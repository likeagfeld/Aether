"""Pseudo Saturn Kai's cheat bootstrap and in-RAM handler (menu/launcher/kai/*.s), their assembled bytes
run on the SH-2 model (tools/omsat/sh2kai.py) from the trapa a master code plants: the handler's semantics against
simulated memory, the bootstrap's register save/restore, the displaced instruction and the return. sbuild.check_chkai
requires the linked LAUNCHER.BIN copies to equal these bytes, and reruns run_trap on them."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from omsat import sh2kai as k  # noqa: E402

PLACE, MASTER = 0x06002580, 0x06000914
OR_R4_R2 = 0x224B                                      # the BIOS dispatcher's instruction at 0x06000914 (plan M1)


def ram(*addrs):
    return {a: 0 for a in addrs}


def test_bytes_are_kais():
    assert len(k.KAI_BOOT) == 40 and len(k.KAI_HDLR) == 96
    assert k.KAI_BOOT[0x20:0x24] == bytes.fromhex("00090009")      # the patched-opcode slot, two nops
    assert k.KAI_BOOT[0x24:0x26] == bytes.fromhex("002b")          # rte
    assert k.KAI_HDLR[0x50:0x54] == bytes.fromhex("cafea1fa")      # Kai's end marker


def test_literal_offsets_measured():
    """mov.l @(disp,PC): (PC & ~3) + 4 + 4 disp. The bootstrap loads r4 (cfg) at +12 and r0 (handler) at +14."""
    op_r4 = int.from_bytes(k.KAI_BOOT[12:14], "big")
    op_r0 = int.from_bytes(k.KAI_BOOT[14:16], "big")
    assert op_r4 >> 8 == 0xD4 and (12 & ~3) + 4 + 4 * (op_r4 & 0xFF) == k.BOOT_P_CFG == 44
    assert op_r0 >> 8 == 0xD0 and (14 & ~3) + 4 + 4 * (op_r0 & 0xFF) == k.BOOT_P_HDLR == 40


def test_codes_16_and_8_bit():
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1), (0x06070001, 0x1263, 3)])
    cpu, m = k.run_trap(blk, PLACE, MASTER, 0xC305, ram(0x06078A5C, 0x06070000))
    assert m.rd(0x06078A5C, 2) == 0x0080
    assert m.rd(0x06070000, 2) == 0x0063                       # 0x03: the value's low byte, at the odd address
    assert [(a, n) for a, n, v in m.writes if a < 0x06001000 or a >= 0x06002000] == [(0x06078A5C, 2), (0x06070001, 1)]


def test_other_cached_command_writes_a_byte():
    """plan M5: the `bf` after the `bra` is dead, so any cached command but 0x01 writes the low byte."""
    blk = k.config(PLACE, OR_R4_R2, [(0x06070000, 0xABCD, 8)])
    _, m = k.run_trap(blk, PLACE, MASTER, 0xC305, ram(0x06070000))
    assert m.rd(0x06070000, 2) == 0xCD00


def test_enable_code():
    blk = k.config(PLACE, OR_R4_R2, [(0x06070100, 0xBEEF, 1)], en=(0x06070000, 7))
    _, m = k.run_trap(blk, PLACE, MASTER, 0xC305, {0x06070000: 6, 0x06070100: 0})
    assert m.rd(0x06070100, 2) == 0
    _, m = k.run_trap(blk, PLACE, MASTER, 0xC305, {0x06070000: 7, 0x06070100: 0})
    assert m.rd(0x06070100, 2) == 0xBEEF


def test_zero_codes_runs_nothing():
    blk = k.config(PLACE, OR_R4_R2, [])
    _, m = k.run_trap(blk, PLACE, MASTER, 0xC305, ram(0x06070000))
    assert [w for w in m.writes if not 0x06001000 <= w[0] < 0x06002000] == []


def test_bootstrap_restores_and_runs_the_displaced_instruction():
    regs = [0x11111111 * i for i in range(15)]
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)])
    cpu, m = k.run_trap(blk, PLACE, MASTER, 0xC305, ram(0x06078A5C), regs=regs)
    want = list(regs)
    want[2] = regs[2] | regs[4]                                 # `or r4,r2`, run once, with the game's registers
    assert cpu.r[:15] == want
    assert cpu.r[15] == 0x06002000 and cpu.pr == 0xCAFEF00D
    assert cpu.pc == MASTER + 2                                 # rte back after the trapa
    assert cpu.sr == 0xF0


@pytest.mark.parametrize("vec", [5, 10])
def test_vector_from_the_opcode(vec):
    blk = k.config(PLACE, 0x0009, [(0x06078A5C, 0x0080, 1)])
    _, m = k.run_trap(blk, PLACE, MASTER, 0xC300 | vec, ram(0x06078A5C))
    assert m.rd(0x06078A5C, 2) == 0x0080


def test_mutation_a_wrong_cfg_offset_is_caught():
    """the gate can fail: a bootstrap whose cfg literal is one long off reads the handler pointer as the config"""
    bad = bytearray(k.KAI_BOOT)
    bad[13] -= 1                                                # mov.l @(+40),r4 instead of @(+44)
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)], boot=bytes(bad))
    try:
        _, m = k.run_trap(blk, PLACE, MASTER, 0xC305, ram(0x06078A5C))
        held = m.rd(0x06078A5C, 2) == 0x0080
    except k.Stop:
        held = False
    assert not held


def test_mutation_count_offset_is_caught():
    bad = bytearray(k.KAI_HDLR)
    bad[0x17] = 0x3C                                            # mov.w @(24,r3) instead of @(26,r3): count = 0
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)], hdlr=bytes(bad))
    _, m = k.run_trap(blk, PLACE, MASTER, 0xC305, ram(0x06078A5C))
    assert m.rd(0x06078A5C, 2) != 0x0080


# --- the JHL guard (0.2): an overwritten block leaves the cheats inert, never a hang --------------------------------

GAME_DATA = bytes((0xE6, 0x87, 0x9C, 0xD9, 0xFB, 0xE0, 0x9C, 0xE1)) * 50     # Burning Rangers' bytes there (Mednafen)


def test_guard_intact_runs_the_cheat_as_before():
    regs = [0x11111111 * i for i in range(15)]
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)])
    cpu, m = k.run_guarded(blk, PLACE, MASTER, 0xC305, OR_R4_R2, ram(0x06078A5C), regs=regs)
    assert m.rd(0x06078A5C, 2) == 0x0080
    want = list(regs)
    want[2] = regs[2] | regs[4]
    assert cpu.r[:15] == want and cpu.r[15] == 0x06002000 and cpu.pr == 0xCAFEF00D and cpu.sr == 0xF0
    assert m.rd(MASTER, 2) == 0xC305                                   # still armed


def test_guard_overwritten_block_goes_inert_and_runs_the_dispatcher():
    regs = [0x11111111 * i for i in range(15)]
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)])
    cpu, m = k.run_guarded(blk, PLACE, MASTER, 0xC305, OR_R4_R2, ram(0x06078A5C), regs=regs,
                           overwrite=GAME_DATA[:len(blk)])
    assert m.rd(0x06078A5C, 2) == 0                                    # no cheat
    assert m.rd(MASTER, 2) == OR_R4_R2                                 # the dispatcher's own instruction back
    want = list(regs)
    want[2] = regs[2] | regs[4]                                        # run once, in place, with the game's registers
    assert cpu.r[:15] == want and cpu.r[15] == 0x06002000 and cpu.sr == 0xF0 and cpu.pc == MASTER + 2
    outside = [(a, n) for a, n, _ in m.writes if not (0x06001000 <= a < 0x06002000) and a != MASTER]
    assert outside == []                                               # nothing but the stack and the master word
    m.writes.clear()                                                   # the next interrupt: plain, no trapa
    cpu.pc = MASTER
    cpu.run(MASTER + 2)
    assert m.writes == []


def test_one_changed_long_is_enough_to_go_inert():
    blk = bytearray(k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)]))
    bad = bytearray(blk)
    bad[100] ^= 1
    cpu, m = k.run_guarded(bytes(blk), PLACE, MASTER, 0xC305, OR_R4_R2, ram(0x06078A5C), overwrite=bytes(bad))
    assert m.rd(0x06078A5C, 2) == 0 and m.rd(MASTER, 2) == OR_R4_R2


def test_red_without_the_guard_the_overwritten_block_never_returns():
    """the wiring before the guard (the vector straight at the block): game data is run as code"""
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)])
    with pytest.raises(k.Stop):
        k.run_guarded(blk, PLACE, MASTER, 0xC305, OR_R4_R2, ram(0x06078A5C), overwrite=GAME_DATA[:len(blk)],
                      through_guard=False)


def test_guard_bytes():
    g = k.guard(0x06002580, 0x12345678, 0x06000914, 0x224B, 52)
    assert len(g) == 76 and g[0x0A:0x0C] == bytes((0xE3, 52))
    assert g[0x3C:0x3E] == bytes((0x22, 0x4B)) and g[0x40:0x44] == bytes.fromhex("06002580")
    assert g[0x44:0x48] == bytes.fromhex("12345678") and g[0x48:0x4C] == bytes.fromhex("06000914")
    print(g.hex())


# --- the JHL trapa (0.2, the sweep, Mednafen 2026-11-30): Panzer Dragoon Saga writes VBR slot 5 (0x06000014 ->
# 0x06003036, its own IP's code, later game data) after the arm; trapa #5 then ran into it and the game's exception
# loop. Under JHL the launcher arms trapa #7 at 0x06000914 for every record (chkai.h OM_CHK_JHL_*, cheatpak.JHL_*) ----

PDS_VEC5 = {0x06000014: 0x06003036}


def test_jhl_trapa_7_survives_a_vector_5_rewrite():
    from omsat import cheatpak as cp
    assert (cp.JHL_MASTER, cp.JHL_OPC) == (0x06000914, 0xC307)
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)])
    cpu, m = k.run_guarded(blk, PLACE, cp.JHL_MASTER, cp.JHL_OPC, OR_R4_R2, ram(0x06078A5C), game_longs=PDS_VEC5)
    assert m.rd(0x06078A5C, 2) == 0x0080 and m.rd(cp.JHL_MASTER, 2) == cp.JHL_OPC     # the cheat ran, still armed
    assert cpu.pc == cp.JHL_MASTER + 2


def test_red_trapa_5_runs_into_the_rewritten_vector():
    blk = k.config(PLACE, OR_R4_R2, [(0x06078A5C, 0x0080, 1)])
    with pytest.raises(k.Stop):
        k.run_guarded(blk, PLACE, MASTER, 0xC305, OR_R4_R2, ram(0x06078A5C), game_longs=PDS_VEC5)


def test_mova_is_pc_relative_and_long_aligned():
    """0.2 (the position-free JHL hook): mova @(disp,PC),R0 = (PC & ~3) + 4 + 4 disp (SH-2 Programming Manual, MOVA)."""
    for at in (0x06009700, 0x06007002):
        m = k.Mem()
        m.load(at, bytes.fromhex("c703") + bytes(0x20))
        cpu = k.Cpu(m)
        cpu.pc = at
        cpu.step()
        assert cpu.r[0] == (at & ~3) + 4 + 12 and cpu.pc == at + 2
