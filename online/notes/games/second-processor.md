# The second processor

The Saturn has two. If both touch the same number, the order depends on timing, and timing differs between consoles.

**How to recognise it**
- On paper: who writes to `0x21000000` or `0x21800000`, or starts it (SMPC command 2)? What does it run, and which data does it share?
- In a run: `rig/twocon.py --watch-read LO:HI --watch-write LO:HI` on the shared address (the core needs the watch patch), with slow frames on one side (`--cache 0:MODE`, `--jitter 0:0.4`).

| Game | What it does | State |
| --- | --- | --- |
| Virtua Fighter 2 | draws player 2's hair and took numbers from the shared generator: 10 of 10 test sessions split | fixed: it has a generator of its own (`vf2_rand` in `hook.c`); 0 of 14 after. **Open**, by reading: both processors work out the move a hit gives at 0x06025244, and share the flags 0x060621AC and 0x060632AC; matters only if both fighters are hit in one step |
| Fighting Vipers | runs player 2's fight step | **open**, by reading: the same three faults as Megamix (wall height 0x060666C8, hit spheres 0x060E04C0, `slRandom` in replays, a wall K.O. and one move). One fight without any of these never touched the random number |
| Fighters Megamix | runs player 2's whole fight step beside player 1's | **open**, found by reading, fix written, not run: (1) both use one wall height, 0x0606920C, which matters at a K.O. through a wall; (2) player 2's hit sphere at 0x060E14CC may be read before it is finished; (3) both draw `slRandom` when dust rises. Would explain the two splits of November |
| Guardian Heroes | runs a list of jobs; two writers damaged the list and the game hung | fixed: the hook holds back the picture interrupts |
| Street Fighter Alpha | unpacks files, also over Aether's return code | handled when leaving: wait for it, then put the code back (`sfa_igr.h`) |
| Burning Rangers | draws the map; its number of jobs differs per console | no effect on the game seen |
| Death Tank Zwei | draws smoke | harmless |
| Winter Heat, Battle Garegga, DoDonPachi, Guardian Force, Radiant Silvergun | the library's own work only | harmless; three of Silvergun's stages start it themselves, not read |
| Die Hard Arcade | counts while idle | harmless |
| Blast Chamber | runs 11 jobs in a match, sharing some variables | no effect on the game in six runs with changed timing |
| NBA Jam TE (planned) | unpacks pictures; the game waits for it | harmless by reading |
| Astal (planned) | works out which objects are near the screen while the first goes on | may race; wait for it straight away |

**Not checked:** Fire Pro Wrestling S (listed as open), Saturn Bomberman, Keriotosse, Cotton Boomerang, Cho Aniki, The Legend of Oasis, Three Dirty Dwarves, WarCraft II.
