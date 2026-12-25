# Virtual-On: two players online, each with a full screen

Disc: Virtual-On, NetLink Edition (USA) MK-81072 V1.004, Track 01 md5 af6ff757d9fb896a8971d2a1824487bc, 26 CD-DA tracks.
The online disc is SBVON, match id AE90C495; it replaces the one that played over the Japanese disc's own online mode.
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
