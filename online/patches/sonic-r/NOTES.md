# Sonic R: races for two to five online, each player with a full screen

Disc: Sonic R (USA, Brazil) MK-81800 V1.000, Redump, Track 01 md5 8874c43a33afb9e6799b531a387c02f2, with CD-DA tracks.
The online disc is SBSONR, match id 824C4DCA (97D81060 before the lost call's fix), a new game: the retail one has no online play, only a race for two on a
split screen.

## What a session plays

The whole game from its title on. Each console shows its own runner on a full screen, as the game draws a race for one, with
the map, the places, its own rings and times.

GRAND PRIX is the race for two to five: each seat has a runner, the computer the free ones, also one whose player left or
pressed nothing for 17 seconds of the race, until they press something.
- Characters: one seat after the other works the cursor, which shows its number; one that is taken buzzes, B goes back one.
  After 15 seconds without a press the seat gets the first free character.
- The race ends when every person is through, at the latest 45 seconds after the first (LATE in hook.c). Who is through sees
  the next person still racing, and the computer runs their runner on.
- All five at the finish with their places, then each console its own times. Player 1 chooses RETRY or EXIT; REPLAY can't be
  chosen, as the game keeps player 1's pad alone.
- Left out: the duel after five coins and the credits after a win on the fifth course, which know player 1 only.
- The records are player 1's. The race can be paused by player 1 alone.

2 PLAYER is the game's own race for two, on any course the host has open, and the balloon game, with its own WIN or LOSE;
seats 3 to 5 and a watcher see player 1's view, or the seat they had last. The other modes for one player: player 1 plays,
everybody watches.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py sonr)
/usr/bin/python3 -I mksonr.py "SRC.cue" OUT                           # tools/mkonline.py SBSONR SRC.cue OUT does it all
```

## Memory

Hook .text 0x06003480-0x06003FF7, the tail of the game's IP (its own variables reach 0x06003467). .more, .text2 and .tail are on
the disc behind 0.BIN. .more stays where it is loaded, 0x0603C898-0x0603D183: from there on courses are unpacked. hook_boot
copies the others over the IP, which has run by then: .text2 to 0x06002100-0x060027FF, the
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
- The Grand Prix of people (hook_me and what follows it in hook.c). Runners 2 to 5 go through 0x06033798 and 0x06035274,
  which give a person's runner to the pad routine 0x0602D5B8 instead. The camera and the display read hook_me, the test for
  the race's end hook_ender. A console has one camera, its own, so only its own view is calculated.
- The game prepares runners 2 to 5 for the computer (0x06033220), not runner 1: hook_race copies those values, or runner 1
  stands still at the first wall once the computer has him.
- The results are made for runner 1. hook_results puts our own runner's times in his record; hook_table lets the game enter
  player 1's in the records first and undoes what ours changed.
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
- Grand Prix, two consoles, more seats by script, compared at every step: three people from the character select over the race
  and the finish to the results, 1,674 steps; the race after RETRY, 1,600; five seats, one person through and one standing at
  the start, over the 45 seconds to the results, 2,325; 1,050 steps on each of the four other courses; two seats nobody
  answers for and one whose player stops, 2,002. No difference. The race for two again: 2,902.
- What differs there: each console's camera, the floor search it makes, the sounds it hears, and the results page.
- Three rooms of three with the helper, modelled 14400 line at 15 ms, Adaptive, each console playing: 9,600, 11,400 and 13,800
  steps, two of them a Grand Prix of three real laps to its end, one on into the race after RETRY; seats 2 and 3 traded places
  in the first. The final code once more, 4,200 steps with a swap. No difference on any console; all came back to the room.
- Not tried: a real Saturn; more than three consoles; a Grand Prix to its end on another course than the first.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id 824C4DCA, rig/swaproom.py --cut) in the character screen: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. There is no room for it: 8 bytes of the hook's place are left. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
