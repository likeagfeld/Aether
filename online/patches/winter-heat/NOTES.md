# Winter Heat (USA): two to four players online

Disc: Winter Heat (USA) MK-81129 V1.001, Redump, Track 01 md5 3a10f37b8fec880a0981868242809b28, 30 audio tracks.
The online disc is SBWH4; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns, a MiSTer and emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

The game's own modes for a tap, one player a console; players join with START at the character select. Every player's pad moves
the menus. Options and records are the host's, from the shared save.

## Build

```sh
./build.sh                                                            # build/hook.bin: WHIP.BIN's tail, then .text2
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py wh, rig/twocon.py wh)
/usr/bin/python3 -I mkwh.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_turn
WH_CUE="SRC.cue" /usr/bin/python3 -m unittest test_hook               # needs the retail disc and the rig's build
```

## The disc

Every retail sector of Track 01 stays; the retail root, 1215 records, becomes the folder WH/ (`patches/common/disclayout.py`),
and the game reads its files there: it uses the folder it was booted from. `mkwh.py` lists what it changes in 00EXEC.EXE, the
program. WHIP.BIN is the game's IP at 0x2000 bytes with a part of the hook behind it.

## Memory

- 00EXEC.EXE at 0x06004000-0x060597FF, the six events' programs at 0x06070000. The game clears nothing above its program, so
  `hook_boot` does, and low RAM.
- The hook is in the IP's tail from 0x06003640 and in a stretch of "SEGA" filling inside the program, 0x06018000-0x06018D74. The
  shared save is at 0x06002D48, the variables at 0x06002100. Aether's return code at 0x06002800-0x06002D47 stays.

## The game and the hook

- **One step a slSynch** (0x06010796), which every loop calls: 60 a second in menus, 30 in the events. Loads have none. Lockstep
  starts after the title's fade-in.
- **The pads**: five places read the library's records; in a session they see ours, players 1 to 4 on a six-player tap. A
  player without a pad reads the record before the table, so there is an empty one there.
- **The vblank's work is moved into the step** in a session: the pads' history of three, which the mashing is counted in, the
  sound sequencer, palettes, both field counts, and the frame work behind the flag 0x06056D13. Left in the vblank, one console
  could skip a frame's part or run it halfway.
- **A late frame**: SGL sends the VDP2's registers at the vblank-in before the swap it plans, and swaps only if the frame is
  ready. In a session's wait the hook holds them back (`next_in_step`), or the backdrop moves and fades before the polygons.
- **Random numbers**: slRandom only, set from the room's value.
- **The date** goes into every record and the save's sum: in a session it is always 1998-01-05.
- **Leaving**: A+B+C with START is the game's own reset (0x06025228), off in a session. The game runs at the 352 clock; the
  hook sets the 320 clock before a disc without Aether starts again (`LS_LITE_PREP`).
- The title does not run into the attract mode in a session.
- The second processor does Sega's library work only.

### Whose turn

A byte a player says who competes now: 0x060601F9 (player 1) to 0x060601FC. **While only one does, his own console plays his pad at
once**, without the delay, and the others get the steps a moment later (`turn.h`, `LS_ACTIVE`). The bytes count only during an
event (step word 0x060601B6 = 0x0A) and once they have changed in it: before and after they are left over from the last one.

| Event | Who competes, two players | With four |
|---|---|---|
| 1 speed skiing, 6 slalom | both | two at a time |
| 4 short track | both | all four |
| 9 speed skating, 11 cross-country | both | not seen |
| 2 ski jumping, 3 downhill, 5 skeleton | one at a time | one at a time |
| 7 aerial, 8 bobsled, 10 snowboard | one at a time | 7: one at a time; 8 and 10 not seen |

Read in the consoles' memory through a whole 11 EVENT HEAT, 2026-12-22 (`rig/whactive.py`, `rig/whturns.py`). In menus every
pad counts, so nobody plays alone there.

## Saves and unlocks

- `WINTER_HEAT`, 0x8C8 bytes: options and records with a sum over them (0x0602637A). The online disc uses `WINTERHT_ON`, so the
  retail save is never touched. The host's is kept in memory for the whole session; only the host's console writes back. The boot
  always writes the save.
- **Nothing is locked.**

## Runs

- Two real Saturns, 2026-12-16: about 13 minutes; START to GO takes 30 to 34 s (2026-12-23).
- Real Saturn and an emulated console, 2026-12-07: about 29,700 frames, no split.
- Two emulated consoles, 2026-12-22: all eleven events, 69,786 steps. With a slower drive on either side, 2026-12-24: 8,000 steps
  equal.
- Two emulated consoles with waits put in, 2027-01-02: 5,882 steps equal, also a new disc against the one before.
- Four emulated consoles on modelled modem lines, 2026-11-28: 29,000 steps, no split.
- A MiSTer, 2026-11-28: went black twice in a load between two heats, a few steps after players were changed. The emulated consoles
  never did, so the core is suspected.

## Open

- Events 8 to 11 with four players.
- Whether a real Saturn's reset alone brings the 320 clock back is not known; Sega's manual does not say.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the first event: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
