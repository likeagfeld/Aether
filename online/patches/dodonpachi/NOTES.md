# DoDonPachi (Japan): two players online

Disc: DoDonPachi (Japan) T-14419G V1.002, Redump, Track 01 md5 52a1db1f0a2f60b8dc19e96a0ef39203, 12 audio tracks.
The online disc is SBDDP; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read from its code
unless a line says otherwise.

## What a session plays

The arcade game for two at the same time in its horizontal form; player 2 joins with START at any time. Options are the
host's, from the shared save. **The vertical game is offline only**: it is another program (01ABCDEF.BIN), so OPTION's
switch to it does nothing in a session.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py ddp, rig/twocon.py ddp)
/usr/bin/python3 -I mkddp.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_ddp && /usr/bin/python3 prove_fail.py
DDP_CUE="SRC.cue" /usr/bin/python3 -m unittest test_ddp test_hook     # with the retail disc; test_hook needs both builds
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder DD/ (`patches/common/disclayout.py`). `mkddp.py`
lists each changed word of 01AAAAAA.BIN and why. DDIP.BIN is the game's IP grown from 0x127C to 0x2000 bytes with the hook
behind it. The game knows its files by their number in the folder, so DD/ keeps the retail order.

## Memory

- The first program, 00AAAAAA.BIN, checks the save, plays the Atlus movie and loads the game, 01AAAAAA.BIN, over itself
  (0x06004000, through a stub at 0x00200000).
- The game's variables are 0x060AAC10-0x060C3D8C. It clears nothing above them, nor low RAM, so `hook_main` clears both in
  a session: the movie leaves something else there on every console.
- The hook is in the IP's tail from 0x06003300 (the IP's own code works below it). Its variables and the save are in the IP's
  security code, 0x06002100-0x060024FF; the game writes a word at 0x06002500. Aether's cheats (0x06002580) and return code
  (0x06002800-0x06002D47) are above.

## The game and the hook

- **One step a pass of the main loop** (0x0601F3D6), before the state machine 0x0601F9B0. Lockstep starts at its first pass:
  each console plays its own movie before.
- **Background reads** (flag 0x060BB400) hold back stages and bosses until this console's drive is done. `hook_poll` finishes
  a read in the step that first asks for it. Stage starts read whole files, with no step.
- **Random numbers**: a table with a one-byte index at 0x06016370, the same on every console at load; a session sets it from
  the room's value. slRandom runs, but no game code reads it.
- **The check** adds up both players' work (0x060C0040) but for one byte each, +0x1D: the number of the sound channel a held
  shot got from this console's sound driver.
- A+B+C+START is the game's own reset (0x060230C0); in a session it leaves instead.
- No clock is read, no game code runs in an interrupt, and the second processor does Sega's library work only.

### Pad read

The game has no pad routine: 28 places read the library's records (0x06005954, 0x18 bytes a pad) themselves. All go through
`hook_per`, which in a session points at two records of ours, filled from the shared pads as the library's own update
(0x060084BA) would. Player 1 is record 0; player 2 is the record 0x060BFD30 names, set to 1 in a session.

## Saves and unlocks

- `DODONPACHIS`, 0x1C0 bytes: options and rankings. The online disc uses `DODONPAC_ON`, so the retail save is never touched.
- Read at boot and before a game, written when OPTION is left and after a ranking. Without a save every console starts with
  the same options.
- The first program checks its own backup RAM before the session starts and may ask to format it, as at home.
- **Nothing is locked.**

## Runs

- Two emulated consoles, one with a slower drive, 2026-12-24: 12,000 steps; all 3,000 checks equal.
- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.

## Open

- The vertical game online would need the same words at 01ABCDEF.BIN's addresses, and more room for the hook.
- The later stages and the ending with a slower drive.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in stage 1: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
