# The second processor

The Saturn has two. If both touch the same number, the order depends on timing, and timing differs between consoles.

**How to recognise it**
- On paper: who writes to `0x21000000` or `0x21800000`, or starts it (SMPC command 2)? What does it run, and which data does it share?
- In a run: `rig/twocon.py --watch-read LO:HI --watch-write LO:HI` on the shared address (the core needs the watch patch), with slow frames on one side (`--cache 0:MODE`, `--jitter 0:0.4`).

| Game | What it does | State |
| --- | --- | --- |
| Virtua Fighter 2 | draws player 2's hair and took numbers from the shared generator: 10 of 10 test sessions split | fixed: it has a generator of its own (`vf2_rand` in `hook.c`); 0 of 14 after. Other shared data not looked for |
| Guardian Heroes | runs a list of jobs; two writers damaged the list and the game hung | fixed: the hook holds back the picture interrupts |
| Street Fighter Alpha | unpacks files, also over Aether's return code | handled when leaving: wait for it, then put the code back (`sfa_igr.h`) |
| Burning Rangers | draws the map; its number of jobs differs per console | no effect on the game seen |
| Death Tank Zwei | draws smoke | harmless |
| Battle Garegga, DoDonPachi, Guardian Force, Radiant Silvergun | the library's own work only | harmless; three of Silvergun's stages start it themselves, not read |
| Die Hard Arcade | counts while idle | harmless |
| Blast Chamber | runs 11 jobs in a match, sharing some variables | no effect on the game in six runs with changed timing |
| NBA Jam TE (planned) | unpacks pictures; the game waits for it | harmless by reading |
| Astal (planned) | works out which objects are near the screen while the first goes on | may race; wait for it straight away |

**Not checked:** Fighters Megamix, Fire Pro Wrestling S (listed as open), Fighting Vipers (only that it leaves the random number alone, one fight), Winter Heat, Saturn Bomberman, Keriotosse, Cotton Boomerang, Cho Aniki, The Legend of Oasis, Three Dirty Dwarves, WarCraft II. **Megamix matters most:** it has two splits that nobody has explained.
