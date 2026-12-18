"""M6 Task 27b: a small SH-2 interpreter for Pseudo Saturn Kai's cheat bootstrap and in-RAM handler
(menu/launcher/kai/*.s, cafe-alpha, GPL-2.0) -- exactly the instructions those two routines use, plus the trapa that
reaches them, the one-word instructions a master code typically displaces, and (0.2) those the in-game-reset hook uses
to arm a JHL boot's cheats (igr.c: mov #imm, and, shlr2, jmp; mova, the position-free hook); any other opcode stops the
run.

Semantics per SH2_Programming.txt (Hitachi SH-2 Programming Manual, the instruction descriptions): big-endian; a
`mov.w`/`mov.b` load sign-extends; `mov.l @(disp,PC)` reads (PC & ~3) + 4 + 4*disp; `mov.w/b @(disp,Rm),R0` scales
disp by 2/1; delayed branches (`bra`, `bt.s`, `bf.s`, `jsr`, `rts`, `rte`) run their slot first; `trapa #imm` pushes
SR then PC+2 and jumps through VBR + 4*imm; `rte` pops PC then SR. Memory is a dict of address -> byte (missing = a
stop), so every byte the code touches is accounted for.

`KAI_BOOT` / `KAI_HDLR` are the assembled bytes of the two routines (saturn-sh2-elf-as of the verbatim sources,
objdump'd this session); sbuild.check_chkai requires the linked LAUNCHER.BIN copies to equal them byte for byte.
"""
from __future__ import annotations

KAI_BOOT = bytes.fromhex(
    "4f222f062f162f262f362f46d407d006400b000964f663f662f661f660f64f26"
    "00090009002b0009")
KAI_HDLR = bytes.fromhex(
    "514c634321188d0673206211853a622d610d32108b14853d7440610d71014110"
    "890e8446600c88018f05880362428542a00422018b02624285422200afef7408"
    "000b0009000900090009000900090009cafea1fa000900090009000900090009")

BOOT_SLOT, BOOT_P_HDLR, BOOT_P_CFG = 0x20, 0x28, 0x2C   # the pinned offsets (menu/launcher/chkai.h)


class Stop(Exception):
    pass


class Mem:
    def __init__(self):
        self.b: dict[int, int] = {}
        self.writes: list[tuple[int, int, int]] = []        # (address, size, value), in order

    def load(self, at: int, data: bytes):
        for i, x in enumerate(data):
            self.b[at + i] = x

    def rd(self, a: int, n: int) -> int:
        if a % n:
            raise Stop(f"address error: {n}-byte read at {a:#x}")
        v = 0
        for i in range(n):
            if a + i not in self.b:
                raise Stop(f"read of unmapped {a + i:#x}")
            v = v << 8 | self.b[a + i]
        return v

    def wr(self, a: int, n: int, v: int):
        if a % n:
            raise Stop(f"address error: {n}-byte write at {a:#x}")
        for i in range(n):
            if a + i not in self.b:
                raise Stop(f"write to unmapped {a + i:#x}")
            self.b[a + i] = (v >> (8 * (n - 1 - i))) & 0xFF
        self.writes.append((a, n, v & ((1 << (8 * n)) - 1)))

    def w16(self, a):
        return self.rd(a, 2)


def _sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


