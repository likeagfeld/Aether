# Salamander Deluxe Pack Plus: three games for two players online

Disc: Salamander Deluxe Pack Plus (Japan) T-9520G V1.010, Redump, Track 01 md5 169d675542c5515e1a04241419cf4d73, two audio tracks.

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
  never waits, and all consoles leave it at one step (LS_PAD_SYNC); a button that skips it stays down until then.
- Reads in the background: the menu loads a game while it fades (0x002006C4, asked at 0x002007B4), Salamander 2 reads files (request
  0x060087E8, state 0x060BAA4C). The pads' three free bits say when a console's read is done; all go on at the same step.
- Salamander 2's second processor unpacks pictures (0x060AC5A0): a step waits until it is done. In the other two games, and there too, it
  otherwise only follows the sound for the picture.
- Taken from the session: the count the vblank keeps (SALA 0x060B14B4 and its like), the logo's fields, stereo, and the clock's minute,
  whose lowest bit picks one of two pictures and tunes in Salamander 2.
- A lost call goes back to the room by itself (LS_DROP_RESETS); the film looks at the line itself.

## Saves

SALAMAND_ON, up to 0x1F4 bytes (the retail one is SALAMANDER_), shared by the menu and the three games, through patches/common/lssave.h.

## Diagnostics that are off

- Freeze reporter (ls_stuck): on. Its line has no pc, sr or pr: the program (0-3), its read and its scene word stand there.
- First-split recorder: none on the disc. The helper logs the first step whose check word differs; rig/twocon.py finds where it comes from.
- Failed-allocation audit: none. No run has shown what the games do when their memory runs out.

## Runs (emulator, 2026-12-26)

- Two consoles, one drive 300 ms slower: 9,000 steps through logo, film, menu, Salamander, its title, the menu, Life Force, its title,
  the menu, Salamander 2 with one player; the variables of the program that runs equal at every step (SALA_NOISES says what is left out).

## Where it stands / next

- **Open: LOOP 02 from the start.** UNLOCK changes each game's fresh save, but a run's title for Salamander did not show LOOP 02. To
  check first: the menu may write the save before a game does (0x00203350), so its own fresh one must have the loops. On the retail disc
  a loop put into 0x060B5B14 (Salamander) or 0x060BAAF2 (Salamander 2) shows on the title; Life Force's place is by comparison only.
- Long runs per game: ~/sblab/salamander/long.sh a|b|c TAG RUNS keeps the lives (KFROM must be before the first deaths, about step 2000 for
  Salamander; the first try began at 3400 and was game over by then). Stages, bosses, endings, continue, two players in Salamander 2.
- The own pad, the save and A+B+C+Start with one console (rig/lsharness.py needs a script for sala); leaving in the film and in a load;
  a lost call in play, in the film and in a load; the disc without a session.
- test_patch.py, the hook's line in patches/common/tests/test_leave_buttons.py, the full online disc.
- The first step after a program's start and the film's end have not been looked at for a console that is much slower.
