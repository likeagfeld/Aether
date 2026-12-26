# Sega Rally Championship Plus: two players online, each with a full screen

Disc: Sega Rally Championship Plus, NetLink Edition (USA) MK-81215 V1.001, Track 01 md5
cc19a4caafe2b731c9036bcf974ee6b0, 16 CD-DA tracks. The online disc is SBRALJ, match id 19DA08F9; it replaces the one made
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
.text2 before it, so it loads at 0x06008000 and starts at 0x06009000 as ever. RALLY_IP.BIN grows from 0xF00 to 0x2000
bytes, the hook in its tail; its last jump (a literal at 0xE28) goes to hook_boot.

## Memory

Nothing in the race program refers to 0x06003000-0x06008FFF (the network library's place). Hook 0x06003000-0x06003FF7 and
0x06008000-0x06008FFF, bss 0x06004000, the shared save 0x06006000-0x060073EB, mailbox 0x06003FF8/0x06003FFC.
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
  bit 1 and the cars' marks (+0xCE, 1 on the other car) at any step. A watcher keeps the car it showed last.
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

Not done: a real Saturn, the RALLYPLUS save's records on screen, cars set up in CAR SETTINGS, the other courses.