class Cpu:
    def __init__(self, mem: Mem, vbr: int = 0x06000000):
        self.m, self.r, self.sr, self.t, self.pr, self.vbr = mem, [0] * 16, 0xF0, 0, 0, vbr
        self.pc = 0

    def _set(self, n, v):
        self.r[n] = v & 0xFFFFFFFF

    def push(self, v):
        self._set(15, self.r[15] - 4)
        self.m.wr(self.r[15], 4, v)

    def pop(self):
        v = self.m.rd(self.r[15], 4)
        self._set(15, self.r[15] + 4)
        return v

    def trapa(self, imm, ret):
        """trapa #imm at ret - 2: SR, then the return PC, onto the stack; PC from the vector table."""
        self.push(self.sr | self.t)
        self.push(ret)
        self.pc = self.m.rd(self.vbr + 4 * imm, 4)

    def step(self, slot=False):
        """One instruction at self.pc. Returns the branch target of a delayed branch (run its slot first), or None."""
        pc, op = self.pc, self.m.rd(self.pc, 2)
        n, m, i8, d4 = (op >> 8) & 15, (op >> 4) & 15, op & 0xFF, op & 15
        r, nxt, tgt = self.r, pc + 2, None
        if op == 0x0009:                                       # nop
            pass
        elif op >> 12 == 0x4 and op & 0xFF == 0x22:            # sts.l pr,@-Rn
            self._set(n, r[n] - 4); self.m.wr(r[n], 4, self.pr)
        elif op >> 12 == 0x4 and op & 0xFF == 0x26:            # lds.l @Rm+,pr
            self.pr = self.m.rd(r[n], 4); self._set(n, r[n] + 4)
        elif op >> 12 == 0x2 and d4 == 0x6:                    # mov.l Rm,@-Rn
            v = r[m]; self._set(n, r[n] - 4); self.m.wr(r[n], 4, v)
        elif op >> 12 == 0x6 and d4 == 0x6:                    # mov.l @Rm+,Rn
            v = self.m.rd(r[m], 4)
            if m != n:
                self._set(m, r[m] + 4)
            self._set(n, v)
        elif op >> 12 == 0x9:                                  # mov.w @(disp,PC),Rn
            self._set(n, _sx(self.m.rd(pc + 4 + 2 * i8, 2), 16))
        elif op >> 12 == 0x1:                                  # mov.l Rm,@(disp,Rn)
            self.m.wr(r[n] + 4 * d4, 4, r[m])
        elif op >> 12 == 0xD:                                  # mov.l @(disp,PC),Rn
            self._set(n, self.m.rd((pc & ~3) + 4 + 4 * i8, 4))
        elif op >> 8 == 0xC7:                                  # mova @(disp,PC),R0
            self._set(0, (pc & ~3) + 4 + 4 * i8)
        elif op >> 12 == 0x5:                                  # mov.l @(disp,Rm),Rn
            self._set(n, self.m.rd(r[m] + 4 * d4, 4))
        elif op >> 8 == 0x85:                                  # mov.w @(disp,Rm),R0
            self._set(0, _sx(self.m.rd(r[m] + 2 * d4, 2), 16))
        elif op >> 8 == 0x84:                                  # mov.b @(disp,Rm),R0
            self._set(0, _sx(self.m.rd(r[m] + d4, 1), 8))
        elif op >> 12 == 0x6 and d4 == 0x1:                    # mov.w @Rm,Rn
            self._set(n, _sx(self.m.rd(r[m], 2), 16))
        elif op >> 12 == 0x6 and d4 == 0x2:                    # mov.l @Rm,Rn
            self._set(n, self.m.rd(r[m], 4))
        elif op >> 12 == 0x2 and d4 == 0x1:                    # mov.w Rm,@Rn
            self.m.wr(r[n], 2, r[m] & 0xFFFF)
        elif op >> 12 == 0x2 and d4 == 0x0:                    # mov.b Rm,@Rn
            self.m.wr(r[n], 1, r[m] & 0xFF)
        elif op >> 12 == 0x2 and d4 == 0x2:                    # mov.l Rm,@Rn
            self.m.wr(r[n], 4, r[m])
        elif op >> 12 == 0x6 and d4 == 0x3:                    # mov Rm,Rn
            self._set(n, r[m])
        elif op >> 12 == 0x6 and d4 == 0xD:                    # extu.w
            self._set(n, r[m] & 0xFFFF)
        elif op >> 12 == 0x6 and d4 == 0xC:                    # extu.b
            self._set(n, r[m] & 0xFF)
        elif op >> 12 == 0xE:                                  # mov #imm,Rn
            self._set(n, _sx(i8, 8))
        elif op >> 12 == 0x2 and d4 == 0x9:                    # and Rm,Rn
            self._set(n, r[n] & r[m])
        elif op >> 12 == 0x4 and op & 0xFF == 0x09:            # shlr2 Rn
            self._set(n, r[n] >> 2)
        elif op >> 12 == 0x7:                                  # add #imm,Rn
            self._set(n, r[n] + _sx(i8, 8))
        elif op >> 12 == 0x3 and d4 == 0xC:                    # add Rm,Rn
            self._set(n, r[n] + r[m])
        elif op >> 12 == 0x2 and d4 == 0xB:                    # or Rm,Rn
            self._set(n, r[n] | r[m])
        elif op >> 12 == 0x2 and d4 == 0x8:                    # tst Rm,Rn
            self.t = int((r[n] & r[m]) == 0)
        elif op >> 12 == 0x3 and d4 == 0x0:                    # cmp/eq Rm,Rn
            self.t = int(r[n] == r[m])
        elif op >> 8 == 0x88:                                  # cmp/eq #imm,R0
            self.t = int(r[0] == (_sx(i8, 8) & 0xFFFFFFFF))
        elif op >> 12 == 0x4 and op & 0xFF == 0x10:            # dt Rn
            self._set(n, r[n] - 1); self.t = int(r[n] == 0)
        elif op >> 8 in (0x89, 0x8B):                          # bt / bf
            if self.t == (1 if op >> 8 == 0x89 else 0):
                nxt = pc + 4 + 2 * _sx(i8, 8)
        elif op >> 8 in (0x8D, 0x8F):                          # bt.s / bf.s
            tgt = pc + 4 + 2 * _sx(i8, 8) if self.t == (1 if op >> 8 == 0x8D else 0) else pc + 4
        elif op >> 12 == 0xA:                                  # bra
            tgt = pc + 4 + 2 * _sx(op & 0xFFF, 12)
        elif op >> 12 == 0x4 and op & 0xFF == 0x0B:            # jsr @Rm
            tgt, self.pr = r[n], pc + 4
        elif op >> 12 == 0x4 and op & 0xFF == 0x2B:            # jmp @Rm
            tgt = r[n]
        elif op == 0x000B:                                     # rts
            tgt = self.pr
        elif op == 0x002B:                                     # rte
            tgt = self.pop()
            v = self.pop()
            self.sr, self.t = v & 0x3F2, v & 1
        elif op >> 8 == 0xC3:                                  # trapa #imm
            if slot:
                raise Stop(f"trapa in a delay slot at {pc:#x}")
            self.trapa(i8, pc + 2)
            return None
        else:
            raise Stop(f"unknown opcode {op:#06x} at {pc:#x}")
        if tgt is not None and slot:
            raise Stop(f"branch in a delay slot at {pc:#x}")
        self.pc = nxt
        return tgt

    def run(self, until: int, steps: int = 10000) -> int:
        """Run until PC == until; returns the instructions run."""
        for k in range(steps):
            if self.pc == until:
                return k
            tgt = self.step()
            if tgt is not None:
                self.step(slot=True)
                self.pc = tgt
        raise Stop(f"step limit at {self.pc:#x}")


