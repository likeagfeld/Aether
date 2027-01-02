# Fighting Vipers (USA): two players online

Disc: Fighting Vipers (USA) (6S) MK-81041 V2.000, Redump, Track 01 md5 34aa336b0a11b0b29c54ef4e9573c814, 16 audio tracks.
The online disc is SBFV; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

The disc as at home from the title on, for two. START of either player pauses both. Options, records and unlocks are the host's,
from the shared save. Replays can't be saved in a session: the game is told the memory is full.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py fv, rig/twocon.py fv)
/usr/bin/python3 -I mkfv.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_mkfv && /usr/bin/python3 prove_fail.py
FV_CUE="SRC.cue" /usr/bin/python3 -m unittest test_mkfv test_hook     # with the retail disc; test_hook needs the rig's build
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder FV/ (`patches/common/disclayout.py`), and its 180 files
are listed in the new root too, which the game reads (its table holds 256). `mkfv.py` lists what it changes in AAFV.BIN, the
program, and in BACKUP.BIN, the fresh save. FVIP.BIN is the game's IP at 0x2000 bytes with the hook behind it.

## Memory

- AAFV.BIN at 0x06004000, its variables 0x06090760-0x0609D7E3. No program names 0x0609D7E4-0x060A3FFF: the shared save is there,
  at 0x0609E000.
- The character select is a program of its own, SELEPROG.BIN, in the picture chip's memory (0x05C78000), loaded once at the boot.
  BACKUP.BIN (0x00200000) holds the fresh save and the save menu.
- The hook is in the IP's tail from 0x06002E40, its variables at 0x06002270.

## The game and the hook

- **One step a pass of the main loop** (0x0602262E), in place of its pad update. Lockstep starts at the title. Loads have none.
- **The pads**: eight places read the library's records, two of them in the character select; in a session they see two of
  ours, filled from the shared pads.
- **Random numbers**: slRandom only, set from the room's value and drawn once a step, not once per wait for the drive.
- **The vblank count** paces blinking and some draws in 19 places: in a session it is the step's.
- **"Is the picture drawn?"** (0x06037A4C) steers the fight's camera: each console says in a spare bit of its pad when it is not,
  and all act on it together.
- No attract movie, and play time stands still, in a session.
- **Leaving works during a load**: the vblank watches this console's pad (`hook_vbl`) once 20 fields went by without a step. A
  write to backup RAM is never cut short; the leave comes after it.
- A+B+C+START is the game's own reset (0x060228F0); in a session it leaves instead.
- The code multiplies, so the hook is built with `-mhitachi`, which keeps MACH and MACL.

### The slave SH-2

The engine is Fighters Megamix' (its notes tell how work is handed over). In a fight the second processor runs player 2 beside
player 1, and four things could end differently on two consoles. `mkfv.py` changes the program for each, so offline too:

- **Random numbers** were drawn by both processors at once: the second has its own row now (`common/fightcode.py`). Only one
  stance, Honey's, draws there.
- **Player 2's hit spheres and walls** were not waited for: the first processor does them now.
- **The hit test** let both write the hits by column: the first makes them whole after the wait.
- **Each fighter's step read the other in mid-step** (head, position): both are copied just before, and each step gets the
  other's copy (`common/apart.py`). The copies lie in the heap of a developers' menu, 0x0606A61C-0x0606C61B, which nothing
  else uses.

Left alone: a list of picture work both fill (0x06068EE8) and the sound queue's order. No effect on the fight.

## Saves and unlocks

- `FVIPER_MAST`, 0xC10 bytes: options, records, unlocks. The online disc uses `FVIPER_ON`, so the retail save is never touched.
  The host's is kept in memory for the whole session; only the host's console writes back.
- **Everything known is open in a fresh save**: Mahler, B.M., Kumachan and a fourth bit the game sets itself (+0x80), and the two
  counts that add OPTION lines (+0x48, +0xAF0). What the fourth bit and those lines show is not known.
- Without any save the game shows its message before the title, on each console for itself.

## Runs

- Two emulated consoles, 2026-12-22: 3,000 steps with a fight, equal; leaves 30 fields into a 355-field load, gone 3 fields
  after the press began.
- The fight's code on two modelled processors, held up at random: 48 fights of 400 steps equal.
- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.
- There START to GO takes 37 s, a good part of it the save.

## Open

- Not played in a session: arcade, team and training mode, replays, the ending.
- The poster gallery's flags (+0x100 to +0x14D) are as on the retail disc.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the second match: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
