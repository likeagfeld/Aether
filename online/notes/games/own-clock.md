# The game counts pictures instead of steps

Many games count fields (60 a second) in an interrupt and use that count for blinking, countdowns, speed or how long a menu waits. A console that waits for the line counts on, and the two differ.

**How to recognise it:** list every reader of the field count (SGL: 0x060FFC22) and of the picture chip's "finished drawing" bit (0x05D00010). In a run: `--hold` with `--jitter 0:0.4`; the first difference is often a menu timer or a camera.

| Kind | Game | Fix |
| --- | --- | --- |
| Menus, blinking and speeds read the field count | Fighters Megamix (21 places), Fighting Vipers (19), Winter Heat, Blast Chamber, Three Dirty Dwarves | point them at a count that goes up once per step |
| The camera or speed depends on whether the last picture was finished | Fighters Megamix, Fighting Vipers | the first player's answer goes along in a pad bit nobody uses |
| Odd and even pictures | Cotton Boomerang | use the step count |
| Work in the picture interrupt changes game state | Winter Heat, Guardian Force | move it into the step |
| Title or menu countdown starts the demo | most | hold it still, or let it run out at one step |

**Open:** Fire Pro Wrestling S, fields counted around loads. Cotton Boomerang, waits in loads and fades. Not every game's readers have been listed; the game's own notes say where they were.

**A frame wait in a loop.** A game may wait for more than one picture until its own screen has changed. If the hook's step sits in that wait, a console that is late takes a step more than the other. NiGHTS split at step 3,501 of a match that way. Four such loops call the same routine as the real frame end; the hook tells them apart by the address the call came from.
