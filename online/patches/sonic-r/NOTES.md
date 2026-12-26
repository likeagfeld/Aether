# Sonic R: races for two online, each player with a full screen

Disc: Sonic R (USA, Brazil) MK-81800 V1.000, Redump, Track 01 md5 8874c43a33afb9e6799b531a387c02f2, with CD-DA tracks.
The online disc is SBSONR, match id 168AF5D0, a new game: the retail one has no online play, only a race for two on a
split screen.

## What a session plays

The whole game from its title on, both players' pads as the first and second pad. 2 PLAYER starts a race for two on any
course the host has open; the balloon game too. Each console shows its own runner on a full screen, as the game draws a
race for one, with the map, the two places, its own rings, times and balloons, and its own WIN or LOSE; a watcher sees
the view of the seat it had last, or player 1's. The results, RETRY and EXIT are the game's. The modes for one player work too: player 1 plays, everybody
watches.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py sonr)
/usr/bin/python3 -I mksonr.py "SRC.cue" OUT                           # tools/mkonline.py SBSONR SRC.cue OUT does it all
```

## Memory

Hook .text 0x06003480-0x06003FF7, the tail of the game's IP (its own variables reach 0x06003467). .text2 and .tail are on
the disc behind 0.BIN; hook_boot copies them over the IP, which has run by then: .text2 to 0x06002100-0x060027FF, the
save, bss and .tail from 0x06002D48 to 0x060033FF. Between them is Aether's reset stub. Mailbox 0x06003FF8/0x06003FFC,
the rig's 0x06002800.

## The hook

- The step is the end of a pass of any of the game's loops (0x060184E4), menus and loading too: 30 a second in a race.
- The game reads its pads at every vblank-out (0x0601E728), a 3D pad's stick as directions; in a session it finds the
  step's pads there and both pads connected.
- A race for two asks one variable (0x0600B174) everywhere. What draws, and what sets a race's screen up, asks hook_two
  instead (VIEW), which says "one player" in a session; the rules, the cameras' turns and the results keep the game's own.
- draw() makes the picture: our view first, whole, as for one player. The second view's pass runs too, at half height,
  and what it drew is dropped: the second processor takes the pads and moves both cameras in it.
- The background's lines for two whole views run past their table: only ours are made (hook_lines, hook_back).
- 0x0602A3B0 counts turns and timers and belongs in the second pass alone.
- The display (0x060279F8) counts in each runner's record, so both runners are shown each time, ours last.
- The save (336 bytes: characters, courses, records) is the host's in a session, under a name of its own.
- A fresh save, and a file erased in LOAD DATA, starts with the five hidden runners, Super Sonic and the fifth course
  open (hook_fresh, hook_erase): byte 1 of a file is the runners (0x3F), byte 3 the courses won (0x0F opens the fifth). The
  emeralds are still to be collected. A save made before keeps what it has.

## Runs (emulator, 2026-12-26)

- Two consoles, random presses: the race's memory compared at each of 2,400 steps over a race, its end (the lap set by
  hand), WIN and LOSE, the results, EXIT, the menus and the next race: no difference. The runners' records every fourth
  step: 3,600 steps of one race, RETRY, the first four courses and the balloon game (600 steps each): no difference.
- What differs is of the picture alone: a runner's place on the screen and whether it is on it, the shown count.
- A room of three with the helper, 5,400 steps, a race for two from step 1,700: the third console took seat 2 at step
  2607, gave it back at 3200, took seat 1 at 3803, gave it back at 4401, the view with the seat. No difference on any
  console, and all three came back to the room by A+B+C+Start.
- Two consoles without a save: Metal Sonic against Egg Robo on the fifth course, 5,000 steps compared from the character
  select on: no difference.
- Not tried: a real Saturn; a race run to its real end.
