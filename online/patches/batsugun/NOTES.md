# Batsugun: two players online

Disc: Batsugun (Japan) T-20605G V1.001, Redump, Track 01 md5 f926cebcc89bc05f85133987c2dde2da, 33 audio tracks. The online disc is
SBBATS, its match id in `tools/mkonline.py`.

**State: plays in step on emulated consoles, also the online disc in a room (Runs, below). No real Saturn yet.**

## What a session plays

The disc as at home from the first screen of the arcade program on: title, both players with START, the whole game, the option menu.
Before it each console shows its own logos. Two play at the same time, player 2 can join in play. GAME MODE in the option menu is
ORIGINAL or SPECIAL VER., SOUND MODE original or arranged music, SCREEN MODE five pictures, one of them turned (it turns the pad too);
they are kept in the save, so the host's hold for everybody. Nothing locked was found: the option menu's texts and
limits (0x060226D4, 0x06022704) offer all of it from a fresh save on.

A+B+C+START is the game's own reset to the title, in play as in the options. In a session it leaves, and X+Y+Z+START resets.

At home only the player who paused can go on. That one may leave a session, so there either player's START ends the pause.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py bats)
/usr/bin/python3 -I mkbats.py "SRC.cue" OUT [--plain]
```

## The hang of December 13

The first patch of this game (in history up to fc233326) armed, ran one step and then stood in the wait for VDP1's end
(0x06021548) for good, on the online disc only; a plain disc with the same hook played. The game's own picture list is why:

- The list is built at 0x060BC000: 8 heads, 496 pictures, then the end command at 0x060BFF00 (0x06026230).
- 0x060262A0 copies it to VDP1 at 0x25C00080 at every frame, 0x3EA0 bytes. That stops at 0x060BFEA0: the end never gets there. The last
  head links to VDP1's 0x3E80, whose unused entries lead on to 0x3F20 and into whatever lies there.
- No address in the program names VDP1's 0x3F20-0x3FFF. From a cold start an end command must lie there from before the game (it plays at home);
  after Aether's screens something else does. With zeros VDP1 never ends, which is why clearing its memory did not help then.
- Run on the host's small SH-2 (patches/common/tests/sh2cpu.py): the game's own routines build the list, a walk follows it as VDP1
  does. Copied as at home it does not end in 20,000 commands with VDP1's memory zero, and ends at 0x3F20 with an end command there;
  copied with 0x3F20 bytes it ends at 0x3F80 after 20 commands, whatever lay there.
- Battle Garegga is the later game on the same shell: its copy (0x2300 bytes from 0x060BDB00) includes the end (0x060BFDE0).

So mkbats.py makes the copy 0x3F20 bytes (the literal 0x060262E0), in and out of a session. What VDP1's memory holds in each case has
not been looked at: that needs a run.

## The program and the hook

- 00BT.BIN, 0x06004000: a native shell (SGL, GFS) round the arcade's 68000 program turned into SH-2. The shell's routines expect the
  caller's pr on the stack and return with `rts; lds.l @r15+,pr`; the program keeps its registers across calls (r7 is its 0). The hook's
  entries keep r7, mach and macl for that.
- The step is the pad decode's read of both players (0x060234C8, called at 0x0602322C once a frame by every frame routine: play, option
  menu, pause). The game's own read runs, its records replaced by the session's pads (hook_rec).
- Lockstep starts at the shell's first entry into the arcade program (0x06073820). Set there on every console: the count of vblank
  waits (blinking), the spin count of the vblank wait (menu effects; from then on +1 a step) and the buttons the shell hides until
  they are let go.
- A late step is waited for before the wait for VDP1's end (hook_drawn): the picture is asked for right after the vblank that follows,
  and erased at every later vblank until the step is through.
- The vblank-out: hook_isr in front of the shell's handler (SGL's while the logos play). In a wait or a load it reads the pad with SGL's
  own polled read (0x060046C0), which does nothing while another call of it runs; its answer comes by the SMPC's interrupt, so the
  shell's interrupt mask (0x06020B9C) is open for it just then. So A+B+C+START works there, too, from the first logo on.
- Every disc read blocks and none is asked for in a step; the music plays from audio tracks and nothing in the game waits for it.
- Random numbers: the arcade's own, from its work RAM. Unlike Garegga's nothing stirs them by timing. slRandom is only called by slSynch
  and never read. The clock is only read for the save's date and for stereo or mono.
- The second processor copies pictures and colours to VDP1 and VDP2 (0x06021A92); the game waits for it before a load.
- A lost call goes back to the room by itself (LS_DROP_RESETS).

## Memory

- .text: the tail of the game's IP, 0x06003200-0x06003FF7 (the IP's own code works up to 0x060031F3); the IP grows to 0x2000 bytes. The
  game names nothing below 0x06004000, also not Aether's return code.
- .text2: 0x0601902C-0x06019D53 in 00BT.BIN, part of a stream library that nothing calls (every caller lies in the same library).
- Variables and the shared save: 0x06002100-0x060027FF, over the IP's security code.
- The rig's mailbox: 0x06002800.

## Saves

BATSUGUN_ON, 720 bytes (the retail one is BATSUGUN___), through patches/common/lssave.h: eight tables of scores and the options. The game
reads it once at the start and writes it when it is missing, when the option menu is left and after a name is entered.

## Diagnostics that are off

- Freeze reporter (ls_stuck): on, with the pc, sr and pr the vblank interrupted and the arcade's scene (0x060B13AE).
- First-split recorder: none on the disc. The helper logs the first step whose check word differs; rig/twocon.py finds where it comes from.
- Failed-allocation audit: not applicable, the program allocates nothing.

## Checks on the host (2026-12-26)

The patched 00BT.BIN with the rig's hook on sh2cpu.py, calling the game's own pad decode and save routines:

- Without a session the pads reach the game as the records say.
- 3,128 random pairs of pads from a bundle reach both players as the game's own table of directions leaves them, one step each, with
  every register the program counts on unchanged.
- A+B+C+START of a player reaches the game as nothing; X+Y+Z+START of player 2 asks for the reset. Player 1's pause ends with player 2's
  START, and that press does not pause again.
- This console's pad goes up from either port, a digital pad or a 3D pad's buttons, never with up and down together.
- From hook_boot on: a guest reads the host's save and its own backup RAM sees no call but the BIOS's start; the host's write reaches it;
  a session with no save finds none; without a session all calls go to the BIOS.
- The online disc builds: 33 music records moved, 00BT.BIN and the IP read back as written.

## Runs (emulator, 2026-12-27, the plain disc)

Two consoles (rig/twocon.py), one drive 300 ms slower on every seek, so armed 661 fields apart. Compared at every held step: the
shell's variables, the program's registers and work RAM, the save's picture, all of low RAM; left out are two words (BATS_NOISE) that
say what an interrupt does at that moment. A byte changed on one console at step 20 is found at step 20.

- 11,005 steps: title, both players in, stage 1 with its boss, continue run out, GAME OVER, title, a second game with player 2 joining.
- 3,605 steps: title, OPTION, SPECIAL VER., EXIT, a game for two in it.
- Before the hook's last change (the interrupt mask above), 10% of the fields empty: 45,005 steps, three games up to stage 2; 90,005
  steps, a game over and then nobody pressing: title, rankings, demos.
- One console with its own pad: 2,200 steps from the title into play, every pad that went up the one pressed. A+B+C+START leaves in play
  after 8 fields; pressed and let go during a stage's load, after 70 (no packet can say it there).
- The online disc (05BBECC6) in a room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), 3,800 steps into stage 1: it
  starts and plays, where the patch of 2026-12-13 hung. The watcher in for player 2 at 2310 and back at 3111; then player 2's line cut at
  3811: by itself on the room screens within 10 s, back in the room after 45 (the first redial rings 30 s, the helper's matter). 0
  desyncs, equal digests, the others back in the room by A+B+C+Start in 9 to 14 s.

## Where it stands / next

- Not run: without a session, screen modes, arranged music, name entry, later stages and the ending in play, X+Y+Z+START, the pause ended
  by the other player (that one on the host only), a real Saturn.
- In the option menu only the player who chose it moves the cursor, as at home. If that one leaves, X+Y+Z+START goes back to the title.
