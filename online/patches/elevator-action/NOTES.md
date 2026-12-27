# Elevator Action Returns: two players online

Disc: Elevator Action^2 - Returns (Japan) T-19903G V1.002, Redump, Track 01 md5 b3ef66f9cbc8b007560c4a5d11c69aed, 27 audio tracks.
The online disc is SBELEV, its match id in `tools/mkonline.py`.

**State: plays in step on emulated consoles, also the online disc in a room (Runs, below). No real Saturn yet.** Each finding says where it comes from:
[R] read in the program, [H] a host test (`test_patch.py`, `test_hook.py`), [E] an emulator run.

## What a session plays

The disc as at home: logos, opening, title, GAME START, OPTION, and the first Elevator Action (third line of the title). Nothing is
skipped, there is no mode of ours.
- Elevator Action Returns has two players at the same time [R]. Who presses START on GAME START plays; the other joins with START at any
  time while he has credits (0x06005B72, 0x060059B4), except near the end of the last mission, as at home. Six missions.
- The first Elevator Action (task 0x0604472C) is on this disc as a second game, for one player: its title has GAME START, OPTION and
  EXIT only, and the game reads pad 1 (0x0604CAA0); pad 2 can only leave and help enter a name [R]. In a session player 1 plays it, player
  2 watches.
