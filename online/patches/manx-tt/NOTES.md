# Manx TT SuperBike: a race for two online, each player with a full screen

Disc: Manx TT SuperBike (USA) MK-81210 V1.001, Track 01 md5 9cd6757b4d14a8009e7f60cb7b7749ea, tracks 2 to 18 CD-DA.

## Where it stands (2026-12-26) and what is next

Done, on two emulated consoles only:
- Title, menus, arcade race with its pause menu, opening movie: in step (hook of 07:50, 3,000 steps).
- 2 PLAYER on Laxey, own view full screen. Two different riders by a bot (~/sblab/manx/bot.py, steers by the course's own
  points): 2,200 steps, compared from 1,300 on, no difference in 0x0606B000-0x06089FDF but MANX_NOISE; pictures looked at.

Half done or not looked at:
- **Unlocks:** nothing changed yet. The Super Bikes are locked (four first places in SATURN). A published code for the Japanese
  disc opens them at 0601C4C2 (E100), 0601CEC6 (E700) and 0601CF2A (E100), in the bike choice; find the same places here
  (0x0601C09C, 0x0601D898) and the flag they read, then set it in the fresh save. Look for more that is locked.
- **Save:** names are changed (MANXTT_ON01, ghosts MANXTT_OG01-04 kept out of a session) and all calls go through
  lssave.h, but no save was ever made or read; its size is not known (LS_SAVE_MAX 0x1000 is a guess).
- **Movies:** each console's movie ends by its own drive (0x0603EB90, byte +32 of 0x0608954C at 0). Equal with equal drives,
  not safe with others. Idea: a free bit of the pad says "mine is over", all go on when everybody says so.
- **A whole race, the result (WIN and LOSE as sprites 23 and 24 in the middle) and a second race:** never reached.
- 3D pad: written (pads.h), never tried. Slower drive, uneven line, a retail race without a session: not tried.
- Not started: the disc (SBMANX is not registered), a room of three, test_patch.py. mkmanx.py was only run with --plain.
- A swap in play should work by itself (both passes run, G.seat follows LS_PLACE), not tried.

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
- Random number 0x0606FFDC (0x06041308), 0 at the start. Mode 0x0607FD44 (3: two players), course 0x06089510, number of
  players and views 0x0606F2B8, riders 0x0606F39C (76 bytes), their physics 0x0607CA3C (0x178), race state 0x06088A74.
- The race task's set-up is 0x0602542C; its memory 0x06088C74 holds the viewports (+12 texts, +16 dials, +20 and +24 the world).

## The view

Both viewports stay, each over the whole screen with one player's lens: 0x06037D08, run in a view's drawing, moves what that
player rides into, by random numbers and by what is in view. So every console runs both passes in order; the other's draws no
model (hook_model at 0x06045E58). The dials, the texts and the map are one player's; HUD_1's "/8" gets a 2.

## More than two riders

The race itself has eight (two people and six more in no mode: with two players the computer's riders are left out, 0x060335E8).
The players' records, physics and camera are arrays by player, but set-up, pads, laps (0x06088ADC, 200 bytes each), bikes' art
and the finish are written for one or two. Read only so far as this; not measured.
