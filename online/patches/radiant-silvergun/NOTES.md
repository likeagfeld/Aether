# Radiant Silvergun (Japan): two players online

Disc: Radiant Silvergun (Japan) T-32902G V1.002, Redump, Track 01 md5 86a11ab20e5f78ee4244cadda558cc25, 18 audio tracks.
The online disc is SBRSG; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read
from its code unless a line says otherwise.

## What a session plays

Saturn mode and ARCADE mode for two at the same time; player 2 joins with START. In ARCADE L is the coin. Options, buttons and
weapon levels are the host's, from the shared save. START of either player skips a movie for both. A+B+C+START leaves, though
A+B+C is the sword and START the pause; a hook built with `LEAVE=1` leaves on X+Y+Z+START instead.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py rsg, rig/twocon.py rsg)
/usr/bin/python3 -I mkrsg.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_rsg && /usr/bin/python3 prove_fail.py
RSG_CUE="SRC.cue" /usr/bin/python3 -m unittest test_rsg test_hook     # with the retail disc; test_hook needs the rig's build
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes a folder of the new one (`patches/common/disclayout.py`).
`mkrsg.py` lists what it changes: our save name in 0BIOS.BIN, and the open fresh save in BACK_CHK.BIN.

**0BIOS.BIN loads at 0x06003000, where a hook usually lies.** So RSIP.BIN, the game's IP at 0x2000 bytes, says 0x060E0000 as the
place for the first file. The IP's last jump goes to a stub that takes the hook out of the second 4 KB to its home, and
`hook_boot` then puts 0BIOS.BIN where it belongs.

## Memory

- 0BIOS.BIN at 0x06003000 stays all the time, its variables to 0x0604227B. The scenes' programs load at 0x06043000, the stages at
  0x0607C000.
- **Homes of the hook**, untouched in 20 minutes of play for two and the opening movie, and filling them changed nothing
  (emulator): 0x06042280-0x06042FFF, the IP's security code 0x06002100-0x060027FF, and 0x06002D48-0x06002FFF. All are nearly full;
  `hook.ld` stops the build at each end. Aether's return code at 0x06002800-0x06002D47 stays.
- Don't use: 0x060C5408 (froze the title when filled), 0x06078FA0 (the program's table of interrupts).

## The game and the hook

- **One step a pad read** (0x06009EA8), which every scene's loop makes once a frame. It sees a table of ours in a session: port 1
  is player 1, port 2 player 2.
- **How many fields the last frame took** (0x0601D559) moves one object: in a session always 1.
- **Background reads** are asked about once a frame; the answer depends on the drive. In a session the first question waits until
  the read is done. Not earlier: Stage 2 starts one and works on in the same step.
- **Thirteen places in the stages wait until the drive stands still** before a piece of music (0x06009184). `rsg_gate.h`: each
  console says "still" or "moving" in its pad's spare bits, and the scene goes on when one says "still" and none "moving".
  A player who left says nothing. A drive that never stands still holds both, as at home.
- **Random numbers**: slRandom and one of the game's own (0x06076700), both set to 0 at a game's start; a session seeds both.
- **slAtan(0, 0)** divides by zero, and the result depends on the moment: `hook_atan` says 0.
- **Objects take whatever the stack held** into two of their fields (0x06052244), and live or die by it. In a session the game's
  tasks run on a stack of their own, cleared before each step, with interrupts masked.
- **Movies**: one step a pass. One that ends by itself is held until every console's has ended.
- Leaving works while a console waits for the other one, too.
- The second processor does Sega's library work; the few places in stages 2, 4 and 5 that call it themselves were not read.

## Saves

- `RADIANT_S_G`, 0x74C bytes: options, buttons, play time, three weapon slots, rankings. The online disc uses `RADIANT_ON`, so the
  retail save is never touched.
- BACK_CHK.BIN reads it at the boot through a state machine (0x06043B88): Stat on devices 0 and 1, then Read from 0, then 1; a
  broken save gets a warning and a fresh one. After that the game keeps it in memory (0x06041940). So the host's is served from
  where the room program left it (0x002FC000) and let go after a good read; only the host's console writes back.
- **Everything is open in a fresh save**: the five special options (+50), and weapon slot 1 with 14,000,000 points for each of A,
  B and C, which is level 33. NEW stays the plain start.
- The credits get one more per hour of play, counted a few fields apart on two consoles: never seen to matter, not handled.

## Runs

- Two emulated consoles, one with a much slower drive, 2026-12-24: 5,000 steps from the title into Stage 3, on either side, also
  while the delay changed 16 times; all checks equal. Without the gate they split at the title.
- Two emulated consoles through two helpers, 2026-12-24: 3,694 checks each in Adaptive and Per player, all equal.
- Two emulated consoles in a room, 2026-12-13: Stage 3 into Stage 2, 86,000 frames, no split.
- Real Saturn and an emulated console, 2026-12-13, and two real Saturns, 2026-12-14: played for two, and back to Aether.

## Open

- Stages 4 and 6 and the ending were not played in a session.
- When a player leaves during a movie that ends by itself, the other one gets out of it only with START.
- What the music of a watching console does when its drive was not yet still.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the first stage's opening: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
