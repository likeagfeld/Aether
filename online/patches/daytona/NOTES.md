# Daytona USA C.C.E.: two players online, each with a full screen

Disc: Daytona USA C.C.E. NetLink Edition (USA) MK-81218 V1.000, Track 01 md5 7c17cd2cbdfbd5dbe6caff6387cdd73f, 26 CD-DA
tracks. The online disc is SBDAY, its match id in `tools/mkonline.py`; it replaces the one made from Daytona USA Circuit Edition (Japan),
which played over that disc's own online mode. None of Sega's network code runs: the disc's network library, browser and
front end are in no directory of the online disc, and every call the game would make to the library answers "none".

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py day)
/usr/bin/python3 -I mkday.py "SRC.cue" OUT                            # tools/mkonline.py SBDAY SRC.cue OUT does it all
/usr/bin/python3 -m unittest test_pads
```

## The disc

The retail root is the browser's; the game is a folder of it, DAYTONA/, started through DAYT_IP.BIN. The online root names
DAYTONA/ and our own entries alone. DAYTONA/0, the main program (0x06006100), goes to new sectors with the hook's .text2
before it, so it loads at 0x06005800. BKUP.BIN, NAME.BIN and SLCT.BIN, the programs with a backup RAM library of their
own, get its two pointers changed. DAYT_IP.BIN grows from 0xF00 to 0x2000 bytes, the hook in its tail; its last jump (a
literal at 0xE28) goes to hook_boot.

## Memory

Nothing but the library's table of pointers (0x06002F1C-0x06002F78) is used below the main program and above the stack
(0x06002000 down). Hook 0x06003000-0x06003FF7 and 0x06005800-0x060060FF, bss 0x06004000, the shared save
0x06004800-0x060057EF, mailbox 0x06003FF8/0x06003FFC. 0x06002800-0x06002D47 is Aether's stub.

## The game

One main loop (0x06006144) in the main program: the scene (0x0601AABC, 0x0601A20A picks the next: 3 SLCT, 4 RACE,
6 RESULT2P, 5 NAME, 1 BKUP, 7 ENDING), then the scene's program at 0x06028000, then the frame wait (0x06006658; fields a
frame 0x06012F52). The pads are read at every vblank-out (0x060072F4) into two records of 12 bytes at 0x060081BC, types at
0x06014170, repeat counts at 0x060142B8.

## The hook

- The step is the main loop's call of the network task (literal of 0x0601A55C), once a pass before the scene's program.
  In a session the vblank's pad read is kept for the step alone; the step fills both players' records and lets the game
  make their edges (0x06007542).
- 4 bytes a pad: the button word, then for a wheel or a 3D pad two type bits, 7 bits of wheel and 5 of each trigger.
- The race: the race program (RACE.BIN) has a mode for two consoles on a link cable (0x002FC233 = 3), each drawing its
  own car over the whole screen (0x002FC21C). A split screen race (2) is switched to it at the step that loads it
  (0x0605496D == 2) and back before the next program starts (hook_scene), so the menus, the result and the next race are the normal game's. The
  cable's exchange never runs (0x060143A3 stays 0): its records (0x06014440, 20 bytes a player) are filled from the step,
  its state (0x060143B0) says only which end of the cable we are.
- Whose car: the helper says which seat the console plays (lsnet LS_PLACE), also after a live swap; the race program
  reads 0x002FC21C at every step. A watcher keeps the car it showed last.
- The kind of pad is the car's from its set-up (0x060540FE + 6 a player, car +0x16A). When it changes in a race (another
  player in the seat) new_pad() sets the car up again with the game's own 0x06034DD8, at the same step everywhere.
- Pause, restart and exit are the cable race's own, as in the split screen; either player opens them.
- Save: DAYTONA97ON (0xFC1 bytes, the retail one is DAYTONA97_0), through patches/common/lssave.h; the built-in device
  alone, so no ghost car on a cartridge.
- hook_boot clears the drive's "disc changed" flag, still up after our loader: the vblank-in leaves for the BIOS on it.
- Every car from the start: the car screen (SLCT.BIN 0x0602ECBC) has cars 0 to 7 and as many more as 0x002FC08A says, 1 to 3
  once won or by the game's button codes, and in the save. hook_scene sets it to 3 before every program: Daytona, Uma, Uma 2.
- Each console works out both players' places (car +0x1CA) from its own car: the computer's cars before it, then who of the
  two leads. With one of those cars between the players the numbers differ. They go into a sound, the list on the screen and
  the slow car's help, which compares the two players only.
- The check: the frame count, the pads, and in a race the first 0x80 bytes of both cars (0x06052290, 0x1D8 bytes a car)
  but the word at +0x30, whose last byte is marked now and then for the car shown.

## Runs (emulator)

rig/twocon.py: two consoles, every step held, both cars and both pads compared (rig/games/daytona.py DAY_LOGIC):

| Run | Result |
|---|---|
| logos, title, menus, seven laps, player 2 on a 3D pad, one drive 300 ms slower a seek, pause and restart, the views traded twice, 13,096 steps | 0 differences but the byte +0x33 of a car, now and then |
| a whole 8 lap race, the result, the menus, a second race, 21,002 steps (the check on the wire) | 0 of 5,250 differ |
| the two kinds of pad trade seats in a race, 3,699 steps | 0 differences |
| EXIT from the pause menu, the menus, another race, 4,302 steps (the check on the wire) | 0 of 1,075 differ |

2026-12-26, all cars open: Uma 2 against Daytona from the car screen into the second lap, 4,650 steps, 0 differences.

rig/swaproom.py: a room of three, each with its own helper, modelled 14400 line at 15 ms, Adaptive: 18,500 steps, a whole
race, the result, a second race; the watcher in for player 2 and back, for player 1 and back; 0 desyncs, all digests
equal. Everyone back on the room screens 9 to 14 s after A+B+C+Start.

Not done: a real Saturn, a real 3D pad or wheel, the courses besides Three Seven Speedway, the save's records on screen.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Not run and no new id yet: no image that Redump lists is here to build the disc from.
