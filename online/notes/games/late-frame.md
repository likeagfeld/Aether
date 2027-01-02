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

**With interrupts on there is another fault.** The picture interrupt goes on while the step waits. If it sends the next frame's scroll and brightness, but the sprites have to wait for the frame to be ready, backdrop and figures stand apart as long as the wait lasts. Runs: [backdrop and figures apart](../experiments/backdrop-apart.md).

| Game | What happened | State |
| --- | --- | --- |
| Winter Heat | the step waits before the library's frame end; in the events the picture changes only with a finished frame, so mountains, sky and brightness were 1 to 3 pictures ahead | fixed on `claude/winter-heat-both` (`next_in_step` in `hook.c`), in no release yet |
| Decathlete | the same step in the same library, but the picture changes every 1/60 s and the athletes keep up | no fault, run. Winter Heat's fix would bring one in |
| Virtua Fighter 2 | the step comes after the frame end, and the picture changes every 1/60 s: in a wait the fighters are one step ahead of ring and backdrop | seen in numbers, not by eye; the game's own slow frames should do the same, by reading; not fixed |
| Duke Nukem 3D | sky and walls change together | no fault, run |

**No fault, by reading the game's code:** Sega Rally, Sonic R, Street Fighter Alpha (sent only with a finished frame), Battle Garegga, Virtual-On, Manx TT. **By reading the hook only:** Burning Rangers, Astal, Death Tank Zwei, Die Hard Arcade, NiGHTS, Street Racer, Three Dirty Dwarves, Virtua Racing (the step comes after the frame is over).

**Like Virtua Fighter 2 if the picture changes every 1/60 s, not run:** Fighting Vipers, Fighters Megamix, DoDonPachi, Guardian Force, Radiant Silvergun, Cotton Boomerang, Blast Chamber, Keriotosse. Cho Aniki's step comes after its frame wait too; its library is another one.

**For a new hook:** wait with interrupts on if you can. If you can't, look at what the picture interrupt writes to the picture chips. Either way compare the pictures of a play with late steps with those of one without.
