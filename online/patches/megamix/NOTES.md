# Fighters Megamix (USA): two players online

Disc: Fighters Megamix (USA) (RE) MK-81073 V1.004, Redump, Track 01 md5 ce4bfcd83a6efdba045d0ced146b9fa4, 41 audio tracks.
The online disc is SBMEGA; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns, a MiSTer and emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

The disc as at home from the title on, for two: 1P VS 2P, and one player against the computer. Options, game type and unlocks are
the host's, from the shared save.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py mega, rig/twocon.py mega)
/usr/bin/python3 -I mkfm.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_mkfm && /usr/bin/python3 prove_fail.py
FM_CUE="SRC.cue" /usr/bin/python3 -m unittest test_hook               # needs the retail disc and the rig's build
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder FM/ (`patches/common/disclayout.py`), and its 8 files
are listed in the new root too, **right after `0`**: the game reads only the first 12 records there, and without FMM_DATA.DAT
among them it leaves for the CD player. `mkfm.py` lists what it changes in 1ST_READ.DAT, the program, and in BUP_DATA.DAT, the
fresh save. FMIP.BIN is the game's IP at 0x2000 bytes with the hook behind it.

## Memory

- 1ST_READ.DAT at 0x06004000, its variables 0x0608F820-0x0609DD2F; it clears only those, so `hook_boot` clears the rest.
- The hook is in the IP's tail from 0x06002E40, right under the shared save at 0x06003A58, and is nearly full. Its variables are
  at 0x06002200.

## The game and the hook

- **One step a pass of the main loop** (0x0602007A), in place of its pad update. Lockstep starts at the title. Loads have none.
- **The pads**: the hook writes both players' blocks (0x060948D0) and answers for the port types and "is a pad there", so
  player 2 needs no second pad anywhere.
- **Random numbers**: slRandom only, set from the room's value and drawn once a step, not once per wait for the drive.
- **The vblank count** paces menus and the character select in 21 places: in a session it is the step's in all but one,
  0x06014990, a sound command's time limit.
- **"Is the picture drawn?"** (0x0603A45C) steers the fight's camera: each console says in bit 0 of its pad when it is not, and
  all act on it together. It never changed the fight itself.
- **A failed disc read** is tried 64 times more in a session before the game leaves for the CD player. An open lid always leaves.
- No attract movie, and play time stands still, in a session.
- A+B+C+START is the game's own reset (0x0602035A); in a session it leaves instead.
- No hook code runs in an interrupt, so it is built without `-mhitachi`. If any ever does, it needs it: the game keeps MACL
  across calls in over 2,000 places.

### The slave SH-2

Sega's library hands work over through a list; the second processor looks at it only now and then, so a job starts at another
moment on every console. slSynch waits for the list to be empty. In a fight:

| Handed over at | What | How it is kept equal |
|---|---|---|
| 0x0600D226 | player 2's step, beside player 1's | its own random numbers; each step gets a copy of the other fighter |
| 0x06004A76, 0x0601F5EA | player 2's hit spheres and walls | nobody waited for them: the first processor does them now |
| 0x06007C14, 0x06007D1A | halves of the hit test | each goes on with its own rows; the first makes the hits by column whole after the wait |
| 0x06017FAA, 0x0601854C | player 2 in a replay | its own random numbers; his pose follows the other's head of a step ago |
| four more | hair, effects, drawing | nothing the step reads |

`mkfm.py` makes these changes in the program (`common/fightcode.py`, `common/apart.py`), so offline too. The copies lie in the heap
of a developers' menu, 0x0606C770-0x0606E76F: **the start-up clears that heap, so its fill was cut down to the first 0x4C0
bytes** (0x0600CCA8); before that the first online step hung. Left alone: which voice is chosen at 0x06014CDC.

## Saves and unlocks

- `FIGHTERS_MM`, 0x574 bytes: options and unlocks, without a sum. The online disc uses `FIGHTERS_ON`, so the retail save is never
  touched. The host's is kept in memory for the whole session; only the host's console writes back. Saved when Options are
  left and after matches.
- **Everything is open in a fresh save**: all fighters (+0xA8), all option lines (+0x102), all nine courses (+0x104) and four more
  flags (+0x185 to +0x188).

## Runs

- A MiSTer and an emulated console, 2026-11-24: 100,000, 124,000 and 131,000 steps with 8 to 16 matches each, no split; seats
  were traded ten times from the room's page.
- The fight's code on two modelled processors, held up at random, 2026-12-24: 72 fights of 400 steps equal; without the copies 1
  of 12 split.
- Real Saturns, 2026-12-14: played, with everything open (first release test).

## Open

- One split in November's runs, in a match against the computer, was never explained. The four changes for the second
  processor came later.
- In a load the MiSTer once stood still while the other console went on; the core was suspected.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in a match: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
