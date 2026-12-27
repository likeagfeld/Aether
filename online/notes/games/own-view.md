# A full screen for each player, and whose view it is

Most games for two draw both players on one screen, split in two. Online each player should get a full screen. Both consoles still calculate the whole game from the same pads; only the drawing differs.

**Look for these, best first**
1. **The game has a race or fight for two consoles on a cable or the modem.** It draws one player's view already. Start the normal menu's mode for two, switch the race to that type when it loads, and switch back when it ends, so that menus and results stay the normal ones. Leave its exchange of messages off and fill its input records from our step. Sega Rally Plus (mode 10 to 12), Daytona (mode 2 to 3).
2. **Only a split screen, but the camera and the drawing take "which player" as a parameter or a pointer.** Draw one pass with the own camera and skip the other. That is also how a known patch of Touge King the Spirits does it.
3. **One variable says "two players" everywhere.** Give what draws, and what sets the screen up, a copy that says "one player", and leave the rules the real one. Sonic R (`hook_two`, `VIEW` in `mksonr.py`): 22 places changed.

4. **The two halves are drawn in two passes, one after the other.** Let the own pass draw over the whole screen and the other one draw nothing. NiGHTS: the game itself has a switch for "this pass draws nothing" (one player: first pass calculates, second draws), and its floor and sky have a one-player way. About 20 places of code, changed in memory only while the match for two runs in a session, and back after it; so without a session the disc still splits the screen.

**What the second view does besides drawing.** Read its pass before you drop it. In Sonic R the second processor takes the pads, moves both cameras and counts the turns in it: we let it run and throw away what it drew.

**Traps we have met**
| Trap | Seen as | Fix |
| --- | --- | --- |
| Tables with room for two half screens get two whole ones | the second processor crashes at the first picture | calculate the own view's lines only |
| A "once a picture" counter is counted once a view | scenery missing for player 1, timers twice as fast | call it in one pass only |
| Screen height set once when the race loads | sky and ground at the wrong height | set-up asks "one player" too |
| The display counts while it draws (rings, 100 rings) | consoles differ in the players' records | run it for both players, the own one last |
| What the split screen hid below its edge comes into view | the one-player clock and dash bar in player 2's picture (NiGHTS) | put them below the whole screen |
| The own list is handed over in the middle of its making | nearly everything missing for one picture after a hiccup | only the finished own pass says "ready" |
| The other view's drawing also moves things the player rides into, by random numbers | the consoles part when one leaves that pass out | run both passes in order on every console, the other one without drawing a model (Manx TT, `pass`) |
| A number is only drawn when it changes | after a live swap the console shows the old player's place | start the game's own redraw when the seat changes (Manx TT, `PLACE_SHOWN`) |
| Code changed in memory stays old in a processor's cache | the change works on one of the two processors | purge both: the second one in its first job of the next picture |
| The two labels WIN and LOSE sit in the two halves | both on each console | draw the own one, in the middle |

**The view follows the seat, not the console.** `LS_PLACE` in `lsnet.h`: the helper says which seat a console plays, at the start and after a live swap (`S.place`, 1 or 2; a watcher gets none and keeps what it had). Read it at every step and set the car, side or camera from it. An analog pad's type belongs to the seat too: Daytona sets the car up again when the kind of pad changes.

**A watcher goes through the views with L and R** (Sega Rally, `claude/watch-view`, 2026-12-27): `LS_VIEW` beside `LS_PLACE`, and once a step `G.seat = ls_view(G.seat, the byte of our own pad with R 0x80 and L 0x08);` in place of the lines that take the seat from `S.place`. Nothing else to redraw: a live swap already moves the view at any step. Players who left are passed when the helper says who they are (`claude/helper-watch-view`). Each game that gets it needs a new id. The other games with a view per player (Sonic R, Street Racer, Virtual-On, NiGHTS, Manx TT, Duke Nukem 3D, Virtua Racing, Daytona) wait until Rally's has been seen on real Saturns; Burning Rangers is not to be touched.

**The check must leave out what belongs to the view**, or it reports a split that is none: a player's place on the screen, "is in the picture" marks, the camera's data, transfer queues. First compare all of the game's memory (`rig/twocon.py --hold --hold-from N --after 99999`), look at each first difference and who writes it, then decide. Never leave out a field just because it differs.

More people than two: [more-players](more-players.md).