- No other game and no film files on the disc: the opening is drawn by the program (0x06018BCE).

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py elev, rig/lsharness.py elev)
/usr/bin/python3 -I mkelev.py "SRC.cue" OUT [--plain]
/usr/bin/python3 -m unittest test_patch
ELEV_BIN=AAAAAAAA.BIN /usr/bin/python3 -m unittest test_hook          # needs the rig's build; the retail file for the save's test
```

## Memory [R]

- AAAAAAAA.BIN, the whole program, at 0x06004000-0x060F0CD0, its last variables to 0x060F11FB. Assembler for the game, with SBL (GFS,
  CDC, PER, sound) and a little C (0x06050448-0x06051278) under it. Nothing else is ever loaded as program.
- Main stack from 0x06004000 down; 16 tasks with 0x400 bytes each at 0x060A1168. The backup library at 0x060F2000 (work 0x060F6000), later
  a mission's map there, to 0x060FFE55 at most (mission 3). Low RAM is full: 0x00200000-0x002FFFC8.
- The game never names 0x06002800-0x06002D47 and loads nothing there: Aether's return code stays.
- The hook lies behind the program and is loaded with it (969,937 to about 977,000 bytes): code at 0x060F1200, hook_boot at 0x060F2000 (a
  map's place, used once), which copies the rest to 0x06002D48, under the main stack. That went down to 0x06003D60 in the runs and has 3 KB.
  Variables and the session's save at 0x06002100. The rig's mailbox is 0x060FFE60, behind the longest map.

## The game and the hook

- **One loop** (0x060040EC) for everything: wait for a vblank (0x0600841C, copies to video memory meanwhile), pads, scroll and colours,
  random number, all tasks once (0x060089A0), drive, sound, files. A task gives way with 0x06008CBC. Everything counts these passes; no
  clock, field count, beam or drawing status is asked anywhere [R].
- The step is the loop's one PER_GetPer (0x0606F850, called at 0x06050E96), in the menus, both games and the opening alike. It answers with
  two plain pads. A late step is waited for before the loop waits for its vblank (hook_vsync), while the old picture stands.
- **Files read in the background** (list 0x06007B70, one file 0x060504CC, state 0x0609EAB5): the logos, the opening, the title, a mission's
  start and mission 6, halfway through, go on when this console's drive is done. In a session they ask G.loading. A pad's three free bits
  say, while a read is out, "that one is done here" (its number, 1-6) or "not yet" (7); at the step where everybody's say so all go on. A
  seat that says nothing for 120 steps has left. START on the title drops a read (0x060506B2). A read with 0x06007B06 stands still: no step.
- **Three waits while the drive seeks** (state 0x060C98FC is 4), before and after a mission's first music (0x060278D4, 0x06028D76,
  0x06028DC6): the same bits, G.seek, begun by the yield in them (hook_yield).
- hook_boot changes those places only in a session (SESSION in hook.c, checked by mkelev.py). Music and sounds are told what to do and never
  asked, so they need nothing.
- **Random numbers**: one generator, 0x060A5860, x * 7 + 5, once a pass and 106 callers; starts from 0 in the file. A session starts it
  from the room's value.
- **Second processor**: never started. **Movies**: none.
- Mono or stereo is each console's setting (0x06050D76): in a session everybody's AUDIO line starts at STEREO.
- **Leave**: A+B+C+START at every vblank-in, also in a read. The game uses these itself: in play they go to the title (0x06007598,
  0x0604CB54, 0x0604B3E0), on the title they leave the disc (0x060046F2). In a session X+Y+Z+START does the first; on the title it does nothing.
- The vblank's handler runs on a stack of its own: it interrupts the tasks' small ones.
- A lost call goes back to the room by itself (LS_DROP_RESETS).

## Saves

ELEVATOR_ON, 250 bytes (the retail one is ELEVATOR_AC): ten scores for each game, the options, and at +0xF3 whether the first Elevator
Action is open. Through patches/common/lssave.h. With no save the game shows nothing and leaves RECORD at OFF: it writes one only once
somebody sets RECORD to ON in OPTION, as at home [R, H]. With RECORD ON it writes after OPTION and after a game.

UNLOCK, three bytes of the file: the first Elevator Action is on the title (0x0609FD12, retail: after the ending, or a code), SUB WEAPON and
GRENADE STOCK are in OPTION (0x0609FD11, retail: a code, never saved), PLAYER STOCK, GAME SPEED and SOUND SWITCH in the first game's own
OPTION (0x060C5FE4, the same). Characters and missions are not locked [R]. Not opened: the makers'
DEBUG and ROUND SELECT (0x0609FD10), which no code in the program turns on, and 8 credits for 4 with C+R+Z+L held at GAME START, which works
as at home.

## Diagnostics that are off

- Freeze reporter (ls_stuck): on. Its line has no pc, sr or pr: the tasks, what the drive is asked for, the files out, the mission.
- First-split recorder: none on the disc. The helper logs the first step whose check word differs; rig/twocon.py finds where it comes from.
- Failed-allocation audit: none; the game allocates nothing. A copy that finds no free place says CHR, SPR TRANS or SPR MELT ERROR.

## Runs (emulator, 2026-12-27, the plain disc, rig/twocon.py)

Two consoles, one drive 300 ms slower on every seek. Compared at every held step: the program's variables, the mission's map, low RAM;
ELEV_NOISE says what is left out (the vblank's flags, copies to video memory still to do, the tasks' stacks, the libraries of drive,
backup RAM and pads, the sound driver), and the places files go to while one is on its way. No difference and no hang in any of these:
- 16,005 steps, 5% of the fields empty on both: logos, opening, title, OPTION with RECORD on (the host's save is written), a game for two in
  mission 1, continue run out, ranking, GAME OVER, opening, title, a second game with player 2 joining in play.
- 16,005 steps: a game for two through the start of all six missions, about 1,300 steps of play in each and 3,600 in the last. The rig called the
  missions' ends (060A10F8 = 1), nobody played one to its end. 17,004 steps the same way from mission 1 into 2, idle there.
- 6,605 steps: the first Elevator Action from the title, a game, player 2's X+Y+Z+START back to its menu, its title again. Before the hook moved
  (below) also 16,005 steps with its OPTION, demos and ranking.
- 5,005 steps, nobody pressing: logos, opening, title, the demo (before the hook moved).
- One console, its own pad: 2,900 steps from the opening into mission 1, each pad that went up the one pressed. A+B+C+START leaves in play
  and under NOW LOADING after 8 fields; pressed and let go in the first read, where no step runs, after 69.

Found by the runs: the hook's second part first lay at 0x060FF600, where mission 3's map ends up: one console stopped at that mission's start.
- The online disc (D1FF0866) in a room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), 4,100 steps into mission 1: the
  watcher in for player 2 at 2600 and back at 3401; then player 2's line cut at 4102: back in the room by itself after 15 s. 0 desyncs,
  equal digests, the others back in the room by A+B+C+Start in 9 to 14 s.

## Where it stands / next

- Not run: a session with a save from before, mission 6's read while playing (at map place 0xA38 the game stops
  with WAIT if it isn't done, 0x06004E14), the bosses, the ending, name entry, X+Y+Z+START in Elevator Action Returns, without a session,
  the 3D pad in analog mode (sent as a plain pad by reading), a real Saturn.
- The copies to video memory are done in the time left before the vblank: a console that is often late may show pictures late. It can't
  touch the game [R]; nothing of it was seen.
