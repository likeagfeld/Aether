# Sega Worldwide Soccer 98: two to four players online, the whole game

Disc: Sega Worldwide Soccer 98 (Japan) GS-9187 V1.002, Track 01 md5 263d0a334783501de0d6606b1a42658d, 5 CD-DA tracks. The
online disc is SBWWS, match id C3199A15 (two players only: 835BB211); it replaces the one that played over the disc's own online mode. None of Sega's
network code runs: the disc's network library, browser and front end are in no directory of the online disc, and the
game's calls of the library go to the hook.

## What a session plays

The normal game, as with no call up: friendly match (1P against 2P, both together against the computer), club
exhibition, cup, league, penalties, player edit, options. All players share the picture, as at home. With three or four in
the session the friendly match's list is the one the game shows with a multitap: 1P+2P against 3P, 1P against 2P+3P, 1P+2P
against 3P+4P. The game packs the connected pads into its records in order, so the hook gives it as many as there are
seats.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py wws)
/usr/bin/python3 -I mkwws.py "SRC.cue" OUT                            # tools/mkonline.py SBWWS SRC.cue OUT does it all
```

## Memory

Hook 0x06003000-0x06003FF7, bss from 0x06004000, the session's empty backup RAM 0x06004600-0x060050FF: the network
library's place, free up to AKERNEL.BIN (0x06005100), which stays in memory and loads the overlays (*.PRG, 0x06020000).
The game's own IP keeps its interrupt stubs at 0x06002E60-0x06002EFF. The library's table of calls is at 0x06002F80,
mailbox 0x06003FF8/0x06003FFC.

## The hook

- The step is hook_pads, in place of the kernel's pad code (0x0600DE48), once a pass of its main loop, 60 a second in the
  menus and 30 in a match. That code then reads plain pads the hook made, one a seat: the last seat's is
  number 15 of the kernel's 30 (port 2), the others 0 to 2 (port 1).
- "Is the file in?" (0x0600ED2C) is asked once a picture, and the game goes on when it is: in a session hook_loaded waits
  there, so no step depends on a drive.
- The library's call in every vblank (0x06002FDC) watches for A+B+C+Start and reads the line. The kernel makes it only
  with a call up: the byte it looks at (0x0600D8E8) is hook_one, always 1.
- The game's own reset by A+B+C+Start (0x0600DA4C) would act on every console: off in a session.
- A match gives its second processor nine jobs a picture (0x0604A94A) and skipped them when it was still busy: in a
  session the first processor waits instead. Waiting for the whole of the work would cost a quarter of the speed.
- Rain: both processors add splashes to one list of 16 and drew a random number only when there was room, so the game's
  random numbers went apart within a minute of a wet match. The splashes have numbers of their own (hook_splash).
- A session starts with the normal options and no saved cups or players: its backup RAM is an empty one in memory
  (patches/common/lssave.h), and nothing is written to the console's own.

## Runs (emulator, 2026-12-25)

- Two consoles, one drive 300 ms slower, one console sent nothing in 5% of the fields: 18,000 steps, a wet first half with a goal and
  its replay, half-time and into the second half: random numbers and both pads equal at every check. 7,000 steps each with
  three other kinds of timing: equal. Before the two fixes for the second processor a wet match broke within a minute.
- A room of three with the helper, 6,000 steps: the third console took seat 2 at step 3804, gave it back at 4201, took
  seat 1 at 4603, gave it back at 5001, all in the first half. No difference on any console, and all three came back to
  the room by A+B+C+Start.
- 2026-12-26, four seats on two consoles, one drive 300 ms slower, one console sent nothing in 5% of the fields: 1P+2P
  against 3P+4P, 9,000 steps, a goal in the first half: random numbers and all four pads equal at 2,250 checks.
- A room of three with the helper, all playing, 14400 line at 15 ms, Adaptive: 1P+2P against 3P, 6,000 steps; seats 2 and 3
  trade places at step 3809 and back at 4401. Digests equal, 0 desyncs, all back in the room by A+B+C+Start.
- Not tried: a real Saturn; four real consoles; cup, league, penalties, player edit; a second half to its end.

## What of the disc's own network mode runs

- **Runs:** none of its game path. The matches are the normal ones for one picture; "is a call up?" is answered with no.
- **Used:** one place in the kernel, its call of the library in every vblank (0x06002FDC), which is ours now.
- **Not on the disc:** the network library with the modem code, the dialling, the browser and the front end. The kernel's branches for a
  running call are still in AKERNEL.BIN and never taken.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Not run and no new id yet: no image that Redump lists is here to build the disc from.
