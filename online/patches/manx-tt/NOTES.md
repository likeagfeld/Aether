# Manx TT SuperBike: a race for two online, each player with a full screen

Disc: Manx TT SuperBike (USA) MK-81210 V1.001, Track 01 md5 9cd6757b4d14a8009e7f60cb7b7749ea, tracks 2 to 18 CD-DA.
The online disc is SBMANX, match id 8F7C4442 (2396A42F before the lost call's fix).

## What a session plays

The normal game: title, menus, all modes, options, records. In 2 PLAYER both ride, each console shows its own player on a full
screen where the retail game splits it, a watcher the one of the seat it watches. In the other modes player 1 rides and
everybody sees it. A 3D pad steers with the stick, its right trigger is the throttle. The Super Bikes are open from the start.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py manx)
/usr/bin/python3 -I mkmanx.py "SRC.cue" OUT
/usr/bin/python3 -m unittest test_patch
```

## Memory

0.AAA (0x06010000, C, 499,684 bytes) clears 0x06079184-0x06089FDB at its start; the disc has debug texts there. Stack below
0x0601209C, heaps 0x00200000-0x002FFFFF and 0x06089FE0-0x060EFFFF, picture list from 0x060FC000. Nothing names
0x06002000-0x0600FFFF. The hook: 0x06003000 in the IP's tail, .more on the disc over the debug texts and copied to
0x06004000, variables 0x06006000, the session's save 0x06007000, the rig's mailbox 0x0600F000.

## The game

- One loop (0x06042DB6) for every screen; a pass is a step. 0x060414A8 reads the pads once in it (0x060472BC): 12 records of 24
  bytes at 0x06089B90, their kinds at 0x06080B38. Loads and fades draw by 0x06042EC8 and take no step.
- 0x0606FFD4 counts steps, 0x0606FFD8 vblanks (a session's game reads hook_fields instead), 0x0607169E how many vblanks a step
  takes at least (2 in a race). No frame time enters the race: a late picture makes it slower.
- Random number 0x0606FFDC (0x06041308), 0 at the start: every session has the same. Mode 0x0607FD44 (3: two players), course
  0x06089510, number of players and views 0x0606F2B8, riders 0x0606F39C (76 bytes), their physics 0x0607CA3C (0x178), race
  state 0x06088A74, laps 0x06088ADC (200 bytes a player).
- The race task's set-up is 0x0602542C; its memory 0x06088C74 holds the viewports (+12 texts, +16 dials, +20 and +24 the world).
- Much of the code sits in switch tables that a listing by calls leaves out; search the bytes for an address, not the listing.

## The hook

- The step is the pad read. Own pads, the FIFO and A+B+C+Start are looked at every vblank (0x06046D70).
- Movies run at their own drive's speed. The screen behind one ends it 20 pictures before its last (0x0603DFD6): it hears so
  when every player's is that far, told by LS_PAD_SYNC in place of the pad (hook_shown, hook_over).
- The save: MANXTT_ON01 (0x1414 bytes, the retail one is MANXTT__001), through patches/common/lssave.h. The ghosts (MANXTT_OG01
  to 04, 30 KB each) stay out of a session: never there, and written nowhere. New records get 0x06089D98 = 1: the Super Bikes.

## The view

Both viewports stay, each over the whole screen with one player's lens: 0x06037D08, run in a view's drawing, moves what that
player rides into, by random numbers and by what is in view. So every console runs both passes in order; the other's draws no
model (hook_model at 0x06045E58). The dials, the texts and the map are one player's; HUD_1's "/8" gets a 2.

Each console's own, left out of the comparison (MANX_NOISE): what drawing leaves behind, the libraries of pad, disc, movie and
sound, the sound task's channels, the counts of vblanks.

## Tried (2026-12-26, emulator only)

- Two consoles, one drive 300 ms slower: the opening movie, the title and a demo, 3,200 steps equal.
- A whole race for two on Laxey (three laps, led by a bot), WIN on one console and LOSE on the other, the menu and a second
  race, one drive 300 ms slower: 14,500 steps equal. The same without a delay, two laps and a half: 9,000 steps equal.
- Sound settings changed and left: the save is written by the host's console alone, and both read it in the next session.
- Player 1 with a 3D pad (stick, right trigger), player 2 with a digital one: 2,200 steps equal.
- The disc without a session: the retail split screen, as before.

- A room of three (rig/swaproom.py, modelled 14400 line at 15 ms, Adaptive), both riding on Laxey, 5,000 steps: the watcher in
  for player 2 at step 2817 and back at 3800, with that player's view, dials and place; 0 desyncs, equal digests, all back in
  the room by A+B+C+Start in 9 to 14 s.

A console that changes seats keeps the best time and the finished laps of the player before on the screen until the next ones.

Not tried: seat 1 given up in play, an uneven line, the left trigger, courses other than Laxey, a whole race in the
one-player modes, a full memory, real Saturns.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id 8F7C4442, rig/swaproom.py --cut) in a race: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. Not for lack of room (812 bytes are left): the call was never put into this hook's vblank. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
