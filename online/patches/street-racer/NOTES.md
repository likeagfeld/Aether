# Street Racer Extra: up to eight players online, each with a full screen

Disc: Street Racer Extra (Japan) T-17702G V1.000, Redump, Track 01 md5 c443dbeb05cee26a07dc177e89ff86ef, 12 CD-DA tracks. The
online disc is SBSTREET, match id C38E1058 (ACC84B4C before the lost call's fix).

## What a session plays

The normal game with all its menus: Championship, Head to Head, Practice, Race and Rumble, for as many as "Players" says, up to
the seats of the session. Player 1 works the menus, everybody chooses a car. In a race and in the arena every console shows its own
player's car on the full screen; the retail game splits it in up to eight. A console whose seat does not race sees player 1.
All cups (Platinum too), all courses and the ninth racer, Rabbit, are open.

A player who left has a pad nobody presses. After 20 seconds without a button the computer drives that car until one is pressed (a
race waits for every person's car); in a menu after 30 seconds, in a pause after 20, such a player presses what the first of the
others does. In the arena such a car just stands.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py strt)
/usr/bin/python3 -I mkstreet.py "SRC.cue" OUT
```

## Memory

- "0", the resident program (C, SBL), 0x06008000-0x0603FD17, first read of the disc; its variables 0x060C55A8-0x060F5D9F, stack below
  0x060F7DA0. MAPS/SRMJAP.BIN, the menus, the course loader, the screen display and the movie player, at 0x00200000, loaded once.
- The game never names 0x06002EB0-0x06007FFF. The hook lies on the disc behind "0", where the game later unpacks pictures; .boot
  copies it to 0x06004000. Its variables end below 0x06007000. The IP stays the retail one: the game's start code calls hook_boot
  in place of its main program 0x06010464.

## The game

- 0x06020F94 ends every picture, in menus, loading screens and races: that is the step. The race (0x06010648) does a logic pass,
  draws, and does a second pass only if a vblank came meanwhile (0x060C5794). In a session there are always two, and such a step
  stands for two fields. The second pass sees no button as new.
- The count 0x060D64C4 (waits, blinking) and the fades (0x060EBFAC, 0x060EBFD4) went up in the vblank handlers; in a session the step moves
  them. Two loops that only wait for a vblank (0x06021324, 0x060213B8) read the hook's own count. 0x06020FDC, a fade out with no
  picture, runs without a step.
- Pads: 0x060C7A08 held, 0x060C590C the inverse of what was held, 0x060C583C there, 0x060D4EE8 how many - 1. The vblank-out handler
  filled them; a session has its own handler, which only takes this console's pad.
- The movie player's loop (0x00214168) takes a run a field in the vblank. While it plays, a pad carries bit 0; START of anyone ends it,
  and all go on when no pad has the bit. The turning logo after it takes normal steps.
- 0x060C7788 is the number of views - 1, 0x060DFCC4 the number of players - 1, 0x060C76DC the row of camera settings, 0x060C7A04 the arena.

## The view

A race is set up as for one player (course and scenery, screen, camera row 0), but with the car speeds of as many players as there are
(0x002031F8 goes by the views). The logic keeps the real number of views. While the picture is made (0x06022598) and while the cars that
are heard are chosen (0x06018A88) the number is 0 and the own view's camera, car, camera choice and the cars' pictures as that view
sees them stand in the place of view 0's; then they go back. The vblank-in and the line interrupt in the middle of the picture ask
hook_views. The notes on the screen (0x00211924) take car I for view I: the own car stands first while they are made.
The view follows S.place, also in play.

What each console has of its own, left out of the comparison: STRT_NOISE in rig/lsharness.py. The drawing itself changes one thing the
rules go by: in the arena it names the car that is out (0x060D4ACC); hook_notes finds it before the cars change places.

## Saves

STREET_R_ON, 1 KB (the retail one is STREETRACER), written and read only in the file manager; through patches/common/lssave.h.
All is open from the title on (hook_title), with what the end of the last cup sets (0x00208AB0). Not earlier: the company logos load the
menus' pictures only while nothing is won. A loaded file sets what is open to what it says until the title comes again.

## The disc

The game's program is the file "0", which is also what our loader is called: the online root lists the loader, and the game's own is
STREET/0. The two programs are new sectors behind the last file; the audio tracks' entries in the root move along.

## Runs (emulator, 2026-12-26)

Two consoles, all variables but the noise compared at every step, one of them losing 40 % of its fields unless noted. The laps were
set to one by the rig where a race was played to its end, and there the computer drove (its flag, or the 20 seconds); the script
of buttons steers at random and wins nothing.
- Eight players: a whole Championship race, times, points and table, into the second race, seat 8's view on one console, one drive
  300 ms slower: 7,000 steps. Two players the same way, Silver cup: 7,000.
- Eight players driving, one console's view switched to seats 7 and 4 in play: 3,500. A race takes 30 steps a second for eight too.
- A race nobody placed in, the credits page, the race again: 6,000.
- Practice for two, its end and its playback, which came out with the same times: 4,400. Head to Head: 3,000. Options, Micro Mode (one
  view from above for all) with one player: 3,200.
- Rumble for two to its end: 3,400. The file manager: save, choose memory, update: 2,200.
No difference in any of them.
Without a session, against the retail disc: menus, locked cups, the split screen for two and the pause look the same.

Not tried: a real Saturn; the online disc's start through our loader; a room with the helper, a watcher, a player who really leaves; a
race a person drives to its end; loading a saved file; Platinum, Gold and Custom cups, the podium and the ending movie
(CONCNTSC.AVI, through the same movie loop); three to seven players; Rumble for more than two; Micro Mode for more than one.

- A room of three (rig/swaproom.py), all three playing, modelled 14400 line at 15 ms, Adaptive: Championship with five of the
  computer's cars, 5,000 steps, everybody driving; seats 2 and 3 trade places at step 2800 and back at 3602, and each console
  shows the car of its seat. 0 desyncs, equal digests, all back in the room by A+B+C+Start in 9 to 14 s.

## Where it stands / next

All eight steps are done. Registered, and a room of three has run. Next: a real Saturn, and more than three consoles.
Loops that wait for a fade without a picture hang a session, as the step moves the fades: 0x06020FE6 and 0x00207CA6 are changed,
0x0602108E is called by nothing. If a screen stands still with sound going on, look for another one.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id C38E1058, rig/swaproom.py --cut) in a race as it starts: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. Not for lack of room (4632 bytes are left): the call was never put into this hook's vblank. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
