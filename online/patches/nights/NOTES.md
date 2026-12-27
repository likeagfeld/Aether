# NiGHTS into Dreams: NiGHTS against Reala online, each player with a full screen

Disc: NiGHTS into Dreams... (USA) (with 3D Control Pad) MK-81020 V1.000, Redump, Track 01 md5
fed63f3007dfb6c1777a5e52dcb1fc4a, track 2 data (the movies), 23 CD-DA tracks. The online disc is SBNIGHT, match id F64DBC6E (1A85B79A before the lost call's fix).

## What a session plays

The normal game: title, diaries, dreams, options, 2P VS. In 2P VS both players play, player 1 as NiGHTS, player 2 as Reala; the
retail game splits the screen in two, here every console shows its own player's half as a full screen, a watcher the one of the
seat it watches. In the one-player dreams player 1 plays and everybody sees it. A 3D pad works as in the retail game, the stick
included. Everything is open from the start: all dreams with Twin Seeds, and 2P VS. That entry is on the diary screen, which the
game reaches once a diary exists: Z on the dream select.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py nits)
/usr/bin/python3 -I mknights.py "SRC.cue" OUT                         # tools/mkonline.py SBNIGHT SRC.cue OUT does it all
```

## The disc

Track 2 is a data track, its files' places and its sectors' own addresses count from the disc's start, so track 1 keeps its
length: everything new lies where EXTRA/16M had eight big pictures for a PC (3,608 sectors). That folder stays, empty.

## Memory

0NIGHTS (0x06004000-0x0607157B, assembler; the disc library is C) stays in memory. Between its end and 0x06073000, from where the
game clears its own, nothing is named: the hook lies there, on the disc behind the program. The game unpacks its files through
0x06002000-0x06003FFF, four sectors at a time, over Aether's return code: now two sectors through 0x06003000 (seven more places
count in blocks of four). Two courses, Spring Valley and Splash Garden, unpack moving pictures to 0x06002000-0x0600379F, and
their data files name that address: they go to 0x06063500 in the backup library's work memory, and hook_dma corrects the source.
The session's save is at 0x06002000-0x0600276B.

## The game

- GBR is 0x060FFC00 for all variables. State +0 (table 0x06004214), course +20 (7 Reala), +60 the match for two, +110 which of a
  step's two passes, +31 whose view, +752 the random number (0 at every course's start), +76 and +80 the pads.
- Objects are 96 bytes from 0x060D0000 on, five lists at 0x060FFFA0; the players' are named at 0x060F3064 and 0x060F3068.
- A play step (0x0602F104) is two pictures. One player: the first pass calculates and draws nothing, the second only draws. Two
  players: the first calculates and draws player 1's half, the second draws player 2's. "Draws nothing" is an RTS written over
  the start of eight drawing routines (0x0602F460).

## The hook

- The step is the frame wait (0x06004BAE), through the mask call at its end. Four loops wait there for this console's own
  picture or clock; those waits are no steps (hook_mask).
- While a course loads (+34), the game moves its objects and its clock in the vblank, for as long as the drive takes. In a
  session the step does it, half of it a step, with interrupts off, and the vblank's own calls do nothing (load_picture). The
  picture stands still while a file is read. Only where the main program waits for that picture's end without a step
  (0x0602EBB6, Twin Seeds) the vblank goes on with it.
- Files are waited for inside the step: the game's own loop polls them once a picture.
- Pads: the game's decoder fills arrays of 12 pads; a session's step puts its two pads there, and the game's own routine
  (0x060049B0) takes them from there at every vblank.
- Movies (PRGMOVIE, state 17) play on at each drive's own speed, a run a field as long as the bundles are in; START of anyone
  skips for all, and a console whose movie is over waits for the others.
- The save: NIGHTS_ON01 (0x740 bytes, the retail one is NIGHTS___01), through patches/common/lssave.h. The A-life file
  (12.5 KB) stays out of a session: not there, and written nowhere.
- New diaries (0x0604A8EC) have grade C everywhere: the lowest that opens Twin Seeds. Grade D does not.

## The view (show_view)

While 2P VS runs in a session, code is changed in memory and put back after it; also when the seat changes in play.
- The clip area and the centre are one player's (0x0601F0B2), no command is clipped to a half (0x0601F206, 0x0601F2C0).
- The own view's pass draws, the other draws nothing (0x0602F464), and only the own one hands its list over (0x0602F5AE).
- The own list is always built at 0x060DC000, which the vblank sends first; it sends no second one (0x06004776).
- The floor and the sky (PRG4M, 0x060C3714) take their one-player way in the own pass.
- The one-player clock and dash bar, which the split screen hid below its edge, are not drawn.
The second processor purges its cache when the code has changed (hook_second).

Each console's own, left out of the comparison: a sprite off the picture's edge flips bit 0 of its object's +30 when it is
drawn; the floor's object; the drawing lists; in Twin Seeds +60 of some objects, which keeps what a register held
(0x060C06C2).

## Runs (emulator, 2026-12-26)

- Two consoles, every step compared: title, new diary, 2P VS, a whole match to NiGHTS WIN, CONTINUE and into a second match with
  the pause in it, 7,305 steps, no difference. With a 3D pad's stick for player 1: 1,305 steps, no difference.
- One-player: Spring Valley with pauses, from the title on, 2,400 steps, no difference.
- A room of three with the helper, a 14400 line at 15 ms, Adaptive: a match to its result, 5,000 steps; the third console took
  seat 2 from the watcher's place at step 2008 and gave it back at 3221. Digests equal on all three, 0 desyncs, each showed the
  player of the seat it held, and all came back to the room by A+B+C+Start.
- One console's drive 300 ms slower: the whole match, 4,505 steps; Spring Valley, 2,399; Twin Seeds, 3,203. No difference.
  Before load_picture the match started apart that way.
- Not tried: a real Saturn; seat 1 given up in play; the other dreams, movies in and after them, the credits; a save shared in
  a room.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id F64DBC6E, rig/swaproom.py --cut) in a match: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. Not for lack of room (1352 bytes are left): the call was never put into this hook's vblank. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
