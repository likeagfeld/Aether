# Shadows of the Tusk: two players online, the whole game

Disc: Shadows of the Tusk (Japan) T-14319G V1.001, Track 01 md5 f474b0c3418a7516a77ad05ab7ee6ba2, 1 CD-DA track. The
online disc is SBTUSK, match id 36E81D84; it replaces the one that played over the disc's own online mode. None of the
retail network code runs: the disc's network library, browser and front end are in no directory of the online disc, and
the game's calls of the library go to the hook. The item for it in the Duel menu stays grey.

## What a session plays

The normal game from its first menu on (a session skips the title, as the game's own network play does): players and
decks, edit, profiles, the story, practice, and Duel > Versus. In Versus pad 1 picks its ante, then pad 2 its own player,
deck and ante; the game refuses the same deck twice, so make two players first (New Player, a name, B, B), which pad 1
does. Both players see the whole board and every menu, as at home. Everything but Versus is played with pad 1, or with
the pad the game's own Environment > Player names.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py tusk)
/usr/bin/python3 -I mktusk.py "SRC.cue" OUT                           # tools/mkonline.py SBTUSK SRC.cue OUT does it all
```

## Memory

Hook 0x06003000-0x06003FF7, bss from 0x06004000, the session's empty backup RAM 0x06004800-0x0600524B: the network
library's place, free up to 0.BIN (0x06006000), which stays in memory and loads the programs (0x06020000) one at a time:
TITLE, ED (menus), PROFILE, ALL (the story), SYOUKANN (summonings), SL (the duel). The library's table of calls is at
0x06002F80, mailbox 0x06003FF8/0x06003FFC. The rig's mailbox is at 0x06005800.

## The hook

- Menus and duel: the step is hook_pads_ed / hook_pads_sl, in place of their pad code (0x060212C0), once a picture, 60 a
  second. That code then reads two plain pads the hook made, records 0 and 15 of SGL's table.
- Both ask once a picture whether a file is in (0x06021A00) and go on meanwhile: in a session hook_loaded waits there.
- SGL draws a random number at every picture, also while 0.BIN loads a program: the number of the last step is put back
  at the next program's first step.
- The story, the profiles and the summonings are not SGL programs. They read the pad, draw a random number and move
  things in the vblank, from a table of calls: in a session the step makes those calls, at each wait for a picture.
  The story's scrolling picture goes by the number of vblanks (0x0603020C): in a session, of steps.
- The library's call in every vblank (0x06002FDC) watches for A+B+C+Start and reads the line. The menus and the duel make
  it only with a call up: game_vblank (0x0602B3A8) is in place always. While 0.BIN loads, hook_pads_load makes it.
- A+B+C+Start takes the game back to its title: in a session no program sees Start with A, B and C.
- A session starts with no players: its backup RAM is an empty one in memory (patches/common/lssave.h), one file of 2,592
  bytes, and nothing is written to the console's own.

## Runs (emulator, 2026-12-25)

- Two consoles, one drive 300 ms slower, memory compared at every step: 20,000 steps of the story and its first duel,
  9,000 of two new players and a Versus duel, 9,000 of the profiles: equal. 24,000 steps with random buttons, a Versus
  duel given up, a summoning and a duel against the computer among them: random numbers and pads equal at every check.
- A room of three with the helper, 7,000 steps: in a Versus duel the third console took seat 2 at step 3904, gave it back
  at 4302, took seat 1 at 4700, gave it back at 5101. No difference on any console, and all three came back to the room
  by A+B+C+Start.
- Not tried: a real Saturn; a duel to a leader's death; the story past its first duel; Ante.
