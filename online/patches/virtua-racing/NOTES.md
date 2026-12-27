# Virtua Racing for two online, each player with a full screen

Disc: Time Warner Interactive's Virtua Racing (USA) T-4801H V1.000, Track 01 md5 3879222252c6cd12c5311ef9e05ec9e3, tracks 2 to
41 CD-DA. The online disc is SBVRACE, its match id in `tools/mkonline.py`.

## What a session plays

The normal game: title, menus, all modes, options, records. OPTIONS, PLAYERS, TWO PLAYERS (one player at the start, as in
the retail game), then PRACTICE: each player chooses a car with his own pad, player 1 the course, laps and drones. Each
console shows its own player on a full screen where the retail game splits it, with one player's dials, radar and texts.
ARCADE and GRAND PRIX are for one player: player 1 drives, everybody sees it. START of either player pauses.

From the start all ten courses are in ARCADE, the Grand Prix car can be chosen, and CUSTOM GAME has the line for driving
the courses the other way round.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py vrac)
/usr/bin/python3 -I mkvr.py "SRC.cue" OUT
/usr/bin/python3 -m unittest test_patch
```

## Memory

`0` (116,784 bytes, 0x06010000) loads VRSRCDIR/VRCODELO (122,756 bytes) to 0x00200000; both are GCC's code. Variables to
0x06075E10, buffers above, the stack below 0x060FFFFC. The second processor (0x06011CA4) turns the last frame's list of
models into polygons and touches nothing of the game. Nothing names 0x06002000-0x0600FFFF. The hook: 0x06003000 in the IP's
tail; .late at 0x06004000, a file of its own over VRSRCDIR/CARS0000/TEMPTITL (a picture nothing reads), fetched by the
game's loader right after VRCODELO; variables 0x06006000, the session's save 0x06007000, the rig's mailbox 0x0600F000.

## The game

- 47 places wait for a vblank by setting 0x06074E96 and looking until the interrupt has cleared it. All are `mov.w @rN,r1; tst;
  bf back`: a trapa #34 in place of the branch makes each a step. Menus in 3D show a frame through 0x06012D9C instead, the race
  through its loop at 0x06012450: a step each.
- A step has a length in vblanks (0x060343A4, up to 7), which enters the physics. Every pad carries what its console's last
  step took; the longest counts for all.
- The vblank reads the pads (0x06022948), moves wheel and throttle (0x0601F47C) and all clocks (0x06074EE8-F0, F7C) and counts
  itself (0x0601D4BC, 0x0604F338). In a session the step does all that, as often as it is long.
- Random number 0x0602C82C (0x0602B4B4), the session's seed at the start. LOADING's letters draw some in the vblank: put back.
- 0x00209500: course, +2 players (0 a demo, 1, 2), +6 mode (1 ARCADE, 2 GRAND PRIX, 3 PRACTICE), +8 course, +10 car. 0x0601D06C:
  two views. 0x0602F040: 64 bytes a player (camera, car, view). Cars 0x0604E5C0, 204 bytes each: x, y, z, the turns, +32
  speed, +96 what it is (0x00C00000 a player's).

## The view

0x0601D06C is read in some 80 places. What draws, or sets a race's picture up, gets hook_two, always 0 (two_hi, two_lo in
hook.c, written in memory by a session alone); the rules keep the real one. Both players' cameras (0x06018074) and passes over
the scene (0x0601B124) run on every console in their order: a pass leaves each car's distance behind, and by it the drones
drive more or less exactly. The other's models are taken off the list again. Dials, radar and texts are player 1's: ours
stands in his place (0x0602F040, the times) while they are drawn.

## Movies and the save

A movie is a program of its own at 0x06078000 with its own vblank. It takes steps without ever waiting for one, and ends at the
step where START of any player, or everybody's end, comes round (hook_film_task).

The records and options are VRONLINE_00 (0x950 bytes, the retail one is VRRECORD_00) through patches/common/lssave.h, renamed
in memory by a session alone. The five Grand Prix saves (_01 to _05) stay out of a session: never there, and written nowhere,
though the game says it saved. A session's console is an American one for the menus, whatever it is.

## Tried (2026-12-26, emulator only)

- Two consoles, one drive 300 ms slower, 19,000 steps: a race for two on Amazon Falls (four laps, both cars driven by the game's
  own driver from the start lights on), RESULT 1st on one console and 2nd on the other, names, ranking, the menus and a second
  whole race: no desync. Only the hook's check, 6 bits every fourth step, covers that run to its end.
- The same up to the second race's car menu without a delay, 10,800 steps: the memory of players, cars, times, records and
  menus equal at each, but for the picture chip's registers (left out since).
- A course's movie to its end with one drive 300 ms slower, and one ended by player 2's START: the race starts on both together.
- Title, demos and rankings, 2,200 steps; ARCADE and PRACTICE for one player, a pause by either player.

- One player gone (an idle pad) from the car menu on: the race ends, RESULT, names, ranking, his car menu and into the second race,
  12,500 steps, no desync. In a menu, after 30 seconds without a button, his pad is the other player's (idle).
- Random presses in the menus, three times 9,000 steps with one drive 150 ms slower: no desync, no stop.
- Without a session: title, menus and an ARCADE race on one console, like the retail disc.
- The finished disc in a room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), both driving on Amazon Falls,
  6,600 steps: the watcher in for player 2 at step 4609 and back at 5409, with his car and place; 0 desyncs, equal digests, all back
  in the room by A+B+C+Start in 9 to 14 s.
- Player 2's line cut (id 54511DA7, `--cut`), once in a race for two at step 3600 and once in OPTIONS at RECORDS: back on its room
  screens by itself after 15 s, the other two play on, 0 desyncs.

## Where it stands / next

**Open: one stop, not explained.** In the first room of the finished disc, one of three consoles (player 1's, the host) stood still
for good in OPTIONS, some 40 steps after UP had moved the marker to RECORDS: no step, no vblank handler either (A+B+C+Start did
nothing), the trophy not drawn yet. It didn't come back: in 14 more rooms, three of them with 80 such moves for each console, and
in about 60 moves on two compared consoles. Read without a find: the vblank handler and the drive command it gives there
(0x06029DD4). ~/sblab/vr/hunt.sh repeats a room and saves both players' stacks when no step comes for 40 seconds.

Not tried: PRESS B FOR REPLAY after a race for two, drones in a race for two, a wheel, other courses, a Grand Prix, records read
again in the next session, seat 1 given up in play, an uneven line, a full memory, real Saturns.
