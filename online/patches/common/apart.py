"""Fighters Megamix and Fighting Vipers: each fighter's step reads the other in a copy taken just before both steps.

The master SH-2 does player 1's step while the slave does player 2's (r12 the fighter, r13 the other, in both)."""

from sh2asm import assemble

LINE = 16


def spans_of(fighter, copy, spans):
    """Copies the spans of one fighter: (from, to) offsets, whole lines, ascending."""
    out, pos = "  mov %s,r4\n  mov.l =0x%08X,r5\n" % (fighter, copy), 0
    for lo, hi in spans:
        if lo != pos:
            out += "  mov.l =0x%X,r0\n  add r0,r4\n  add r0,r5\n" % (lo - pos)
        out += "  bsr lines\n  mov #%d,r6\n" % ((hi - lo) // LINE)
        pos = hi
    return out


def source(before, step, done, fighters, copies, was, pointer, spans, counted, given, replay):
    """before: the game's last work ahead of the steps; done: the byte the slave sets at the end of its step; pointer: where
    a fighter keeps the other's address; counted: (move, frame number, flags byte and its bit) or None; given: what a step
    writes into the other, (offset, "b" or "l"), carried over after both steps when the copy no longer holds `was`; replay: the pose's function there, the master's
    first work after both halves of a replay's step, and the span of the other that the pose reads."""
    out = "copy: sts.l pr,@-r15\n  mov.l =0x%08X,r0\n  jsr @r0\n  nop\n" % before
    for i, r in ((0, "r12"), (1, "r13")):
        out += spans_of(r, copies[i], spans)
    if counted:                                         # player 2 sees player 1's frame number counted, as his step will
        out += """  mov.l =0x%08X,r7
  mov #%d,r0
  mov.w @(r0,r7),r1
  tst r1,r1
  bt kept
  mov.b @(%d,r7),r0
  tst #%d,r0
  bt kept
  mov #%d,r0
  mov.w @(r0,r7),r1
  add #1,r1
  mov.w r1,@(r0,r7)
kept:
""" % (copies[0], counted[0], counted[2], counted[3], counted[1])
    for i in (0, 1):
        out += "  mov.l =0x%08X,r4\n  mov.l =0x%08X,r5\n" % (copies[i], was + i * 4 * len(given))
        for k, (off, size) in enumerate(given):
            out += "  mov.l =0x%X,r0\n  mov.%s @(r0,r4),r1\n  mov.l r1,@(%d,r5)\n" % (off, size, 4 * k)
    out += """  mov #%d,r0
  mov.l =0x%08X,r1
  mov.l r1,@(r0,r13)
  mov.l =0x%08X,r13
  mov.l r13,@(r0,r12)
  lds.l @r15+,pr
  rts
  nop
lines: mov.l @r4+,r0
  mov.l @r4+,r1
  mov.l @r4+,r2
  mov.l @r4+,r3
  mov.l r0,@r5
  mov.l r1,@(4,r5)
  mov.l r2,@(8,r5)
  mov.l r3,@(12,r5)
  dt r6
  bf/s lines
  add #16,r5
  rts
  nop
  .pool
step: sts.l pr,@-r15
  mov.l =0x%08X,r0
  jsr @r0
  nop
  mov.l =0x%08X,r1
wait: mov.b @r1,r0
  tst r0,r0
  bt wait
  mov.l =0x%08X,r1
  mov.l =0x%08X,r2
  mov #%d,r0
  mov.l r2,@(r0,r1)
  mov.l r1,@(r0,r2)
""" % (pointer, copies[0], copies[1], step, done + 0x20000000, fighters[0], fighters[1], pointer)
    for i in (1, 0):                                    # what player 1's step gave player 2, then the other way
        out += "  mov.l =0x%08X,r4\n  mov.l =0x%08X,r5\n  mov.l =0x%08X,r6\n" % (
            copies[i] + 0x20000000, was + i * 4 * len(given), fighters[i])
        for k, (off, size) in enumerate(given):
            out += "  mov.l =0x%X,r0\n  mov.%s @(r0,r4),r1\n  mov.l @(%d,r5),r2\n  cmp/eq r1,r2\n  bt g%d%d\n" % (
                off, size, 4 * k, i, k)
            out += "  mov.%s r1,@(r0,r6)\ng%d%d:\n" % (size, i, k)
    out += "  lds.l @r15+,pr\n  rts\n  nop\n  .pool\n"
    pose, after, (lo, hi) = replay                      # a replay's step looks at the other as he was a step ago
    out += """pose: sts.l pr,@-r15
  mov.l =0x%08X,r2
  mov.l =0x%08X,r1
  cmp/eq r1,r12
  bt turned
  mov.l =0x%08X,r2
turned: mov.l =0x%X,r1
  add r12,r1
  mov.l @r1,r3
  mov.l r3,@-r15
  mov.l r1,@-r15
  mov.l =0x%08X,r0
  jsr @r0
  mov.l r2,@r1
  mov.l @r15+,r1
  mov.l @r15+,r3
  lds.l @r15+,pr
  rts
  mov.l r3,@r1
keep: sts.l pr,@-r15
  mov.l =0x%08X,r0
  jsr @r0
  nop
""" % (copies[0], fighters[1], copies[1], pointer, pose, after)
    for i in (0, 1):
        out += "  mov.l =0x%08X,r4\n  mov.l =0x%08X,r5\n  mov.l =lines,r0\n  jsr @r0\n  mov #%d,r6\n" % (
            fighters[i] + lo, copies[i] + lo, (hi - lo) // LINE)
    return out + "  lds.l @r15+,pr\n  rts\n  nop\n"


def apart(at, literals, **game):
    """The routines at `at` (zeros before) and the literals that lead there: before's, the master's step's, the slave's
    player 1's, the replay's pose, then every one of its after. -> (edits, {label: address})."""
    code, labels = assemble(at, source(**game))
    pose, after, _ = game["replay"]
    more = len(literals) - 4
    old = (game["before"], game["step"], game["fighters"][0], pose) + (after,) * more
    new = (labels["copy"], labels["step"], game["copies"][0], labels["pose"]) + (labels["keep"],) * more
    return tuple((a, "%08X" % o, "%08X" % n) for a, o, n in zip(literals, old, new)) + (
        (at, "00" * len(code), code.hex()),), labels