def config(place: int, saved: int, codes: list[tuple[int, int, int]], en: tuple[int, int] = (0, 0),
           boot: bytes = KAI_BOOT, hdlr: bytes = KAI_HDLR) -> bytes:
    """The block chkai.c's om_chk_build lays out (the C test checks the C side byte for byte; this is the model's)."""
    h = 64 + 8 * len(codes)
    b = bytearray(h + 96)
    b[:40] = boot
    b[BOOT_SLOT:BOOT_SLOT + 2] = saved.to_bytes(2, "big")
    b[BOOT_P_HDLR:BOOT_P_HDLR + 4] = (place + h).to_bytes(4, "big")
    b[BOOT_P_CFG:BOOT_P_CFG + 4] = place.to_bytes(4, "big")
    b[48:52] = en[0].to_bytes(4, "big")
    b[52:54] = en[1].to_bytes(2, "big")
    b[58:60] = len(codes).to_bytes(2, "big")
    for i, (a, v, c) in enumerate(codes):
        b[64 + 8 * i:64 + 8 * i + 8] = a.to_bytes(4, "big") + v.to_bytes(2, "big") + bytes((c, 0))
    b[h:h + len(hdlr)] = hdlr
    return bytes(b)


def run_trap(block: bytes, place: int, master: int, opc: int, ram: dict[int, int], regs=None) -> tuple[Cpu, Mem]:
    """A dispatcher word at `master` holds the trapa `opc`; vector (opc & 15) points at the block at `place`. Runs from
    the trapa to the instruction after it (the master's return point) and returns the CPU and memory."""
    m = Mem()
    m.load(0x06000000, bytes(0x400))                           # the vector table
    m.load(0x06001000, bytes(0x1000))                          # a stack
    m.load(place, block)
    for a, v in ram.items():
        m.load(a, v.to_bytes(2, "big"))
    m.load(master, opc.to_bytes(2, "big") + (0x0009).to_bytes(2, "big"))
    m.load(0x06000000 + 4 * (opc & 15), place.to_bytes(4, "big"))
    cpu = Cpu(m)
    for i, v in enumerate(regs or [0x11111111 * k for k in range(15)]):
        cpu.r[i] = v
    cpu.r[15] = 0x06002000
    cpu.pr = 0xCAFEF00D
    cpu.pc = master
    m.writes.clear()
    cpu.run(master + 2)
    return cpu, m


