# Duke Nukem 3D: DukeMatch and co-op for two players online

Disc: Duke Nukem 3D (USA) MK-81071 V1.018, Redump, Track 01 md5 653f4d65c053e2f5b44ab1bd09ceb69a, 22 CD-DA tracks. The
online disc is SBDUKE, match id AF9B9A41 (3155C7D5 before the lost call's fix), a new game. The retail disc keeps its two-player game behind a web page for a
Saturn mouse; here a session starts in it. None of the retail network code runs: the disc's browser, network library and
front end are in no directory of the online disc, and the game's calls of the library go to the hook. Death Tank Zwei
(patches/death-tank) is another program of the same disc and is not changed.

## What a session plays

The game's own menu for a call, worked with a pad: game type (DukeMatch, Cooperative Play), level, monsters, Start Game.
Player 1 works it and everybody sees it move; retail shows player 2 a still menu and "waiting". Then the game itself,
each console with its own player's view and a watcher with the one of the seat it watches, the pause menu (map,
crosshair, quit), the totals, the next level. "Would you like to play again?" with NO from either goes back to the menu,
not out of the room. The one-player game is on the disc too, outside a session.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py duke)
/usr/bin/python3 -I mkduke.py "SRC.cue" OUT                           # tools/mkonline.py SBDUKE SRC.cue OUT does it all
```

## Memory

Hook 0x06002E30-0x06002EFF and 0x06003000-0x06003FF7 around the library's table of calls (0x06002F00), bss from
0x06004000, the session's empty backup RAM 0x06004800-0x060052EB: the network library's place, free up to the game
(DUKE/0, 0x0600A300). Mailbox 0x06003FF8/0x06003FFC, the rig's 0x06005800.

## The hook

- The game trades a packet of 12 bytes each way once a picture (0x06002F1C) and plays by both: the pad, the object the
  console's player aims at, how many fields its last picture took (the slower one counts, so both move as fast), or a
  menu's choices. That call is the step; the packet goes as 32 bits: the pad, then 19 bits by its kind (pack). Its check
  of both games is left out, ours covers it.
- A step is a picture, whatever it takes: the menus' 60 a second, in play what the scene allows.
- Three menus of a call read this console's pad between their packets: they read the step's instead (hook_ring), so every
  console's menu moves alike, a watcher's too.
- 16 steps go by at the start before the game asks who it is, so that the helper has said who sits where.
- The view is a number the game reads afresh at every picture (0x06070B30): a swap sets it.
- Leaving a call (0x06002F78) goes back to where the main routine starts a game.
- A 3D pad's stick works as the direction pad: the packet has no room for its position.
- A session starts with no saved games or settings (patches/common/lssave.h); nothing is written to the console's own.

## Runs (emulator, 2026-12-25)

- Two consoles, one drive 300 ms slower, the players and objects compared at every step, random presses: 14,000 steps of
  co-op with deaths, restarts, quitting, "play again?" and new games; 5,000 of DukeMatch; in both modes a level's end (set
  off by hand), the totals and the next level: 4,000 steps each. What counts was equal. For the eye only, and different:
  the picture an object was last drawn with (+2), the angle a flat object faces (+48), a mark on the player shown.
- A room of three with the helper, 5,500 steps of co-op: the third console took seat 2 at step 1802, gave it back at 2403,
  took seat 1 at 3002, gave it back at 3602. No difference on any console, and all three came back to the room by
  A+B+C+Start.
- Not tried: a real Saturn; a level played to its real exit; a 3D pad.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id AF9B9A41, rig/swaproom.py --cut) in the menus: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. There is no room for it: 28 bytes of the hook's place are left. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
