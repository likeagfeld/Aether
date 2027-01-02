# Virtua Fighter 2 (USA): two players online

Disc: Virtua Fighter 2 (USA) (RE) MK-81014 V1.005, Redump, Track 01 md5 59931fdb3d121315268ca2a6348ad8d6, 33 audio tracks.
The online disc is SBVF2; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read
from its code unless a line says otherwise.

## What a session plays

The disc as at home from the title on, for two. START of either player pauses both. Options and records are the host's, from the
shared save. Dural stays a button code on the select screen.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py vf2, rig/twocon.py vf2)
/usr/bin/python3 -I mkvf2.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_mkvf2 && /usr/bin/python3 prove_fail.py
VF2_CUE="SRC.cue" /usr/bin/python3 -m unittest test_mkvf2 test_hook   # with the retail disc; test_hook needs the rig's build
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder VF/, and its 188 files are listed in the new root too,
which the game reads: 197 records of the 200 its table holds. `mkvf2.py` lists what it changes in AAAVF2.BIN, the program.
VF2IP.BIN is the game's IP at 0x2000 bytes with the hook behind it.

## Memory

- AAAVF2.BIN at 0x06004000, its variables 0x060A7F40-0x060B1D27; it clears only those, so `hook_boot` clears the rest. The save's
  image is at 0x0023C000, the backup library at 0x060C2000.
- The hook is in the IP's tail from 0x06002E40, its variables at 0x06002270. The host's save waits at 0x060C8000 until the title.

## The game and the hook

- **One step a pass of the main loop** (0x0600406E), in place of its pad update. Lockstep starts at the title. Loads have none.
- **The pads**: twelve places read the library's records; in a session they see two of ours, filled from the shared pads.
- **Random numbers**: slRandom, and a table with two indexes (0x06091D94). A session sets both from the room's value and draws
  once a step, not once per wait for the drive.
- **The vblank count** is read in 17 places: in a session it is the step's. The time a drawing task took decides whether hair and
  sparks move (0x0602E052): in a session it counts as 0.
- No attract movie, and play time stands still, in a session. The options' music name blinks by the CD track's state.
- **Leaving works during a load**: the vblank watches this console's pad (`hook_vbl`) once 20 fields went by without a step; in
  play a step was at most 17 fields apart. A write to backup RAM is never cut short; the leave comes after it.
- A+B+C+START is the game's own reset (0x06004344); in a session it leaves instead.
- The code multiplies, so the hook is built with `-mhitachi`, which keeps MACH and MACL.

### The slave SH-2

The second processor runs player 2 beside player 1, in the fight and in replays, and draws his hair. Each point below could end
differently on two consoles; the first is changed in a session only, the others in the program on the disc, so offline too:

- **Random numbers** were drawn by both at once, a few times a step, and draws got lost. `vf2_rand` gives the second processor its
  own row (`vf2_slave_rng`).
- **The hit test**: its first pass did not wait for the second processor's half, and both wrote the hits by column. It waits now,
  and the first makes the hits whole afterwards (`common/fightcode.py`).
- **Each fighter's step read the other in mid-step**: his frame number (crouching or guarding while the other attacks) and his
  head. Both are copied just before, and each step gets the other's copy. Player 2 still sees player 1's frame number already
  counted, as on the retail disc.
- **A round's first step** did not wait for player 2 to be set up. It does now.
- **Replays** turned a head to where the other's was at that moment: now to where it was a step ago.

The copies and their routines lie in the heap of a developers' menu, 0x06066B04-0x06068B03, which nothing else uses. The other
replay code (0x0602BA4E) only draws and is as it was.

## Saves and unlocks

- `VFIGHTER2_X`, 0x2CA8 bytes: options, records, statistics. The online disc uses `VFIGHTER_ON`, so the retail save is never
  touched. Read at the boot, twice; only the host's console writes back, from the title on, and not after a read that failed.
- Without any save the game shows its message before the title, on each console for itself.
- No unlock is kept in the save. Dural can only be had by the button code.

## Runs

- Real Saturn and an emulated console, 2026-12-13: 12,300 frames, two whole matches.
- Two emulated consoles, 2026-12-23: sessions with slow frames, a slow drive and other timing on either side. Before
  `vf2_rand` 13 of 13 split, with it none of 15, through K.O.s, replays and the next round.
- The fight's code on two modelled processors, held up at random, 2026-12-24: 100 fights of 400 steps equal; without the changes
  9 of 12 split.
- Two real Saturns, 2026-12-23: START to GO takes 69 s, most of it the save.

## Open

- The copies of both fighters were not played on a real Saturn yet.
- Arcade mode in a session: a game over leads to the title; the ending after a clear was not looked at.
- The movie runs inside one step, so nothing is sent while it plays.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in a match: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
