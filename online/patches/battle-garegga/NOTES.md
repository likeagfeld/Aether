# Battle Garegga (Japan): two players online

Disc: Battle Garegga (Japan) T-10627G V1.000, Redump, Track 01 md5 b0c6d96fe425ac8468f9ea0eff44143d, 32 audio tracks.
The online disc is SBGAREG; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

The arcade game for two at the same time, as at home: GAME START, OPTION, SCORE ATTACK, RANKING and SUPER PLAY. A player
joins with START at any time. Options, screen mode and scores are the host's, from the shared save. The 3D pad's buttons
and D-pad work, its stick does not.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py bgg, rig/twocon.py bgg)
/usr/bin/python3 -I mkbgg.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_bgg && /usr/bin/python3 prove_fail.py
BGG_CUE="SRC.cue" /usr/bin/python3 -m unittest test_bgg test_hook     # with the retail disc; test_hook needs both builds
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder GR/ (`patches/common/disclayout.py`), and the 32
BGM records move with the audio tracks. `mkbgg.py` lists each changed word of 00GR.BIN and why. GRIP.BIN is the game's IP
grown from 0x1180 to 0x2000 bytes, with the hook behind it.

## Memory

- 0x06004000-0x060282BF Sega's library and the native shell; to 0x060A5267 the arcade program, recompiled from 68000 to
  SH-2; 0x060A7FE0 its registers; 0x060B0000 its work RAM; 0x060C6000 the save's image; 0x060C8000 replays.
- **0x06003000-0x06003FFF is the game's**: 0x060262FC builds a layer there in screen modes NORMAL A, NORMAL B and ARCADE.
  So the IP's tail only carries the hook, and `hook_entry` moves it to low RAM at 0x002FE000 before the game starts.
- Low RAM is free from 0x002F9000 once the boot logos are gone (they reach 0x002FD7FF).
- The hook's variables and the save's header are in the IP's security code, 0x06002100-0x060027FF. Aether's return code at
  0x06002800-0x06002D47 stays.

## The game and the hook

- **One step an arcade frame**, however many fields it takes: 0x0601C690 reads the pads once in every frame routine.
- **The random numbers were fed by timing**: a pool of 256 bytes at 0x0601ADDC (128 are read), stirred in every wait for
  the vblank by the beam's position. A session stops that, fills the pool from the room's value and stirs it once a step.
- **WAIT CONTROL** (0x0602A060) burns time when a frame was early: off in a session.
- Two values the arcade code reads count vblank waits (0x0601A874, blinking) and missed vblanks (0x0601BC10). They, the
  rapid fire's countdowns and the held buttons start from zero at the session's first step.
- **Calls between shell and arcade program** are Raizing's own kind: the caller pushes PR, the callee returns with
  `rts; lds.l @r15+,pr`, and r7, MACH and MACL must survive. The hook's entries keep to it.
- Loads block, with no step in them. Music is CD audio at fixed points of the program.
- The second processor idles. No game logic runs in an interrupt.
- A+B+C+START is the game's own reset (0x0601CA14); in a session it leaves instead.

### Pad read

0x0601C724 gives player 1 the first pad found and player 2 the next. 0x0601CA54 reads both through 0x0601CB00, which turns a
record into the game's 13 bits, active high: `U D L R | B C A Start | Z Y X R | L`. In a session `hook_rec` answers for both
from the shared pads. Rapid fire (0x0601C88C) and the key settings (0x0601C8D4) come after it.

## Saves and unlocks

- `B_GAREGGA__`, 0x14D0 bytes: score tables, the 56 score-attack tables, options. The online disc uses `GAREGGA_ON`, so the
  retail save is never touched, online or not.
- The game reads it once, at boot, and keeps its own copy. So the host's save is served from where the room program left it
  (0x002FC000) and let go after that read; only the host's console writes back.
- **Everything is open in a fresh save**: BLAST CHIP, WAIT CONTROL, the extra planes and SUPER PLAY (options 23, 24, 88 and 89
  of the table at 0x06020424). A host who has a save plays with his own.

## Word pushes

- The converted arcade program pushes words at three places (0x060379F2, 0x06059812, 0x06065E5C). An interrupt before the pop finds the stack
  off by 2, and the SH-2 stops with an address error. Seen once in play; forced in an emulator, the stock code stops the same way with the
  NetLink. mkbgg.py makes them longs (PUSHES): the same values, no more room.

## Runs

- Real Saturn and an emulated console, 2026-12-13: about 11,000 frames in step.
- Two real Saturns, 2026-12-23: START to GO takes 42 s, most of it the save.
- Two emulated consoles, one with a slower drive, 2026-12-24: 12,000 steps through stage 1, its boss, stage 2, continues, game
  over and back to the title; every check equal.
- Two emulated consoles, 2026-12-28, a test disc that waits for an interrupt at 0x060379FE, inside the first word push: with the stock pushes both
  stop there, over the NetLink (step 1778) and over the WiFi adapter (1579); with PUSHES both play 2,600 steps and go back, over either. The
  other two places are covered by test_bgg.py only.

## Open

- Leaving during a load waits until the load is over.
- Not played: the later stages and the ending, SCORE ATTACK, screen mode ARCADE.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the pause menu of stage 1: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
