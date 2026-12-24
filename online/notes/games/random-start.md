# Random numbers

**How to recognise it:** find the generator (SGL's `slRandom` at 0x060FFF3C or 0x060FFF34, a C library's `rand`, or its own), then everything that writes its state. Look for a start from the clock, the beam position, a frame counter, or no start at all.

**What we do about it:** at the first shared step every hook writes the room's start value into the generator (`G.seed`, from the mailbox). Beyond that, four things have gone wrong:

| Trap | Game | Fix |
| --- | --- | --- |
| The start comes from the clock | Guardian Heroes, Burning Rangers | the call, or the clock the game reads, answers the same on all |
| Numbers are drawn while loading or waiting, once a field | Virtua Fighter 2, Fighting Vipers, Fighters Megamix, Burning Rangers, Keriotosse (lightning) | draw once per step, or give that effect its own generator |
| The beam position or idle time stirs the numbers | Battle Garegga | the stirring is off; the pool is filled from the start value |
| A register's leftover is used as a number | Burning Rangers (debris) | set the register first |

**Left as they are:** Saturn Bomberman (always starts at 1234) and Guardian Force (set to 0 at every scene). Same on all consoles, but every session has the same numbers.

**Not known:** Cho Aniki's generator was never found; Cotton Boomerang's is not in the notes. The retail start is not noted for Winter Heat, Street Fighter Alpha and Keriotosse, which doesn't matter online.

**Check word:** the generator's state is the cheapest check that two consoles agree, but it is blind where nothing is drawn (Fighters Megamix' menus). Add a counter or the players' positions.
