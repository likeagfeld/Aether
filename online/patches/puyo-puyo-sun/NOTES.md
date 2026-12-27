# Puyo Puyo Sun: two players online, the whole game

Disc: Puyo Puyo Sun for SegaNet (Japan) GS-7111 V1.005, Track 01 md5 09074d619ccc5d7a115f7d3d4f1127f4, one CD-DA track;
the music is streamed from data. The online disc is SBPUYO, its match id in `tools/mkonline.py`; it replaces the one that played over the
disc's own online mode. None of Sega's network code runs: the disc's network library, browser and front end are in no
directory of the online disc, and the game's calls of the library go to the hook.

## The disc's two games

`P3XB/0` (0x06006000) asks the library whether a call is up and loads `P3L.BIN`, the normal game (0x06020000, SGL 2.1),
or `P3N.BIN`, the network game. A session runs the normal one, both fields on one screen as at home. Its mode menu had
been cut to endless play and options for this edition; one player and two players are still there whole, with
characters, rules, levels and the story, and the menu has them back: two-player versus is the entry it opens on.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py puyo)
/usr/bin/python3 -I mkpuyo.py "SRC.cue" OUT                           # tools/mkonline.py SBPUYO SRC.cue OUT does it all
```

## Memory

Hook 0x06003000-0x06003FF7, bss from 0x06004000, the session's empty backup RAM 0x06004800-0x06005FFF: the network
library's place, free up to P3XB/0. The library's table of calls is at 0x06002F80, mailbox 0x06003FF8/0x06003FFC.

## The hook (all addresses in P3L.BIN)

- The step is hook_frame, in place of the slSynch of the game's frame function (0x06044538), just before it reads the
  pads, 60 a second. The pads come from a table of the hook's (hook_per).
- The loader (0x06041084, 0x060412C0) calls the same frame function as often as its own drive needs: there it is
  hook_load, slSynch alone, so no step depends on a drive.
- Every slSynch (0x060289F2) draws a random number: synch_step puts the state back for every one after the first since a
  step. The game's own random numbers (0x060B0ED0) start from a fixed value and move with the game alone.
- The films (0x06040260) are played by the clock and the drive: none in a session.
- The game's soft reset by A+B+C+Start (0x0604458E) would act on every console when one pad has it: passed by.
- The mode menu is a script (its choice is variable 0xF2, 0x060B702C): the checks that stopped it at entry 2 ask for
  entry 0 again, and hook_menu makes the pictures of the two entries that had none.
- A session starts with the normal options: its backup RAM is an empty one in memory (patches/common/lssave.h), and
  nothing is written to the console's own.

## Runs (emulator, 2026-12-25)

- Two consoles, one drive 300 ms slower: 9,000 steps of versus with rounds, the pause and CONTINUE. Both random states
  and both pads were equal at every check on the wire. The game's memory, compared whole at the first round's start
  (step 1150), differed only in the sound and stream libraries' own state; later steps were not compared whole.
- A room of three with the helper, 8,000 steps: the third console took seat 2 at step 1503, gave it back at 1924, took
  seat 1 at 2523, gave it back at 3120; then the match to GAME OVER and back at the title. No difference on any console,
  and all three came back to the room by A+B+C+Start.
- Not tried: a real Saturn; one player's story and the endless mode past their first minute.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Not run and no new id yet: no image that Redump lists is here to build the disc from.
