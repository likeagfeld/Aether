# The Legend of Oasis (USA): two players online

Disc: Legend of Oasis, The (USA) MK-81302 V1.002, Redump, Track 01 md5 eb0ba70a984d74fceec62f35b26e999d, one audio track (the
warning). The online disc is SBOASIS; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read
from its code unless a line says otherwise.

## What a session plays

The whole game for two, with the game's own hidden co-op: at home Z and then L+X calls a second Leon for pad 2. In a session he is
there from the first field frame on and comes back by himself; the button code is off. Player 1 is the host: he talks, saves and
opens the menus, the camera follows him, and both share one energy bar. A game over takes both to the title.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py oasis)
/usr/bin/python3 -I mkoasis.py "SRC.cue" OUT [--plain]                # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_oasis test_late && /usr/bin/python3 prove_fail.py
OASIS_CUE="SRC.cue" OASIS_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_oasis  # with the retail and the built disc
```

## The disc

Every retail sector of Track 01 stays but the last two empty ones; the retail root becomes the folder OASIS/, and its 35 files
are listed in the new root too, which the game reads: its table holds 40 records. 0TH2.BIN, the program, gets a part of the hook
in its last sector. OASIP.BIN is the game's IP at 0x2000 bytes with the rest.

## Memory

- 0TH2.BIN at 0x06004000, TH2.LOW (menus, texts, the save) at 0x002DA000, the areas' programs at 0x060D8000.
- The hook is in the IP's tail from 0x06002EF0, in its dead code at 0x060024E0, with variables at 0x060023E8 and the shared save at
  0x06002100. **It is full**: 12 bytes are left in the tail, 8 in the variables. Nothing touches the 272 bytes in front of the
  retail IP's end in a whole game, the ending included (emulator).

## The game and the hook

### Steps

A player's record changes only at a step, through the game's own routine (0x06004CF8). There are two kinds:

- **At the vblank-in that shows a finished frame** (flag 0x0609653C): the field, the title and most menus.
- **In loops that wait for a button or the vblank count without showing a frame**: text pages, the Z menu, the status menu, the
  save screen. A TRAPA in place of the loop's load makes each pass a step (tables in `oasis_logic.h`). A loop that is missed
  stands still for ever on every console, so `test_oasis` looks through every loop of the program that reads a pad.

**A wait that ends in the middle of a picture** must not move the scroll or show a list that is still being drawn: the frame
waits for the next vblank-in then (`test_late.py`).

### The rest

- **Random numbers**: `hook_srand` gives the room's value where the game has a fixed one, after every load of TH2.LOW.
- **The attract movie** follows each drive; it never waits, START of anyone ends it for all, and all leave at one step.
- **Leaving** works in movies and while a console waits for one who is gone, but not while the picture is off. A+B+C+START
  leaves; an open lid does too.
- Music is sequenced. Loads are silence on the line.

## Saves and unlocks

- `OASIS2_SVD0` to `2`, three slots, and `OASIS2__SYS`, the settings. The online disc uses `OASIS2ONSV0` to `2` and `OASIS2ONSYS`, so the retail saves
  are never touched. **A session has slot 1 only**, the host's: every console loads it, and only his console writes it.
- Nothing to unlock: the save is the progress.

## Runs

- Two real Saturns, 2026-12-18: 25,000 steps at 60 a second, no split.
- Two emulated consoles, one with a slower drive, 2026-12-25: a long run, every check equal.
- Two emulated consoles through two helpers, 2026-12-24: over 2,600 checks each in Adaptive and Per player, all equal.
- Two emulated consoles, 2026-12-22: the movie ended by either seat, with lost messages and a slow drive, always at one step.

## Open

- A secret menu entry (SET07.BIN, "SEIL SELECT", 0x002E3C38) reads the pads past the hook: it would split a session.
- 51 places read the vblank count (0x06096530). Those seen only blink.
- Bosses and the later chapters in a session.