# The JHL cheat guard (0.2, chkai.c om_chk_guard; hardware + Mednafen 2026-11-29: Burning Rangers and NiGHTS overwrite
# the block after the arm, and the next trapa ran into game data and the BIOS's dead loop). The trapa's vector points
# here, in the BIOS VBR table's reserved slots 13-31 (0x06000034, 76 B), never at the block: it sums the block's longs
# against the sum sealed at the arm; intact -> into the block's bootstrap with every register as the trapa left it;
# damaged -> the master's own instruction written back over the trapa and the frame's return PC set to it, so the
# dispatcher runs as the BIOS wrote it and every later interrupt is plain (the cheats inert for good, never a hang).
GUARD_HOME, GUARD_LEN = 0x06000034, 76
GUARD_OPS = (0x2F06, 0x2F16, 0x2F26, 0x2F36,      # push r0-r3
             0xD10D, 0xE300, 0xE000,                # r1 = place; r3 = longs (patched); r0 = 0
             0x6216, 0x4310, 0x8FFC, 0x302C,        # 1: r2 = @r1+; dt r3; bf.s 1b; r0 += r2
             0xD10B, 0x3010, 0x8B05,                # r1 = sum; cmp/eq r1,r0; bf bad
             0x63F6, 0x62F6, 0x61F6,                # pop r3-r1
             0xD007, 0x402B, 0x60F6,                # r0 = place; jmp @r0; pop r0 (the slot: the target is read first)
             0xD107, 0x9207, 0x2121, 0x1F14,        # bad: r1 = master; r2 = saved; @r1 = r2 (w); frame PC = master
             0x63F6, 0x62F6, 0x61F6, 0x60F6,        # pop r3-r0
             0x002B, 0x0009)                        # rte


def guard(place: int, total: int, master: int, saved: int, longs: int) -> bytes:
    """the guard's 76 bytes for a block of `longs` longs at `place` summing to `total` (mod 2^32)"""
    if not 1 <= longs <= 127:
        raise ValueError("longs")
    ops = list(GUARD_OPS)
    ops[5] = 0xE300 | longs
    b = b"".join(o.to_bytes(2, "big") for o in ops)           # 0x00-0x3B
    b += saved.to_bytes(2, "big") + bytes(2)                    # 0x3C: the saved instruction, then a pad
    b += place.to_bytes(4, "big") + (total & 0xFFFFFFFF).to_bytes(4, "big") + master.to_bytes(4, "big")
    assert len(b) == GUARD_LEN
    return b


def block_sum(block: bytes) -> int:
    return sum(int.from_bytes(block[i:i + 4], "big") for i in range(0, len(block), 4)) & 0xFFFFFFFF


def run_guarded(block: bytes, place: int, master: int, opc: int, saved: int, ram: dict[int, int], regs=None,
                overwrite: bytes | None = None, through_guard: bool = True, until: int | None = None,
                game_longs: dict[int, int] | None = None):
    """run_trap with the trapa's vector at the guard (through_guard) or straight at the block (the 0.2 wiring before
    the guard), the block replaced by `overwrite` after the arm (a game's data), and the dispatcher's own instruction
    `saved` after the trapa's slot, and `game_longs` (address -> long) written by the game after the arm, as Panzer
    Dragoon Saga rewrites VBR slot 5. Runs to `until` (default: past the master's instruction)."""
    m = Mem()
    m.load(0x06000000, bytes(0x400))
    m.load(0x06001000, bytes(0x1000))
    m.load(place, overwrite if overwrite is not None else block)
    for a, v in ram.items():
        m.load(a, v.to_bytes(2, "big"))
    m.load(master, opc.to_bytes(2, "big") + (0x0009).to_bytes(2, "big"))
    g = guard(place, block_sum(block), master, saved, len(block) // 4)
    m.load(GUARD_HOME, g)
    m.load(0x06000000 + 4 * (opc & 15), (GUARD_HOME if through_guard else place).to_bytes(4, "big"))
    for a, v in (game_longs or {}).items():
        m.load(a, v.to_bytes(4, "big"))
    cpu = Cpu(m)
    for i, v in enumerate(regs or [0x11111111 * k for k in range(15)]):
        cpu.r[i] = v
    cpu.r[15] = 0x06002000
    cpu.pr = 0xCAFEF00D
    cpu.pc = master
    m.writes.clear()
    cpu.run(until if until is not None else master + 2)
    return cpu, m
