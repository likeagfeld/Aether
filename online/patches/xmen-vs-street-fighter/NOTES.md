# X-Men vs. Street Fighter: two players online, with the 4 MB RAM cartridge

Disc: X-Men vs. Street Fighter (Japan) (3M) T-1226G V1.002, Redump, Track 01 md5 0c9a8b0b0e062943b458c7f2bf381119, 40 audio tracks.
The online disc is SBXVSF, its match id in `tools/mkonline.py`.

Every console needs the 4 MB RAM cartridge beside its way online: a Saturn with the WiFi adapter on port 2 (not made yet, below), or a
MiSTer or emulator with modem and cartridge at once. A 1 MB cartridge doesn't do, though the game doesn't refuse it.

## What a session plays

The game from its title on: ARCADE MODE (a second player joins with START), VERSUS MODE, OPTION MODE. Both share the picture, as at home.
The movies before the title and between the titles are left out. Nothing is locked in a fresh save; Akuma is picked beside the select
screen's grid.

## The cartridge

- The room program reads the ID byte 0x24FFFFFF (`online/sb/cart.h`): 5C sets SB_CAP_RAM4 in HELLO. The helper lets nobody sit or start
  without it (ROOM_NEEDS in `helper/parts/room_games.py`).
- The game tests it in its opening movie's program only, which a session leaves out, and shows an error screen without it.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py xvsf)
python3 mkxvsf.py "SRC.cue" OUT [--plain]                             # tools/mkonline.py SBXVSF SRC.cue OUT does it all
XVSF_RAM=ram.bin python3 -m unittest test_patch                       # with 1 MB from 0x06000000, dumped in a fight
```

## The game

- The file `0` (0x06008000-0x06013B9F) is the boot program: system calls (trapa #48 and a word), files, pads, the save. It stays.
  The game's own program lies at 0x06014000, packed on the disc, so the hook changes it in RAM (`edits` in hook.c, all or none).
- It is the arcade's program, translated: 16 tasks at 0x060F0000, run by 0x06037E60 once a step. Its memory 0x060F0000-0x060FFFFF starts
  empty, its random numbers with it.
- **A step hangs on V-BLANK-OUT** (0x06014970): pads (0x06025CC4, from the system call 0x42), pause and menus (0x06014AAC), tasks, sprites. The
  handler comes again while a step runs; then the stock game runs the next one right after it.
- **The main program works behind the interrupts** (0x06037CB2): files, copies, saves, movies, restarts.

## The hook

- `hook_vblank_out` takes the vector: picture, sound and music every field, the rest once a step, for which it waits for both pads.
- Loads: up to six at once, in a ring (JOBS). While somebody can still pick, the steps go on beside them, and the game hears of a finished one
  at the step where both pads' low three bits say so. Anywhere else the next step waits for this console's own. While something
  loads, the hook never waits for pads inside the interrupt: the main program would stand still.
- The demo movie: `hook_movie` goes on as after it, and blanks the planes that only the movie's end blanks.
- Both pads are always there: VERSUS MODE needs two (system call 0x48).

## Memory

| Place | What |
| --- | --- |
| 0x0600E500-0x0600F69B | the hook: zeros in the boot program, behind its list of the disc's files (room for 23 more) |
| 0x06013BA0-0x06013FFF | the save's code, in the boot program's last sector |
| 0x06001C00-0x06001EEF | variables |
| 0x06007240-0x0600764B | the session's save |
| 0x0600764C-0x06007FFF | the program's stack, moved from 0x06001800 down: the adapter's module goes to 0x06001010-0x06001BFF |
| 0x0601E460-0x0601E9A7 | Aether's return code: the game's flags lie over its place (0x06002800); put back before a leave |

Nothing in low RAM is free: a fight fills it. Measured with a core that marks every byte written, over versus, arcade, options and demos.

## Saves

XMEN_VS_ON_, 0x3E0 bytes (the retail one is XMEN_VS_SF_), through patches/common/lssave.h: options, buttons, ranking.

## Runs (emulator, 2027-01-02)

The experiment log has them, game-xmen-vs-street-fighter.md. Not tried: a real Saturn, the WiFi adapter with the cartridge, the arcade's last
opponent, its ending, options changed in a session and read again in the next one.
