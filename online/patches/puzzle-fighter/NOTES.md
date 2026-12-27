# Super Puzzle Fighter II Turbo: two players online

Disc: Super Puzzle Fighter II Turbo (USA) T-1215H V1.001, Redump, Track 01 md5 b1e230ce20706615af0f1edaf2291345, one CD-DA track.
The online disc is SBPUZZ, its match id in `tools/mkonline.py`.

## What a session plays

The normal game: ARCADE and MASTER ARCADE (a second player joins with START), STREET PUZZLE, VERSUS, GOODIES, options. Both share the
picture, as at home. Everything Street Puzzle gives is won from the start.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py spf)
/usr/bin/python3 -I mkspf.py "SRC.cue" OUT
/usr/bin/python3 -m unittest test_patch
```

## Memory

- 1STREAD.PRG (C, Capcom's own tasks over SBL) at 0x06010000-0x0607E453, first read; stack below 0x06008800, the tasks' stacks
  0x06009000-0x0600B7FF. PZL_L.X (menus, Street Puzzle, the save) at 0x00220000.
- Nothing names 0x0607E454-0x06087FFF, and it stayed empty over 40 presses of the retail game. The hook lies there behind the
  program; from 0x06080000 the two picture buffers and the BIOS's save library, which shared 0x06002000-0x06007FFF; the session's
  save at 0x06086000. So Aether's return code at 0x06002800 stays.

## The game and the hook

- One loop (0x06010462) for everything. The step is its PER_GetPer (0x060431C4), which in a session answers with two plain pads of
  ours; the game's own pad code (0x06010C40) goes on from there.
- 0x06060AF8: the last picture is still being drawn, and this pass runs no task. That differs between consoles: no step, and the
  pads stay as they are.
- A pass that a vblank cuts in two never shows its picture (the vblank-out clears 0x06060AF4). After a step that came late the
  hook waits for the start of the next field; without that the screen stayed black as long as every step was late.
- Music comes from the disc, read in the vblank-out. Four scenes wait until it has begun (0x0601B3B4): in a session inside the step.
- Files are waited for inside the step already. The random number (0x0605CE28, 0x0603F06C) starts at 0 and is drawn at every step, so
  it depends on when somebody presses.
- The hook reads the line and looks for A+B+C+Start at every vblank-out.

## Saves

PZL_F_ON_01, 480 bytes (the retail one is PZL_F_TURBO), through patches/common/lssave.h. The prizes are 0x06055D38: five words with a
bit for each of 11 characters, then nine flags; hook_boot sets them all, a loaded save replaces them.

## Runs (emulator, 2026-12-26)

- Two consoles, one drive 300 ms slower, one sent nothing in 5% of the fields: 32,000 steps, a VERSUS match over three rounds, back
  to the title, demos and rankings; the program's variables equal at all 30,600 steps compared (SPF_NOISE says what is left out).
- SAVE DATA in the BACKUP menu says SAVE DATA OK.
- A room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), 6,000 steps, a VERSUS match: the watcher in for player 2
  at step 3905 and back at 4709; 0 desyncs, equal digests, all back in the room by A+B+C+Start in 9 to 15 s.
- Player 2's line cut in a VERSUS match at step 3903 (id 4E1F8A33, `--cut`): back on its room screens by itself after 15 s, the
  other two play on with equal digests.
- Not tried: a real Saturn, two people in ARCADE, seat 1 given up in play, a save read again in the next session, an uneven line.
