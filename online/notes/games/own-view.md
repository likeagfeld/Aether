# A full screen for each player, and whose view it is

Most games for two draw both players on one screen, split in two. Online each player should get a full screen. Both consoles still calculate the whole game from the same pads; only the drawing differs.

**Look for these, best first**
1. **The game has a race or fight for two consoles on a cable or the modem.** It draws one player's view already. Start the normal menu's mode for two, switch the race to that type when it loads, and switch back when it ends, so that menus and results stay the normal ones. Leave its exchange of messages off and fill its input records from our step. Sega Rally Plus (mode 10 to 12), Daytona (mode 2 to 3).
2. **Only a split screen, but the camera and the drawing take "which player" as a parameter or a pointer.** Draw one pass with the own camera and skip the other. That is also how a known patch of Touge King the Spirits does it.
3. **One variable says "two players" everywhere.** Give what draws, and what sets the screen up, a copy that says "one player", and leave the rules the real one. Sonic R (`hook_two`, `VIEW` in `mksonr.py`): 22 places changed.

**What the second view does besides drawing.** Read its pass before you drop it. In Sonic R the second processor takes the pads, moves both cameras and counts the turns in it: we let it run and throw away what it drew.

**Traps we have met**
| Trap | Seen as | Fix |
| --- | --- | --- |
| Tables with room for two half screens get two whole ones | the second processor crashes at the first picture | calculate the own view's lines only |
| A "once a picture" counter is counted once a view | scenery missing for player 1, timers twice as fast | call it in one pass only |
| Screen height set once when the race loads | sky and ground at the wrong height | set-up asks "one player" too |
| The display counts while it draws (rings, 100 rings) | consoles differ in the players' records | run it for both players, the own one last |
| The two labels WIN and LOSE sit in the two halves | both on each console | draw the own one, in the middle |

**The view follows the seat, not the console.** `LS_PLACE` in `lsnet.h`: the helper says which seat a console plays, at the start and after a live swap (`S.place`, 1 or 2; a watcher gets none and keeps what it had). Read it at every step and set the car, side or camera from it. An analog pad's type belongs to the seat too: Daytona sets the car up again when the kind of pad changes.

**The check must leave out what belongs to the view**, or it reports a split that is none: a player's place on the screen, "is in the picture" marks, the camera's data, transfer queues. First compare all of the game's memory (`rig/twocon.py --hold --hold-from N --after 99999`), look at each first difference and who writes it, then decide. Never leave out a field just because it differs.

More people than two: [more-players](more-players.md).
