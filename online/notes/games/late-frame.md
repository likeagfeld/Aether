# A late message pushes work into the next picture

If the hook waits for the other console with interrupts off, and the wait lasts past the end of a picture, the picture work it held back runs in the middle of the next one. You see jumps, bars or a flash. The game stays in step.

**How to recognise it:** `rig/lsharness.py ... --hold-wait` holds a wait on purpose; compare the pictures. Seen first in Per player rooms, where waits are more common.

| Game | What happened | Fix |
| --- | --- | --- |
| Saturn Bomberman | the ground jumped at the beam's line | the waiting scroll request is kept and given back afterwards (`wait_run` and `hook_getper` in `hook.c`) |
| Fire Pro Wrestling S | a picture shown a second time without fighters | the "picture due" flag is cleared before interrupts are let in |
| The Legend of Oasis | the room moved | no scroll copy after a late wait (`commit_late`) |
| Puzzle Fighter | a pass that a picture's end cuts in two never shows its picture: if every step came late, the screen stayed black while the game went on | after a late step, wait for the start of the next picture (`hook_pads`); while the display is off the status always says "between pictures", so look at that first |
| Guardian Heroes | no fault seen; by reading, one jump is possible after an opening or attract movie | not tested |

**No danger:** games that wait with interrupts on: Winter Heat, Fighters Megamix, Burning Rangers, Keriotosse.

**Not checked:** Virtua Fighter 2, Fighting Vipers, Street Fighter Alpha, Battle Garegga, DoDonPachi, Guardian Force, Cotton Boomerang, Cho Aniki, Radiant Silvergun, Die Hard Arcade, Blast Chamber, Death Tank Zwei, Three Dirty Dwarves, WarCraft II.

**For a new hook:** wait with interrupts on if you can. If you can't, look at what the picture interrupt writes to the picture chips.
