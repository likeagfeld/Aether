# Three Dirty Dwarves (USA): two to three players online

Disc: Three Dirty Dwarves (USA) (RE) T-30401H V1.011, Redump, Track 01 md5 14aad12cee42a5d1119cf3c8560e7d3a. The online disc is
SBTDD3; its match id is in `tools/mkonline.py`.

**State: plays in step on up to three real Saturns and on emulated consoles** (Runs, below). The game logic is LikeAGFeld's Three
Dirty Dwarves port on our lockstep transport.

## What a session plays

The game's own mode for three, one player a console. OPTIONS offers every level; START GAME still begins at the first. The opening
video is skipped. The ending, and "No" at CONTINUE or its countdown, end the game for all.

## Build

```sh
./build.sh                                                            # build/hook.bin
/usr/bin/python3 -I ../../tools/mkonline.py SBTDD3 "SRC.cue" OUT      # the disc (mk3dd.py, then mkdisc.py)
/usr/bin/python3 -m unittest test_tdd3 && /usr/bin/python3 prove_fail.py
TDD3_CUE="SRC.cue" TDD3_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_tdd3     # with the retail and the built disc
```

## The disc

Every retail file stays where it is, in the folder TDD/. Six small programs (LOGO.OVL and five stages) are changed on the disc;
**0BOOT.DAT and DUKSEGA.BIN never are**: their words change in memory (`tdd_sites.h`). `mk3dd.py` lists all of them and checks each
retail word first. The hook is a file of its own, HOOK.BIN. TDDIP.BIN is the game's IP with `hook_boot` in its empty tail, which
reads HOOK.BIN, checks it, clears the memory a cold boot finds clear and starts the game. If anything does not fit, the console goes
back to Aether.

## Memory

- 0BOOT.DAT, the program, at 0x06010000. Its heaps went up to the end of memory; they end 16 KB earlier now, at 0x060FC000: above are
  the shared save, the room program's two words and the hook. Stage 1 fills the heap on the retail disc, too; what no longer fits
  goes where the game itself puts it then.
- If an allocation fails inside a video, the console stops instead of writing just anywhere (codes D6013DD5 and D6013DD6,
  `tdd3_logic.h`).
- `hook_boot` is at 0x06003400. Aether's return code at 0x06002800-0x06002D47 stays.

## The game and the hook

- **One step a frame sync** (0x0602E8F4). A step's pad is every press since the last one; after a long pause without steps, the pad
  as it is now.
- **Loads mask every interrupt.** The line is kept alive from inside them: in the library's read loop (0x06037818) and wherever it
  asks for the drive's state (0x0603B520), counted by the processor's own clock. Without the second place a session ended at
  the opening video.
- **Background reads** are finished within the step that asks (cdgate).
- **Random numbers and the field count** start from the room's value and 0.
- **The number of players** follows the seats, not the pads this console has plugged in.
- The game's own reset and exit are off in a session; A+B+C+START leaves.
- Every call from the game into the hook keeps MACH and MACL; built with `-mhitachi`.

## Saves and unlocks

- `THREE_DIRTY`, 9 bytes: options, and per difficulty the highest level reached and the one to start at. The online disc uses
  `3DWARVES_ON`, so the retail save is never touched. Every console plays the host's, and only his console writes back.
- **All levels are open in a fresh save**: 15, on easy the game's own 7.

## Runs

- Three real Saturns over the internet, 2026-12-16: about 6 minutes, 60 frames a second.
- Two emulated consoles, one with a slower drive, 2026-12-25: a long run, every check equal.
- Two emulated consoles, 2026-12-21: stage 1 to CONTINUE, no split; a guest and the host leaving; the title left alone through the
  video, four times.
- Three emulated consoles, all 15 stages and the ending, with an earlier build of the same game logic.

## Open

- The heap in the other stages and videos.
- A stage's sound data is copied with interrupts masked (0x06040F50): up to about 22 fields of silence on the line. It never ended a
  session.

## Credits

LikeAGFeld: the Three Dirty Dwarves classic port (val10-val12: its hook sites, pad logic `tdd_logic.h`, the cdgate and
STAGE9 fade fixes, the heap carve, the allocation guard, the all-region boot IP, and its online rules: INTRO skip,
CONTINUE and ending exits, inert exit request and soft reset), which this disc carries. R11: the switchboard, lsnet.h,
lssave.h, hook.mk, mkdisc, mkonline and the lockstep hook pattern.
