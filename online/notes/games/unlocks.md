# Everything open from the start

**The rule** (the user, 2026-12-13): every online disc starts with all characters, cars, courses, modes and options open, in its own fresh save. The player's retail save is never touched, and a host's online save that already exists is never changed.

**How it works on every console:** a host without a save shares "none", so each console's game makes its own fresh one. If the disc's fresh save is open, all of them are open and equal, and the session needs nothing extra. A save made with an older disc keeps its locks.

## Four ways, cheapest first
| Way | Games |
| --- | --- |
| The fresh save is a block of data in a file: change its bytes when the disc is built (`onlinesave.poke`) | Fighters Megamix, Fighting Vipers, Battle Garegga |
| The game's code writes it: change that code in place | Guardian Heroes, Radiant Silvergun, Burning Rangers, Shadows of the Tusk, Sega Rally Plus, Three Dirty Dwarves |
| The game's routine for a fresh save runs through the hook, which then sets the bytes | Street Fighter Alpha, Cotton Boomerang, Sonic R; Daytona sets a count before every program |
| The session reads no save: set the starting values in `hook_boot`, or change the check | Keriotosse |

**Finding the bytes:** from the save's name to its read and write (`who.py`), from there to the block, then to who fills it when nothing is found. Published cheat codes (`tools/data/cheats`, read with `omsat.cheatpak.read_pak`) often name the very address: Sonic R's are 0x0600B1C1 and 0x0600B1C3.

**Traps**
- There may be a **second place** that makes a fresh save: Sonic R has one for a file erased in its LOAD DATA menu.
- Set what opens things, not what counts as won. Sonic R's emeralds stay to be collected, and its courses are set to four won, not five.
- A game may compare for "exactly all", or refuse values it doesn't know (Guardian Heroes' roster bytes must be 0 or 1).
- The disc's contents change, so it gets a new match id.
- The id's sum covers the start-up file, the hook and the first program only. When only another file changes (Shadows of the Tusk), the id stays the same by itself: then the new one is the disc's data sum.
- A disc that is out keeps its id until the release; the next one waits in `NEXT_IDS` and in the helper beside it. Tables by id (`ROOM_ID_PAD`) need the new one too.
- "Story done" can take the story away: Tusk then starts at the last stage. Look at what the game does with the flag.
- A cheat mode may switch saving off (Three Dirty Dwarves). Better the state the game itself reaches.
- Look at the pictures of a compared run: one of Sega Rally's 6,000 equal steps had never left a menu.

**Test:** no save on either console, look at every menu that had something locked, then start for two with something that was locked and compare the steps.

## Where each game stands (2026-12-26)

**Open now** on `claude/unlocks`, on the emulator; the discs change with the next update:

| Game | What is open | How |
| --- | --- | --- |
| Sonic R | All runners and courses | The hook sets the fresh save's bytes |
| Shadows of the Tusk | 99 of all 40 characters, Ante | ED.BIN holds the makers' own cheat right behind the code for a new player; its conditions are skipped |
| Burning Rangers | All missions, password, sub-game, music | The routine that empties a save slot also stores "all missions done" |
| Daytona USA C.C.E. | The super car, both horses | 0x002FC08A says how many cars follow the first eight; the hook sets 3 before every program |
| Sega Rally Plus | Lakeside, the Stratos | The save's loader sets both flags (0x060C2062) in place of clearing one that is never saved |
| Three Dirty Dwarves | All 15 levels, 7 on easy | The fresh record says "level 15 reached" |

With Daytona and Sega Rally an older save has them too.

**Can't be opened by a setting:** Jaguarandi in Virtual-On. A session runs the disc's network game, whose folder has none of her model, move or picture files; the normal game's folder has them. She would have to be ported into the network game.

**Only behind the game's own button code:**

| Game | Locked in the retail game | Known so far |
| --- | --- | --- |
| Virtua Fighter Remix, Virtua Fighter 2 | Dural | Down, Up, Right, A+Left at the select screen; works online today through the shared pads |
| Puyo Puyo Sun | Satan, Carbuncle | Hold Start on a portrait; should work online today, not tried |

**Nothing to open:** Saturn Bomberman, Winter Heat, DoDonPachi, Guardian Force, Cho Aniki, Die Hard Arcade, Death Tank Zwei, WarCraft II, Astal, Puzzle Bobble 3 (all 8 characters are on the select screen; Another World is one-player puzzles), Blast Chamber (only Solo Survivor locks chambers), Duke Nukem 3D (the menu for a call lists every level but Urea 51, skipped by name), Decathlete (the USA disc keeps only the hidden athlete's voice, says a published look at its code), The Legend of Oasis (an adventure). Sega Worldwide Soccer 98: no code is published and the disc's texts name no hidden team; its code was not read for it.
