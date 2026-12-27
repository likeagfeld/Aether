# Sega Rally Championship Plus: two to four players online, each with a full screen

Disc: Sega Rally Championship Plus, NetLink Edition (USA) MK-81215 V1.001, Track 01 md5
8d7cce7bb1d6f2744c0ee68593527c86, 16 CD-DA tracks. The online disc is SBRALJ, match id 77759515 (6001E306: without L and R for watchers; 4B57DD4E: for two only); it replaces the one made
from Sega Rally Championship Plus (Japan), which played over that disc's own online mode. None of Sega's network code
runs: the disc's network library, browser and front end are in no directory of the online disc, the race program's
start-up no longer asks the library how it was launched, and its exchange routines return at once.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py ral)
/usr/bin/python3 -I mkra.py "SRC.cue" OUT                             # tools/mkonline.py SBRALJ SRC.cue OUT does it all
```

## The disc

The retail root is the browser's; the race program is a folder of it, RALLY/ (198 files), started through RALLY_IP.BIN.
The online root names RALLY/ and our own entries alone. The program finds its files by the boot directory (0x06000CCC
byte 1, 0x06000CCE the folder's record number), which our launcher sets. 0RALLY.DAT goes to new sectors with the hook's
.text2 before it, so it loads at 0x06007000 and starts at 0x06009000 as ever. RALLY_IP.BIN grows from 0xF00 to 0x2000
bytes, the hook in its tail; its last jump (a literal at 0xE28) goes to hook_boot.

## Memory

Nothing in the race program refers to 0x06003000-0x06008FFF (the network library's place). Hook 0x06003000-0x06003FF7 and
0x06007000-0x06008FFF, bss 0x06004000, the shared save 0x06005C00-0x06006FEB, mailbox 0x06003FF8/0x06003FFC.
0x06002800-0x06002D47 is Aether's stub.

## The hook

- The step is the game's three frame waits (0x0600A62C, 0x0600A63C, 0x0600A650): every loop goes through one. A race
  steps 30 times a second, the menus 60.
- Pads: 0x060AA990, 20 bytes a player (held, pressed, pressed so far, id, X Y R L). The vblank's own read (0x0600AF08) is
  replaced: in a session our pad is only kept for the step. 4 bytes a pad go over the line: the button word, then for a
  3D pad 7 bits of wheel and 5 of each trigger. The game's own routine (0x0600AFB8) fills each player's record.
- The race: the game has a race type for two consoles (mode 0x060AA860 = 12), each drawing its own car. A two player
  battle (mode 10) is switched to it when the race loads (0x0601B14C) or starts (0x0601631C, a restart) and back when it
  ends (0x060165CE), so the menus, the result and the next race are the normal game's. NET (0x060AAB1C) is 0x11 then: bit
  0 turns the exchange routines off, bit 4 says the cars don't read pads themselves (hook_exchange does it, with the
  game's 0x0600E320), bit 1 names the car this console shows.
- Whose car: the helper says which seat the console plays (lsnet LS_PLACE), also after a live swap. show_car() moves NET
  bit 1 and the cars' marks (+0xCE, 1 on the other car) at any step. A watcher starts with player 1's car or the one it had
  last, and goes through the cars with L and R (ls_view), past players who left.
- Pause: the online race type has none. While both cars race the hook sets the game's own "may pause" bit (0x060AA803
  bit 6) and takes player 2's START as the split screen's code does, so NO / YES / RESTART work as in the normal game.
- The title's demo waits for the drive once (literal 0x06013F00): a session stays in that step until it is ready. Every
  other read is waited for without a step.
- Save: RALLYPLS_ON (0x13C0 bytes, the retail one is RALLYPLUS_0), through patches/common/lssave.h. In a session the game
  sees the built-in device alone and no other save, so no replays on a cartridge.
- Lakeside and the Stratos are open from the start: bits 1 and 2 of 0x060C2062, which the save keeps. The save's loader
  (0x06038A60) sets both, so a save made before has them too.
- hook_boot clears the drive's "disc changed" flag, still up after our loader: the game would leave for the BIOS.
- The check: the cars' first 0xA8 bytes (position, speed, state), both pads and the race's frame count. From +0xAC on the
  car blocks (0x060B0000, 0x060B0600) also hold what is drawn from the own view.

## The computer's cars (cars.h, page.h)

- COMPUTER CARS, OFF, ON or ARCADE (below), is the last page of the battle's menu for two or three, in a session only. OFF is what a session
  starts with; the choice stays until it is changed. TIME LAG never has them: its menu ends before that page. It is SLOWER CAR BOOST's page once more; its title is made from letters
  of the menu's other titles, in the cells of DELAYED START, which gets its own back before it is shown again.
- They are the arcade race's own cars, routines and speeds, by the course and the difficulty of the options: six ahead on
  the Desert and the Forest, three ahead and two behind in the Mountain, four behind on Lakeside. Six is the most that fits.
- They live at 0x060B0C00-0x060B23FF, 0x400 bytes each, free in a race for two. A step (0x0600FCC8) reads the car's own
  block, the course's line (its address at 0x060B02B8), the two cars next to it (+0x154, +0x158) and whether player 1 has
  started (0x060B000A): no random numbers, no clock, no view. It has four ways to calculate a car, by how near it
  is (+0x104); the arcade race goes by the own view there, here the nearer of the two players decides.
- The arcade race does the rest for player 1 alone, with lists in the second car's memory (0x06012530, 0x0601299C). cars.h
  does it for both: the start, the order on the course, hits between two of them, places. A hit pushes the player's car
  (0x06012234), not the computer's, as in the arcade race.
- What is drawn from the own view only touches +0x194 and on in a car's block; the rig compares what is before.
- POSITION: 1 + the computer's cars ahead + the other player if he is ahead. The race is over when the first of the two is
  through, as in the plain battle; both places stay on the screen until the result, which names winner and loser of the two.

## ARCADE (arcade.h)

- The third choice on COMPUTER CARS: Desert, Forest, Mountain, and Lakeside after a first place in the Mountain, one lap or
  three each as in the options (0x060C4A3B), whatever course and laps the menu was left on. DELAYED START does not count.
- Each race is the battle's, with the arcade race's clock for each player at his car's +0x534 (seconds << 8 | steps; the
  battle's one clock 0x0601A190 is off): the seconds of the start, a lap and a checkpoint from the game's table (0x002995C0,
  by the difficulty in the options, 0x060C4A3A). At 0 the engine stops; a car that still rolls over a checkpoint or the goal
  goes on, as in the arcade race.
- The battle ends for both when the first is through. Here the end's screen (0x06019490) waits until each is through or has
  come to a stop (+0xF5 8 or 10): the first one sees his car at the goal, one whose time was up sees the other drive. The two don't touch then.
- One of them through is enough: hook_next stands in place of the battle's result (0x0603E8F4, the pointer at 0x0600C870),
  counts the course up and starts the scene that loads a race. The seconds left go over for the one who is through; the
  other starts with the new course's alone. Both start from the place of the better one of those who are through, 16 race.
- After the last course the battle's result: a course a row (dashes for one that was not made) and the total, winner is who
  made more courses, then the shorter total. The game's own credits and record page don't come.
- RESTART starts the course again with the seconds it began with; EXIT leaves the run.

## Three and four people (more.h)

An extra: with two in the session none of it runs. All of it goes over loops, T.n cars.

- **Cars.** The third and fourth are complete cars of the game at 0x060B0C00 and 0x060B1200. At the start the game sets up its
  second car once more for each, with that player's choice. A step reads its settings by the car's address (0x0600EEAA,
  more_tune); they lie at 0x060A91A0 on, the times at the lines from 0x060A9340 on (LINES).
- **View.** View, screen and sound name two cars by address (113 routines). A console that shows the third or the fourth puts
  that block in the second place while it draws and back before anything counts (place2). What the start and the end change in
  the second place (routine, +0x0A, +0xF5) goes to the real second car.
- **Race.** Steps after the two others' (hook_joined), hits pair by pair (0x06012064), places by lap, part and way, boost by the
  distance to the first, the gap to the car next to one's own at the same line. The battle ends when all but one are through or
  the time is up, ARCADE when nobody drives any more. One at the goal is in nobody's way.
- **Menu.** After SLOWER CAR BOOST each further player picks car and gears with his own pad (PLAYER 3, PLAYER 4), then with three
  COMPUTER CARS. DELAYED START is left out and the cursor goes past TIME LAG: both know two players. Four have no COMPUTER
  CARS: there is no room for them.
- **Nobody waits for one who left:** in a menu or a pause the others' pads count for one who has not pressed for 900 steps.
- **Result.** The third's and fourth's times stand beside the first two's, 1st to 4th over each; WINNER and LOSER are the first
  two's.
- **Room for code.** .text3 (0x06027B80) and .text4 (0x06026CF0) lie over the program's own online result and lobby; why nobody
  reaches them is in the commit "4.6 KB of room". The save moved to 0x06005C00.

## Runs (emulator)

rig/twocon.py: two consoles, every step held, both cars and both pads compared (lsharness.py RAL_LOGIC less what is drawn
from the own view):

| Run | Result |
|---|---|
| title, demo, menus, a 3 lap race, result, menus, second race, player 2 on a 3D pad, one drive 400 ms slower a seek, 12,002 steps | 0 differences |
| player 1 pauses and goes on, player 2 restarts, player 2 exits, one drive 200 ms slower, 4,302 steps | 0 differences |
| the same demo without hook_drive | differs from step 56 |

rig/swaproom.py: a room of three, each with its own helper, modelled 14400 line at 15 ms, Adaptive: 12,002 steps, a whole
race, result, second race; the watcher in for player 2 and back, for player 1 and back; 0 desyncs, all digests equal.
Everyone back on the room screens 9 to 14 s after A+B+C+Start.

2026-12-26, all open: Stratos against Delta on Lakeside from the car select over the whole race to the result, 12,000 steps,
0 differences. The rig now leaves out a car's +0x5A8 to +0x5C7 too: the digits of the lap gap on the own screen.

2026-12-26, three and four people (rig/twocon.py ral3 --seats 3, ral4 --seats 4; every held step all cars, pads and the
computer's cars, pictures of both consoles; the further players driven by a script. By hand, alike on both consoles: laps or
seconds added, a car that got stuck put back on the road):

| Run | Result |
|---|---|
| three, seats 2 and 3 shown, one drive 300 ms slower: menu, race, result, menu, into the second race, 6,500 held | 0 differences |
| four, seats 1 and 4 shown, the same, 6,900 held; seats 2 and 3 shown, one drive 300 ms slower, 6,700 held | 0 differences |
| three: pause and go on, RESTART by the third, EXIT by the second, 2,000 held | 0 differences |
| three, the third never presses a button: the menu goes on without him, 2,300 held | 0 differences |
| three with the computer's cars, seats 2 and 3 shown: race, result, menu, 5,900 held | 0 differences |
| three in ARCADE, one drive 300 ms slower, Desert (a player without time to spare) and Forest, 9,100 held | 0 differences |
| three, the third first: YOU WIN on his console, YOU LOSE on the first's, the result, 5,400 held; four, the second first, the time up after him, 2,600 held | 0 differences |
| three in ARCADE to TIME IS UP in Forest, the result with three columns, the menu, 6,700 held | 0 differences |

The race for two on this build against the one before (47226970), the same script, 24, 24 and 38 dumps of 0x060AA000 to
0x060B25FF (cars, pads, marks, the computer's cars) at the same held steps: battle to the result and the menu, 5,100 held;
computer cars the same, 5,100; ARCADE over Desert and Forest to TIME IS UP in the Mountain, 9,100. Equal but for two bytes of
the pad library's own address (0x060AA98B, 0x060AA98F; which of its two buffers it is in) and, in four dumps, bytes of the
sound's queue (0x060AAA35-0x060AAA66).

Work of a step with everyone within 20 units, in percent of two fields, by each SH-2's timer (two fields measured 29,910 of
29,916 ticks), the first processor's average / 95 % / most, then the second's:

| | first | second |
|---|---|---|
| two, seat 1 / 2 | 42, 58, 63 / 47, 64, 69 | 30, 46, 50 / 33, 48, 52 |
| three, seat 1 / 3 | 48, 70, 79 / 53, 69, 81 | 27, 47, 49 / 27, 45, 48 |
| three with five computer cars, seat 1 / 3 | 51, 67, 74 / 60, 77, 81 | 33, 52, 59 / 36, 50, 55 |
| four, seat 1 / 2 | 54, 70, 80 / 50, 64, 69 | 34, 51, 58 / 34, 48, 52 |
| four, seat 3 / 4 (4 sees the other three before him) | 41, 69, 72 / 61, 81, 88 | 18, 44, 48 / 34, 52, 56 |

Four hold 30 pictures a second on the emulator: 430 steps not held, each two fields.

YOU WIN and YOU LOSE are drawn at the race's start for the seat shown then (T.words remembers which). After a live swap in the
race the word is picked for the seat shown at the end; race_out sets the game's own value back, the result reads the winner
from it.

Battle for two to the result and the menu, the seats traded at step 2,300: 4,000 held steps, 0 differences between the
consoles; against 47226970 the same but for the word (0x060AA868) and the pad library's address in 25 dumps.

A call lost while a step waits takes the console back to the room (LS_DROP_RESETS): before, its car kept the last buttons. No
code here waits for the line outside ls_wait; the two waits in more.h are the game's own for the second processor.

Not done with more than two: a real Saturn (the time above all), a room with live swaps, courses other than Desert and Forest,
5 laps, Lakeside in ARCADE, the sound (not listened to), a player who leaves in the race (his car stands, the time ends it).

2026-12-26, the computer's cars (rig/twocon.py --hold: every held step both cars, both pads and 0x194 bytes of each of the
computer's cars on both consoles; pictures of both looked at):

| Run | Result |
|---|---|
| Desert, 6 cars: the menu, 3 laps, player 2 wins, result, menus, a second race into lap 2, 14,500 steps, 13,500 held | 0 differences |
| the same with COMPUTER CARS off: 12,500 steps, 11,500 held | 0 differences |
| Mountain, 5 cars: until TIME IS UP in lap 3, and the car select after it, 15,390 steps, 14,390 held | 0 differences |
| Lakeside, 4 cars, player 2's laps set by hand: to the goal and YOU WIN / YOU LOSE, 1,800 held | 0 differences |
| Lakeside: pause and go on, pause and RESTART (the cars start anew), pause and EXIT, 1,200 held | 0 differences |
| Forest, 6 cars, 5 laps chosen: the first 1,100 steps of the race | 0 differences |
| Desert, 6 cars, DELAYED START of 10 seconds for player 2: the first 800 steps of the race | 0 differences |
| TIME LAG with the cars left on from before: it runs without them, 1,100 held | 0 differences |

The rig leaves out +0x130 to +0x15F of the players' cars since: the first run with player 2 through first differed there at
the goal, with and without the computer's cars. It is a matrix the goal's camera (0x06015150) writes for the own view and
the car's step (0x0600D42C) sets anew before it reads it.

2026-12-26, ARCADE (as above, plus both clocks; the scripted driver is too slow for the arcade race's times, so **seconds
were added by hand**, alike on both consoles at a held step):

| Run | Result |
|---|---|
| all four courses from the menu to the result and back in the menu, 18,600 steps, 17,600 held; 100 s added a course, the places behind the start's six cars taken away and the Mountain's cars slowed down to come in first there | 0 differences |
| Desert: player 1 (100 s added) through, player 2 (20 s taken away) not; both on Forest, player 2 with its 20 s; 9,400 steps, 8,400 held | 0 differences |
| time up for both on the Desert, nothing changed by hand: TIME IS UP, the menu, a second run; 6,000 steps, 5,000 held | 0 differences |
| time up for both in Forest (seconds set by hand): the result with one course and dashes; 4,100 held | 0 differences |
| RESTART on the Desert: 60 seconds again; 3,300 held | 0 differences |
| the plain battle once more, 3 laps, result, second race: 10,600 steps, 9,600 held; the race with computer cars, 4,000 held | 0 differences |

2026-12-26, rooms of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), the watcher in for player 2 and back,
all back in the room by A+B+C+Start in 9 to 14 s, 0 desyncs, equal digests, each console with the view of its seat:

| Room | Steps |
|---|---|
| ARCADE on the Desert, both driving, a checkpoint's seconds for each, swaps at 2813 and 3618 | 5,000 |
| ARCADE, both standing: time up, the menu, a second run; swaps at 3004 and 4000 | 6,500 |
| the race with computer cars, both standing; swaps in the race | 5,000 |

The same on the disc for up to four (6001E306), three playing: seats 2 and 3 trade
places, every console keeps a car of its own and shows it; checks of 1,566 steps the same on all three:

| Room | Steps |
|---|---|
| three playing, a race of one lap with computer cars (17 in all), swaps at 3014 and 4014, on into the menu | 5,500 |
| two playing and a watcher, the plain battle, swaps at 2406 and 3207 | 4,500 |
| four playing and a watcher, the battle on the Desert until the time is up, the menu, into a second race; the watcher in for player 4 at 3513, with his car | 12,500 |

L and R for watchers (77759515; four playing and a watcher, each console's sound recorded, 4,900 steps): R four times and L twice
in the race, each time the picture of that player's console and the car's mark; the watcher into seat 4 at 4415 shows car 4, and
who gave it up goes through the cars in his turn. 0 desyncs, equal digests. Sound, by the likeness of spectra: 8 of 10 changes are
most like the console of the player shown, 2 undecided between the seats standing and hardly driving; never silent, the music
runs on. With three playing and player 2 gone: R and L go between cars 1 and 3 only. Not listened to by anybody.

ARCADE, where it stands / next: done as asked. Not seen or tried: the result's four rows after Lakeside (the script pressed
it away), 3 laps a course, other difficulties, RESTART after the first course, a real Saturn, the
arcade race's voice at a checkpoint (left out).

Time, by the SH-2's own timer (a step of two fields measured 957,320 clocks, which is 2 x 263 lines x 1,820): the first
processor worked 45 % of a step in the plain battle (at most 67 %), 47 % with six cars (at most 74 %); 30 steps a second.

A third complete player car, physics only (a try, not in the hook): the second car's block copied to 0x060B1200 and taken
through 0x0600C984 (engine, gears, tyres, ground), 0x0600DBC0 and 0x0600DA0C every step on the first processor, with
player 2's pad. It costs 1.25 ms a step on average (35,900 clocks, 3.8 % of a step's 33.4 ms), 1.6 ms or less in 95 % of the
steps, at most 2.1 ms; same timer. It was really driving: its position and engine speed stayed the same as the second car's
over 4,160 steps on the Desert, player 1 standing still. Not measured: drawing it, hits with it, a real Saturn.

Not done: a real Saturn (the time above all), the computer's cars at other difficulties, the
RALLYPLUS save's records on screen, cars set up in CAR SETTINGS.

## What of the disc's own network mode runs

- **Runs:** its race type for two consoles (mode 12), from the scene that loads a race to its end: each console draws one car's view,
  clock and dials. The normal battle's menus lead into it and the normal battle's result comes after it.
- **Off or replaced:** its exchange routines (NET bit 0 makes them return at once) and the race loop's own exchange (0x0601B958, now
  hook_exchange, which only turns our pads into the cars' words). Its online menus and result are never entered.
- **Not on the disc:** the network library with the modem code, the dialling, the browser and the front end.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): what would play on is a race whose cars get no pads any more. Seen on the disc before (9EE6F8F9, line cut in an
ARCADE race): the car kept its last buttons, only START's EXIT menu came, A+B+C+Start did nothing.
Tried 2026-12-26 with the fix (id 4B57DD4E, rig/swaproom.py --cut) in a race of the plain battle, in one with
COMPUTER CARS and in an ARCADE race: in the room program within 10 s, the other player drives on.
