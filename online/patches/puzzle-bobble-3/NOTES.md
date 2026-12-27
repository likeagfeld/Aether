# Puzzle Bobble 3: two players online

Disc: Puzzle Bobble 3 for SegaNet (Japan) GS-7113 V1.005, Track 01 md5 249f9e028652bf784570cfd5ed4f3edb, 15 CD-DA tracks.
The online disc is SBPB3, its match id in `tools/mkonline.py`; it replaces the one that played over the disc's own online mode. None of
Sega's network code runs: the disc's network library, browser and front end are in no directory of the online disc, and
the game's calls of the library go to the hook.

## What a session plays

The disc's versus mode for two consoles: title, versus options (buttons, match points, stage level), character select,
the match with both fields on one screen, the winner, CONTINUE. This edition has no other two-player mode; its one-player
puzzle and options run when the disc is started without a session.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py pb3)
/usr/bin/python3 -I mkpb3.py "SRC.cue" OUT                            # tools/mkonline.py SBPB3 SRC.cue OUT does it all
```

## Memory

Hook 0x06003000-0x06003FF7, bss from 0x06004000: the network library's place, free up to the main program, PB3/0, at
0x06006000 (C with SGL 3). The library's table of calls is at 0x06002F80, mailbox 0x06003FF8/0x06003FFC.

## The hook

- The step is the library's exchange (0x06002F9C), which the game calls once a picture, 60 a second, in the menus and in a
  match: it returns both players' pads, player 1's first. A loading screen calls slSynch as often as its own drive
  needs, without an exchange, so no step depends on a drive.
- slSynch (0x060895E2) draws a random number each time. synch_step puts the state back for every slSynch after the first
  since a step, so a long load does not move the random numbers.
- 0x06002FA4 answers 2, linked, in a session; every other call answers 0.
- "YOU ARE PLAYER n SIDE" on the title reads hook_view: the seat the helper says this console plays (lsnet LS_PLACE).
- The game ends a match by itself after 7200 pictures without a button, after RESET, and when the drive's door opens. Each
  would end it on one console alone: all three are off.
- CONTINUE: the page about the retail service's fees and rankings is not drawn. After two YES the game says that the
  rematch is on and goes to the versus options; NO did end the call, and now does the same, so the session goes on until
  somebody leaves the room.
- No save is read or written in a session.
- 0x060B2520, from which the game takes its blinking and small animations, counted fields in the vblank: now it goes on
  by the step (the vblank counts in hook_fields), so both consoles show the same.

## Runs (emulator, 2026-12-25)

- Two consoles, every step's game state compared, one drive 300 ms slower: 9,000 steps with several matches and CONTINUE.
  The one difference is a leftover of the title's "PLAYER n SIDE", which is meant to differ.
- A room of three with the helper, 9,011 steps: the third console took seat 2 at step 1702, gave it back at 2107, took
  seat 1 at 3600, gave it back at 4000. No difference on any console, and all three came back to the room by A+B+C+Start.
- Not tried: a real Saturn.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Not run and no new id yet: no image that Redump lists is here to build the disc from.
