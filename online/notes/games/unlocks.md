# Everything open from the start

**The rule** (the user, 2026-12-13): every online disc starts with all characters, cars, courses, modes and options open, in its own fresh save. The player's retail save is never touched, and a host's online save that already exists is never changed.

**How it works on every console:** a host without a save shares "none", so each console's game makes its own fresh one. If the disc's fresh save is open, all of them are open and equal, and the session needs nothing extra. A save made with an older disc keeps its locks.

## Four ways, cheapest first
| Way | Games |
| --- | --- |
| The fresh save is a block of data in a file: change its bytes when the disc is built (`onlinesave.poke`) | Fighters Megamix, Fighting Vipers, Battle Garegga |
| The game's code writes it: change that code in place | Guardian Heroes, Radiant Silvergun |
| The game's routine for a fresh save runs through the hook, which then sets the bytes | Street Fighter Alpha, Cotton Boomerang, Sonic R |
| The session reads no save: set the starting values in `hook_boot`, or change the check | Keriotosse; next Virtual-On, Puzzle Bobble 3, Virtua Fighter Remix |

**Finding the bytes:** from the save's name to its read and write (`who.py`), from there to the block, then to who fills it when nothing is found. Published cheat codes (`tools/data/cheats`, read with `omsat.cheatpak.read_pak`) often name the very address: Sonic R's are 0x0600B1C1 and 0x0600B1C3.

**Traps**
- There may be a **second place** that makes a fresh save: Sonic R has one for a file erased in its LOAD DATA menu.
- Set what opens things, not what counts as won. Sonic R's emeralds stay to be collected, and its courses are set to four won, not five.
- A game may compare for "exactly all", or refuse values it doesn't know (Guardian Heroes' roster bytes must be 0 or 1).
- The disc's contents change, so it gets a new match id.

**Test:** no save on either console, look at every menu that had something locked, then start for two with something that was locked and compare the steps.

## Left to do, the most locked content first
What is locked comes from our notes, Aether's cheat data and public cheat pages. The code has been read only where an address stands.

| Game | Locked in the retail game | Known so far |
| --- | --- | --- |
| Shadows of the Tusk | Most characters: won in the story, some only in Ante | Save 2,592 bytes, players and decks. A complete save exists on SegaSaturnShiro (Knight0fDragon), a guide to the layout |
| Burning Rangers | Missions 2 to 4, MAIL, SUB-GAME | Cheat code: 0x060EE1F4 and 0x060EE1F6 in the save, three places in the menu. A fresh save's first game is the training |
| Daytona USA C.C.E. | The super car, two horses | Codes by button, or first on all courses. The car is 0x002FC21C: 9 and 10 are the horses |
| Sega Rally Plus | Lakeside, the Stratos | Codes by button, or won in the championship. The cheat codes are for the plain edition |
| Puzzle Bobble 3 | Another World (code A, Left, Right, A at the title), hidden characters | Which characters: not checked. No save in a session |
| Virtual-On | Jaguarandi | Down+L+R at the title. No save in a session |
| Virtua Fighter Remix, Virtua Fighter 2 | Dural | Down, Up, Right, A+Left at the select screen; works online today through the shared pads |
| Puyo Puyo Sun | Satan, Carbuncle | Hold Start on a portrait; should work online today, not tried |

**Not checked yet:** Blast Chamber, Three Dirty Dwarves (level password MOSHOLU, entered from the options), The Legend of Oasis, Sega Worldwide Soccer 98, Duke Nukem 3D, Decathlete.

**Nothing to open:** Saturn Bomberman, Winter Heat, DoDonPachi, Guardian Force, Cho Aniki, Die Hard Arcade, Death Tank Zwei, WarCraft II, Astal.
