# Blast Chamber (USA): two to four players online

Disc: Blast Chamber (USA) T-13003H V1.000, Redump, Track 01 md5 7491d990e6160c58d076c9c248aa9214, 22 audio tracks.
The online disc is SBBLAST; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read
from its code unless a line says otherwise.

## What a session plays

The game's own mode for four on a tap, one player a console. A player joins by pressing A. START of anyone skips a movie for all,
the three at the start included.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py bc, rig/twocon.py bc)
/usr/bin/python3 -I mkbc.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_bc && /usr/bin/python3 prove_fail.py
BC_CUE="SRC.cue" /usr/bin/python3 -m unittest test_bc                 # with the retail disc
```

## The disc

Every retail file and folder of Track 01 stays; the retail root becomes the folder BC/. **The game keeps only the first 40
records of the root**, so its own 35 follow right after `0` and ours come last; with ours first it lost its sounds. 1STPROG.BIN,
the program, gets part of the hook in the free end of its last sector. BCIP.BIN is the game's IP at 0x2000 bytes with the rest.

## Memory

- 1STPROG.BIN at 0x06004000; 2NDPROG.BIN (menus, movies) at 0x00200100, loaded once.
- The hook is in the IP's tail from 0x06003480 and, copied by `hook_boot`, over the IP's own code at 0x06002D50; both are nearly
  full. The shared save is at 0x06002000, the variables at 0x060023C0. Aether's return code at 0x06002800-0x06002D47 lies
  between them and must stay.
- The rig's mailbox is 0x06001400.

## The game and the hook

- **One step a frame**, after the frame's slSynch: 20 a second in a match, 30 at the title, 60 in menus. The scores wait on the
  vblank count instead; a menu waiting for a released button and the pause take a step for every pass. Loads have none.
- **Lockstep starts at the first movie**, about 12 s after power-on.
- **The clock** NOW (0x0606A074), which every timer and the match read, came from the vblank count: a long frame moved it
  ahead on one console. In a session it moves by the frame's nominal length.
- **Random numbers**: the C library's rand(), never seeded; a session seeds it from the room's value.
- **No attract** in a session: the menus' idle count never runs out.
- **Movies** go through one place (0x0020A9A2). A step is taken only when the shared pads are in, at most one a field, so a movie
  never waits; when a console's movie ends it steps on until all have ended. A wait asks again every half second, because
  messages get lost in the load before a movie.
- The second processor runs 11 jobs in a match; six runs with other timing showed no effect.
- Every way out the game has (its reset on A+B+C+START, the quit entries, errors, the lid) is a leave in a session.

### The pads

Seven places read Sega's table of pads. In a session they see ours: each seat a digital pad on a tap, filled from the shared pads.

**Before the first movie the game checks port 1** and stands still at "CONNECT CONTROL PAD TO PORT 1" or "UNSUPPORTED PERIPHERAL"
with a 3D pad in analog mode. So a session's table is there from the moment 2NDPROG.BIN is loaded, and every console passes. A 3D
pad plays in either mode with its D-pad and buttons. Without a session the disc is as strict as the retail one.

## Saves and unlocks

- `BLASTCHAMBR`, 0x390 bytes: options and solo levels. The online disc uses `BLASTCH_ON`, so the retail save is never touched. It
  is read from the LOAD screen only; only the host's console writes back.
- Every chamber is open in the games for several. Only Solo Survivor locks some.

## Runs

- Two emulated consoles, 2026-12-22: 6,000 steps with a whole match for four, the scores and the save screen, no split. Movies
  were skipped by either seat, not skipped at all, and run with a slow drive and lost messages: always left at one step.
- Two emulated consoles through two helpers, 2026-12-24: over 1,200 checks each in Adaptive and Per player, all equal.
- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.
- The same day one stood at "CONNECT CONTROL PAD" with a 3D pad. Fixed since, tried on the emulator only.

## Open

- A whole match on real Saturns, and a tap plugged in there.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in a match: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
