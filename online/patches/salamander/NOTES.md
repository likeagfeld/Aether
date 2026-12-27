# Salamander Deluxe Pack Plus: three games for two players online

Disc: Salamander Deluxe Pack Plus (Japan) T-9520G V1.010, Redump, Track 01 md5 169d675542c5515e1a04241419cf4d73, two audio tracks.
The online disc is SBSALA, its match id in `tools/mkonline.py`.

## What a session plays

The disc as at home: logo, film, the disc's menu, and from it Salamander, Life Force and Salamander 2. All three have two players in
play at the same time (seen on the retail disc, two pads). At home A+B+C+START goes from a game to its title and from there to the
disc's menu; in a session those buttons leave, so X+Y+Z+START does it instead (the hook shows the game A+B+C, then START as well).

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py sala)
/usr/bin/python3 -I mksala.py "SRC.cue" OUT [--plain]
```

## Memory

- Four programs take turns: A.BIN (the menu) at 0x00200000-0x002C821F, its film OPDEMO.BIN at 0x06002000, and the games S_SALA1.BIN,
  S_LIFE.BIN and SALA2.BIN at 0x06002000 up. QLOAD_X/Y/Z.BIN, run at 0x00200000, load the next one.
- Nothing names 0x002FDC00-0x002FFFFF in any of them: the hook, its variables and the session's save live there all the time; the
  rig's mailbox is 0x002FFD00. The hook comes in the IP's tail (0x06004000, the IP grows to 0x4000) and hook_entry copies it down.
- The boot reads A.BIN to 0x06010000, hook_entry copies it to 0x00200000: Aether's launcher is itself at 0x00200000 during that read.
- The games lie over Aether's return code (0x06002800-0x06002D47): hook_boot keeps a copy, igr_put puts it back for a leave.

## The programs and the hook

- Each program's start goes through begin(): it notes which program runs (PROG, what the hook calls in it), clears the rest of memory and
  changes a few words in it (SESSION). One loop each; the step is its PER_GetPer, a late step is waited for before the picture is shown.
- Logo and film read the pads in the menu's vblank. The logo is stepped by the loop in a session. The film steps from its own vblank,
  never waits, and all consoles leave it at one step (LS_PAD_SYNC); a button that skips it stays down until then. The cleanup after it
  spares the film's start (to 0x06002050), which hook_film returns to.
- In a load no step runs: the vblank reads the pad itself after five fields, so A+B+C+START works there, too.
- Reads in the background: the menu loads a game while it fades (0x002006C4, asked at 0x002007B4), Salamander 2 reads files (request
  0x060087E8, state 0x060BAA4C). The pads' three free bits say when a console's read is done; all go on at the same step.
- Salamander 2's second processor unpacks pictures (0x060AC5A0): a step waits until it is done. In the other two games, and there too, it
  otherwise only follows the sound for the picture.
- Taken from the session: the count the vblank keeps (SALA 0x060B14B4 and its like), the logo's fields, stereo, and the clock's minute,
  whose lowest bit picks one of two pictures and tunes in Salamander 2.
- A lost call goes back to the room by itself (LS_DROP_RESETS); the film looks at the line itself.

## Saves

SALAMAND_ON, 498 bytes (the retail one is SALAMANDER_), shared by the menu and the three games, through patches/common/lssave.h. The menu
writes the first one. UNLOCK: one loop played in each game (+5, +0x98+5, +0x130+6), so LOOP 02 can be chosen on every title and Salamander
2's sound test has all its tunes, as after the endings.

## Diagnostics that are off

- Freeze reporter (ls_stuck): on. Its line has no pc, sr or pr: the program (0-3), its read and its scene word stand there.
- First-split recorder: none on the disc. The helper logs the first step whose check word differs; rig/twocon.py finds where it comes from.
- Failed-allocation audit: none. No run has shown what the games do when their memory runs out.

## Runs (emulator, 2026-12-26)

Two consoles, one drive slower, uneven lines; the variables of the program that runs, and low RAM, equal at every held step (SALA_NOISES
says what is left out: the libraries of sound, drive, pads and saves, the sound's picture, Salamander 2's file on its way). In the long
runs the rig held both players' lives (twocon.py --keep; Salamander 2's player 2 is the word 0x060B4114 = 0103, its high byte says who).
- 11,500 steps, a drive 600 ms slower, 10% of the fields empty on both: logo, film skipped, menu, Salamander, its title, the menu, Life
  Force, its title, the menu, Salamander 2, its title, the menu, Salamander again.
- Salamander, 64,000: all six stages for two, what follows them, stages of the next round. 36,000 with both dead, title, a second game.
- Life Force, 66,000: five stages with their bosses into the sixth, game over, two more games.
- Salamander 2, 81,999: the whole first round with the last boss, into the second. 62,186 with CONTINUE run out, logo, title.
- Nobody pressing: the film to its end and the menu (9,000), each game's title, ranking, demos, Salamander 2's opening (9,000 each).
- An option changed in one session is there in the next, on both consoles.
- One console: its own pad reaches the game (4,198 steps); the save is written to the host's backup RAM; A+B+C+Start leaves in the logo,
  the film, the menu, a load, in play, while a step waits and right after the start, with Aether's return code back in its place.
- Without a session the disc plays as retail, except its save's name and LOOP 02.
- The finished disc in a room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), 8,380 steps through Salamander, Life
  Force and Salamander 2 by X+Y+Z+START: the watcher in for player 2 at 2151 and out at 4679, in for player 1 at 4982 and out at 7665, so
  a swap in play in each game; 0 desyncs, equal digests, all back in the room by A+B+C+Start in 9 to 15 s.
- Player 2's line cut (`--cut`), in Salamander at step 2402 and in the film at 1201: back on its room screens by itself after 13 and
  15 s, the other two go on.

## Where it stands / next

- A pad's three free bits carry the "read is done" answers: a rig script must keep them.
- To run: a lost call in a load, a real Saturn.
- Not tried: Life Force's last stage to its end, the 3D pad in analog mode, a full backup RAM, a console that leaves while one program
  loads the next (QLOAD_X/Y/Z.BIN has no hook: a press there counts once the next one runs).
