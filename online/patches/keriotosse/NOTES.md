# Keriotosse! (Japan): two to four players online

Disc: Keriotosse! (Japan) T-30306G V1.003, Redump, Track 01 md5 dbad4a2f0025e096b9b1033c0fe44d8e. The online disc is SBKER4;
its match id is in `tools/mkonline.py`.

**State: plays in step on up to three real Saturns and on emulated consoles** (Runs, below). The game logic is LikeAGFeld's
Keriotosse port on our lockstep transport.

## What a session plays

The game's own versus mode for four, one player a console; the computer plays the free places. The disc is online only and goes
straight to the versus select, which picks by itself after 60 s. All characters and nine stages are open; the ninth is the
story's dragon, with one player on the field.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py with rig/kerplain.py's disc)
/usr/bin/python3 -I ../../tools/mkonline.py SBKER4 "SRC.cue" OUT      # the disc (mkker4.py, then mkdisc.py)
/usr/bin/python3 -m unittest test_k4p && /usr/bin/python3 prove_fail.py
KER4_CUE="SRC.cue" KER4_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_k4p      # with the retail and the built disc
```

## The disc

**No retail file is written**: all 67 stay where they are, in the folder KERI/, and every change is made in memory. The hook is a
file of its own, HOOK.BIN. KERIIP.BIN is the game's IP with `hook_boot` in its empty tail, which reads HOOK.BIN, checks it, clears
the memory a cold boot finds clear, points the kernel's three words at the hook and starts the game. If anything does not fit, the
console goes back to Aether.

## Memory

- The kernel is at 0x06004000. The hook lives at 0x060F6000-0x060FB790, with about 12 KB to spare; the port's author found nothing
  reaching there. The room program's two words are at 0x060F3BF8.
- `hook_boot` is at 0x06003400, the shared save at 0x06003300. Aether's return code at 0x06002800-0x06002D47 stays.

## The game and the hook

- `ker_patches.h` lists every word that changes in memory with its retail value: kernel, menu, story and the nine stages.
  `ker_logic.h` and `ker_asm.S` are the port's logic.
- **One step a slSynch** the port hooks. While a step waits the game's vblank runs on; the hook's own part of it keeps off the line.
- **Random numbers**: slRandom from the room's value. **Stage 5's lightning drew from it in the vblank** and split four consoles
  within 100 steps: it has a row of its own now (`ker_g5_rand`), so it flashes at different moments, which nothing reads.
- **The end of a music track** is counted in steps (`ker_cdda.h`).
- **The opening** never waits: START of anyone ends it for all, and all leave at one step.
- **The stage pictures** are read whole before they are shown, with two tries, because a slow drive showed them half loaded
  (`ker4_stage.h`). The disc has eight; the ninth is drawn.
- **Leaving**: A+B+C+START must be held together in one field. Presses of different fields once added up to it.

## Saves

- `KERIOTOSSE0`, 92 bytes with a sum: records. The online disc uses `KERIOTOSSO0`, so the retail save is never touched. Every
  console plays the host's, and only his console writes back. The story's progress is not saved.

## Runs

- Three real Saturns over the internet, 2026-12-16.
- Two emulated consoles, 2026-12-23, with lost messages and a slow drive: the opening, the picks and a match, no split; all 67
  stage pictures right.
- Four emulated consoles, 2026-12-02: whole matches, stage 5 for 5,000 steps, a guest and the host leaving, and a dropped call.

## Open

- Four real Saturns.

## Credits

LikeAGFeld: the Keriotosse classic port (val6 rc r2, K10a with the atan2(0,0) fix, K11's GAME5 fix) whose game logic,
patches, choices and boot IP this disc carries. R11: the switchboard, lsnet.h, hook.mk, mkdisc, mkonline and the
lockstep hook pattern.
