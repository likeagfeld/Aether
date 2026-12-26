# Sexy Parodius: two players online

Disc: Sexy Parodius (Japan) T-9514G V1.040, Redump, Track 01 md5 84dca55d9d6d3ce5a0e9855aa2d4fc96, one audio track (the warning).
The online disc is SBPARO, match id C75951A2.

## What a session plays

The normal game: 1 PLAYER (a second one joins with START), 2 PLAYERS, OPTION. Both ships are in play at the same time and share the
picture, as at home. SPECIAL on the title (the special stage, one player starts, the other joins with START), which the retail game
opens after all missions, is there from the start. Nothing else is locked.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py sexy, rig/lsharness.py sexy)
/usr/bin/python3 -I mksexy.py "SRC.cue" OUT [--plain]
/usr/bin/python3 -m unittest test_patch
```

## Memory

- A.BIN, the whole program (C over SBL: GFS, STM, PCM, PER), at 0x06004000-0x060A8473, its variables to 0x060CD127, stack from
  0x06100000. 0x060D0000-0x060EFFFF: the music on its way from the disc. 0x060F8000: the BIOS's save library; 0x060FC000: the save.
- Nothing names 0x060CD128-0x060CFFFF. The hook lies at 0x060CE000, loaded with A.BIN, which grows by its own cleared variables
  (672,884 to about 831,000 bytes); the rig's mailbox at 0x060CD800; the session's save at 0x060CFC00.
- The game never touches 0x06002800-0x06002D47.

## The game and the hook

- One loop (0x0601D598) for everything: wait for a vblank, pads, scroll and colours, one step of the scene, sprite list, wait until the
  sprites are drawn. The step is its PER_GetPer (0x0606E328, called at 0x0601DEE8), which in a session answers with two plain pads.
- A step that is late is waited for at the end of the pass before (hook_drawn, in place of 0x06021850), while the old picture stands:
  the first vblank after a pass shows the new sprites, and the step writes the scroll that belongs to them. In a session without late
  steps 300 passes take 300 fields in play, as on the retail disc.
- **Files read in the background** (request 0x0601EA9C, server 0x0601EB24, state 0x060B6460) and **banks of sounds** (0x06025F88, read by
  the vblank, busy 0x06082DE8): the game goes on when its own drive is done. In a session it asks two words of ours instead (GATE,
  0x060B6462, and G.banking). A pad's three free bits say, while a read is out, "that one is done here" (its number, 1-6) or "not yet"
  (7); at the step where everybody's say so all go on. A seat that says nothing for 120 steps has left. hook_boot changes the ten
  places that ask, in a session only. Other loads are waited for inside a step.
- Music that is asked for while a file is read begins when the read is done; the read's server does it, or hook's gate() if this
  console's read was done before the request.
- The KONAMI logo goes by the fields since the last pass (0x060220CC); a session counts 1 and 2 in turn, about as fast as before.
- The second processor unpacks pictures while the game goes on (32 jobs at 0x060B6360): every step finds it done. In play that is 1-2
  fields every few hundred steps, up to 29 at a scene's start.
- MUSIC MODE starts from the console's own settings (0x060214B4): in a session, stereo.
- No clock and no field count in the game's state; the random numbers start from cleared memory and depend on when somebody presses.
- The game's own reset (A+B+C held, then START) is never seen in a session. The hook reads the line and looks for A+B+C+Start at every
  vblank-out, and asks the library for the pads itself while a step waits.

## Saves

SEXYPARO_ON, 160 bytes (the retail one is SEXY_PARO__), through patches/common/lssave.h: options, buttons, ten scores, and at +0xB
(0x060B11F6 in play) 1 after all missions (0x0600ABFA), 3 after the special stage (0x0600AFE2). A fresh one starts at 3 (UNLOCK).

## Runs (emulator, 2026-12-26)

Two consoles, one drive slower, uneven line; the program's variables and low RAM equal at every held step (SEXY_NOISE says what is left
out: the libraries, the read's server, the second processor's job list; and low RAM while a file is on its way there).
- 37,900 steps: OPTION, 2 PLAYERS, missions 1 and 2 with their bosses, into mission 3, pauses, continue, game over, the logo.
- A room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), 2 PLAYERS, 6,500 steps: the watcher in for player 2 at
  step 3600 and back at 4610; 0 desyncs, equal digests, all back in the room by A+B+C+Start in 9 to 15 s.
- 13,000 steps: both dead in mission 1, CONTINUE runs out, THANK YOU, the opening, the title, a second game.
- 30,000 steps: every stage for about 2,000 steps (its end called for by the rig), the last mission, TIME OVER, ending, both names,
  logo, opening, title.
- 24,300 steps with the other drive 600 ms slower and 10% of the fields empty on both: all missions called done by the rig, the
  special stage to its end with its boss, bonus, last picture, opening, title with SPECIAL.
- 9,000 steps with nobody pressing: opening, title, the demo, the ranking, the opening again.
- 3,600 steps: a fresh save, SPECIAL chosen on the title.
- One console: its own pad reaches the game (3,998 steps); the save is written to the host's backup RAM and read again in a second session
  on both; A+B+C+Start leaves in play, in a read and with a very uneven line; without a session the disc plays as retail.

## Where it stands / next

- Not registered: tools/mkaether.py, tools/mkonline.py (`--save SEXYPARO_ON:002FC000:A0`), helper/sbhelper.py, the id.
- To run: a room of three (rig/swaproom.py), a watcher swapped in, back in the room, a real Saturn.
- Not tried: the 3D pad in analog mode (sent as a plain pad by reading), a full backup RAM on the host, a call lost in play.
