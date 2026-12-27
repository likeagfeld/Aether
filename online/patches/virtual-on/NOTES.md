# Virtual-On: two players online, each with a full screen

Disc: Virtual-On, NetLink Edition (USA) MK-81072 V1.004, Track 01 md5 66469c33475be07f8d905c79aff49df9, 26 CD-DA tracks.
The online disc is SBVON, match id E6B04577 (AE90C495 before the lost call's fix); it replaces the one that played over the Japanese disc's own online mode.
None of Sega's network code runs: the disc's network library, browser and front end are in no directory of the online
disc, and the game's calls of the library go to the hook.

## The disc's two games

`VO/` is the network game: 0.BIN (0x06007600) starts it, 0TITLE.MFD (packed, 0x0604F000) asks the library whether a call
is up, VOX.BIN (0x06010E00) is the game: machine select, the settings (key type, stage, time limit, match points), the
fight with the replay, each console drawing its own robot from behind over the whole screen, the total with CONTINUE.
`VO2/` is the normal game with arcade, split screen versus and records; VO/1.BIN (0x06004000) starts it when no call is
up. An online session runs the network game alone: arcade and the records are for one player. Started without a session
the disc plays the normal game.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py von)
/usr/bin/python3 -I mkvon.py "SRC.cue" OUT                            # tools/mkonline.py SBVON SRC.cue OUT does it all
```

## Memory (the network game)

Hook 0x06003000-0x06003FF7, bss 0x06004000: the network library's place (to 0x06005291; the game uses 0x06005300 on).
The library's table of calls is at 0x06002F00, mailbox 0x06003FF8/0x06003FFC, Aether's stub 0x06002800-0x06002D47. The
game's block is at 0x0603E000: +0x194 its state, +0x260 its pictures, +0x470 whose robot this console shows.

## The hook: the library's calls

| Entry | Call | Ours |
|---|---|---|
| 0x06002F1C | once a picture: our pad and the robots' distance up, both players' pads (player 1's first) and distances back | the step; the distances go into the check on the wire |
| 0x06002F24 | is a call up? | 2, yes, in a session |
| 0x06002F40 | the random numbers' start | the session's seed |
| 0x06002F5C | every field | the pad's A+B+C+Start, and the line is read |
| 0x06002F78 | the end, after NO at CONTINUE | the game starts afresh at the machine select, the session goes on |
| the rest | join, leave, faults, results | answer 0 |

- The game leaves its call for every load and joins again after it, so no step depends on a drive.
- The game's own trade of settings at its start (0x06012392) is hook_config: the settings of a game with no save, the
  same on every console, so a Twin Stick can't be chosen and no save is read into a session.
- Whose robot: the helper says which seat the console plays (lsnet LS_PLACE), also after a live swap; the game reads
  +0x470 in every picture. A watcher keeps the robot it showed last.
- The message after NO said that the network menu comes next: its call (0x06016444) is taken out.
- hook_boot clears the drive's "disc changed" flag, still up after our loader.

## Runs (emulator, 2026-12-25)

- Two consoles, every step's game state compared: five matches with CONTINUE, 13,251 steps, no difference; also with one
  console's drive 300 ms slower, with the view traded during a fight, and with NO at CONTINUE.
- A room of three with the helper, 6,501 steps: the third console took seat 2 from the watcher's place at step 1007, gave
  it back at 1304, took seat 1 at 1608, gave it back at 1904. No difference on any console, each showed the robot of the
  seat it held, NO led back to the machine select, and all three came back to the room by A+B+C+Start.
- Not tried: a real Saturn.

## What of the disc's own network mode runs

- **Runs:** the network game itself, VOX.BIN: its machine select, settings, fight loop, result and CONTINUE, and its picture of the
  own robot on the whole screen. 0.BIN and 0TITLE.MFD, which start it, run too.
- **Replaced:** its calls of the network library. Five are ours (the table above), all others answer 0.
- **Not on the disc:** the network library with the modem code, the dialling, the browser and the front end. The message that announces
  the network menu after NO is taken out.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): what would play on is the network game, which nobody feeds any more. Seen on the disc before (AE90C495, line cut
in a fight): the robot stood still and A+B+C+Start did nothing.
Tried 2026-12-26 with the fix (id E6B04577, rig/swaproom.py --cut) in a fight: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. Not for lack of room (1368 bytes are left): the call was never put into this hook's vblank. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
