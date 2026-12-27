# Virtua Fighter Remix: two players online, the whole game

Disc: Virtua Fighter Remix for SegaNet (Japan) GS-7103 V1.000, Track 01 md5 2f477a8f8d5b156c14bf2278ffa69370, 18 CD-DA
tracks. The online disc is SBVFR, its match id in `tools/mkonline.py`; it replaces the one that played over the disc's own online mode,
which was made from another dump (Track 01 md5 f205e50169703a8a00adc8d54717f73c, not at hand). None of Sega's network
code runs: the disc's network library, browser and front end are in no directory of the online disc, and the game's
calls of the library go to the hook.

## What a session plays

The normal game: title, arcade (the second player joins with START), versus, options, CONTINUE, ranking. The SegaNet disc
showed only the character select and one versus match, then left for its network menu, but the program still holds the
whole game and runs it when no call is up (0x060714F3 not 2). Both players share the picture, as at home.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py vfr)
/usr/bin/python3 -I mkvfr.py "SRC.cue" OUT                            # tools/mkonline.py SBVFR SRC.cue OUT does it all
```

## Memory

Hook 0x06003000-0x06003FF7, bss from 0x06004000, the session's empty backup RAM 0x06004800-0x060067FF: the network
library's place, free up to the main program, DEMO/AVF.BIN, at 0x06006800. The library's table of calls is at 0x06002F80,
mailbox 0x06003FF8/0x06003FFC. The game's state number is 0x060A0E80 (its functions: 0x06013F94), the clock 0x060A0E98,
the fighters' records at *0x060A0E58 and *0x060A0E5C.

## The hook

- The step is hook_step in place of the game's exchange (0x06010CA0), once a pass of the main loop, 30 a second. It
  writes both players' pads at 0x0604B9C8 and 0x0604B9D4; without a session those come from this console's two ports.
- The library's call in every vblank (0x06002FDC) watches for A+B+C+Start and reads the line.
- 0x06002FA4 answers 1, no call: 0 would leave the game, 2 start the versus match alone.
- After GAME OVER the call that left for the network menu (0x060168C8) is taken out: the game goes on to the ranking and
  its title.
- The game's own soft reset by A+B+C+Start (0x06013EBC) would leave on every console when one pad has it: passed by.
- A session starts with the normal settings and the ranking of a new game: its backup RAM is an empty one in memory
  (patches/common/lssave.h), and nothing is written to the console's own.

## Runs (emulator, 2026-12-25)

- Two consoles, the main program's data and low RAM compared at every step, one drive 300 ms slower: 12,000 steps from
  arcade with the second player joining, GAME OVER and the title's round of demos, and 9,000 from versus with CONTINUE and
  the ranking. Equal but for each console's own drive state, picture buffer and vblank counts, and the load buffer
  (0x0029A000-0x002FCFFF), which is filled in the background and is ready some steps sooner on the faster drive.
- A room of three with the helper, 5,004 steps: the third console took seat 2 at step 701, gave it back at 1001, took
  seat 1 at 1300, gave it back at 1701, all within a versus match; then GAME OVER, the title and the next match. No
  difference on any console, and all three came back to the room by A+B+C+Start.
- Not tried: a real Saturn.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Not run and no new id yet: no image that Redump lists is here to build the disc from.
