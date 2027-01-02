# Death Tank Zwei: two to seven players online

Disc: Duke Nukem 3D (USA) MK-81071 V1.018, Redump, Track 01 md5 653f4d65c053e2f5b44ab1bd09ceb69a, 22 audio tracks. The game is
`DUKE/BONUS.BIN` with its two data files; Duke starts it from its menu once it is unlocked. The online disc is SBTANK and never
runs Duke; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns, a MiSTer and emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

The whole game for up to seven: a seat is the same tank on every console. A player joins by pressing A on the join screen; who
does not has no tank. A+B+C+START leaves here, so the game's own self-destruct on those buttons does not work; a hook built with
`LEAVE=1` leaves on X+Y+Z+START instead.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py dt, rig/twocon.py dt)
/usr/bin/python3 -I mkdt.py "SRC.cue" OUT [--plain]                   # --plain: boots straight into the game, one console
DT_CUE="SRC.cue" /usr/bin/python3 -m unittest test_hook test_save     # test_hook needs the retail disc and the rig's build
```

## The disc

`mkdt.py` writes a new Track 01 with Death Tank alone, in the folder TANK/; the game looks in the folder it was booted from.
TANKIP.BIN is Duke's IP at 0x2000 bytes with the hook behind it. **Duke's audio tracks must stay**: a round starts only once
track 21 plays, and with no such track the game waits for ever.

## Memory

- BONUS.BIN at 0x06004000, its variables to 0x060E5AC7, its own heap in low RAM (0x00200000-0x002257FF). Above 0x060E5AC8
  nothing was touched in a battle of seven (emulator); the shared save is there, at 0x060FE000.
- The hook is in the IP's tail from 0x06002E40, its variables at 0x06002200.

## The game and the hook

- **One step a frame wait** (0x06025DD0), which every loop calls. Lockstep starts at the title's first one: before it each
  console reads its save and files.
- **The pads**: the vblank-out reads them every field; in a session it only takes this console's, and the step runs the game's
  own read (0x06004020) once on two six-player taps we make up: seats 1 to 6 on port 1, seat 7 on port 2.
- **The title takes START only once the drive has reported PAUSE** (0x060175F8): in a session the hook reports it at once.
- **Random numbers**: a table of 4096 words with an index at 0x06031F3C, set from the room's value; the retail game always starts
  at 0.
- PLAY GAME waits for track 21 without a step (0x060094E6).
- The second processor draws smoke into its own picture during a round; no game code reads it.
- The opening of a battle is timed in fields: pictures can be a pixel or two apart there, nothing else.

## Saves and unlocks

- `_DEATHTANK_`, 0xC80 bytes: the statistics page, 100 names. The online disc uses `DEATHTNK_ON`, so the retail save is never
  touched. Read at the boot, written after a game's final results; only the host's console writes back.
- **Nothing is locked** in the game itself. The seventh tank needs a seventh player.

## Runs

- Seven seats with a MiSTer, two emulated consoles and four modelled ones, 2026-11-27: 87,000 steps in 25 minutes and 67,000 in
  15, no split; players and games were changed from the room's page.
- Four emulated consoles on modelled modem lines, 2026-11-27: 57,000 steps at 60 a second, no split.
- Two real Saturns, 2026-12-23: START to GO takes 35 s, a good part of it the save.

## Open

- A round can stall when the last tanks stand on ground dug flat and nobody can finish the others. No round timer was seen.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in a round: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
