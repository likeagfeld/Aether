# Movies together

Openings, cut scenes and endings run in a loop of their own, at each drive's speed. Three things have to match: when they start, who may skip, and when everybody is out.

**What we do about it**
1. The movie's pad question goes through `ls_ask()` (`common/lsnet.h`, `LS_MOVIE`): is this step's message here? It never waits, so the movie plays on, and a lost message is asked for again every half second.
2. **Anyone's Start skips it for everybody**, at the same step, because the skip comes from the shared pads.
3. A console that is out goes on stepping with the pad `LS_PAD_SYNC` until every console says so. Then all leave at one step.

A movie is never skipped by us: online plays like the normal game.

**What a skipped movie leaves behind.** Each console skips at a slightly different point of its own movie, so the memory the movie used differs afterwards. Most games clear it; some build new objects there *without* clearing and then read what was left. The split comes much later, far from the movie: in Saturn Bomberman at the last boss.
- Look for it when two consoles split after a movie and the differing bytes lie in the movie's buffers: run once with the movie skipped on both and once with it played to the end, and compare the memory right behind it (`twocon.py --hold --hold-from`).
- The fix: at the first step after the movie, zero what it used, on every console. Saturn Bomberman's tables (e319f747), Astal's `movie_sweep`. Only what the next program does not already need.

| State | Games |
| --- | --- |
| Done this way | Astal, Saturn Bomberman, Blast Chamber, Burning Rangers, Cho Aniki, Guardian Heroes, Keriotosse, The Legend of Oasis (attract) |
| Same result with their own code | Radiant Silvergun, Three Dirty Dwarves |
| Ends together, can't be skipped | Fire Pro Wrestling S (skipping left the title black) |
| Runs before the session | DoDonPachi's company movie |
| Attract switched off | Fighters Megamix, Virtua Fighter 2, Fighting Vipers |
| Opening not run online | WarCraft II |

**Not checked:** endings in Saturn Bomberman, Virtua Fighter 2, Street Fighter Alpha, Radiant Silvergun and Cho Aniki; any movies in Winter Heat, Battle Garegga, Guardian Force, Cotton Boomerang, Die Hard Arcade and Death Tank Zwei. One slower console in a movie is tried on the emulator only.
