# The second processor

The Saturn has two. If both touch the same number, the order depends on timing, and timing differs between consoles.

**How to recognise it**
- On paper: who writes to `0x21000000` or `0x21800000`, or starts it (SMPC command 2)? What does it run, and which data does it share?
- In a run: `rig/twocon.py --watch-read LO:HI --watch-write LO:HI` on the shared address (the core needs the watch patch), with slow frames on one side (`--cache 0:MODE`, `--jitter 0:0.4`). Making one processor late on purpose finds far more: see [the runs](../experiments/late-second-processor.md).

| Game | What it does | State |
| --- | --- | --- |
| Virtua Fighter 2 | runs player 2's fight step beside player 1's, and draws his hair | random numbers fixed (`vf2_rand` in `hook.c`): 10 of 10 test sessions split before, 0 of 14 after. In the release each step also reads the other fighter while he changes (crouch 0x060632B6, head 0x06063256): splits with an uneven line alone. Fixed in batch 1 (`claude/next-helper`): each step gets a copy of the other fighter; equal at every step on the emulator |
| Fighting Vipers | runs player 2's fight step | fixed in batch 1: random numbers, walls, hit spheres and the two halves of the hit test fixed, and a copy of the other fighter; equal at every step on the emulator |
| Fighters Megamix | runs player 2's whole fight step beside player 1's | fixed in batch 1: the same four places, and a copy of the other fighter. Release 0.3b7 splits on the emulator with the second processor 200 cycles late (hits) or 600 (walls); the fix holds up to 800. Could explain the two splits of November |
| Guardian Heroes | runs a list of jobs; two writers damaged the list and the game hung | fixed: the hook holds back the picture interrupts |
| Street Fighter Alpha | unpacks files, also over Aether's return code | handled when leaving: wait for it, then put the code back (`sfa_igr.h`) |
| Burning Rangers | draws the map; its number of jobs differs per console | no effect on the game seen |
| Death Tank Zwei | draws smoke | harmless |
| Winter Heat, Battle Garegga, DoDonPachi, Guardian Force, Radiant Silvergun | the library's own work only | harmless; three of Silvergun's stages start it themselves, not read |
| Die Hard Arcade | counts while idle | harmless |
| Blast Chamber | runs 11 jobs in a match, sharing some variables | no effect on the game in six runs with changed timing |
| NBA Jam TE (planned) | unpacks pictures; the game waits for it | harmless by reading |
| Astal | fades the screen, and works out which objects are near it while the first goes on | fixed: `hook_job` waits for the objects straight away and purges the cache; the fade works on a copy handed over between two steps |
| Sonic R | takes the pads, moves both cameras, moves the runners and draws, once per view | harmless: the main one waits for it. But its second pass can't be dropped, see [own-view](own-view.md) |

**Not checked:** Fire Pro Wrestling S (listed as open), Saturn Bomberman, Keriotosse, Cotton Boomerang, Cho Aniki, The Legend of Oasis, Three Dirty Dwarves, WarCraft II.
