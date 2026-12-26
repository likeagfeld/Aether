# Saves, above all at the start

A save holds options, records and unlocked characters. If two consoles load different ones, they differ from the first menu.

**What we do about it**
- The online disc has a **save name of its own** (`common/onlinesave.py`), so the player's retail save is never touched.
- The host's online save goes to everybody before the game starts. `common/lssave.h` answers the game's save calls from memory; only the host's console writes it back.
- Everything is open in the game's own new save, changed when the disc is built: [unlocks](unlocks.md).

**What the game does when it starts**
| Behaviour | Games |
| --- | --- |
| Shows a message or asks if there is no save, or a broken one | Virtua Fighter 2, Fighting Vipers, Fighters Megamix (message); Guardian Heroes (question, alike on all); Radiant Silvergun (broken save only); DoDonPachi (a check on each console's own memory, before the session); Blast Chamber (question if the memory is full or unusable) |
| Makes a new one, no question noted | Winter Heat, Cotton Boomerang, Death Tank Zwei |
| No saves online | Cho Aniki, Die Hard Arcade, Fire Pro Wrestling S, WarCraft II |
| Question or message at the start **not checked** | Saturn Bomberman, Street Fighter Alpha, Battle Garegga, Guardian Force, Burning Rangers, The Legend of Oasis, Three Dirty Dwarves; Keriotosse is noted as asking nothing online |

**Traps we have met**
- **A console starts without the shared save** (Blast Chamber v0.1): the hook then lets the game read that console's own memory. One showed a question, the other the title, with equal buttons. Since 2026-12-20 the start program always leaves a save, an empty one if fetching failed. If the fetch fails on one console only, that one still plays with an empty save.
- **The game reads its save twice** (Virtua Fighter 2). The hook gave the data once and let go; the second read failed, and the game said its data was broken and waited for Start. Fixed in the release (`vf2save.h` keeps it until the title); checked by replaying the calls. The line "Not fixed here" in the game's notes is out of date. So is "no save check at boot" in Blast Chamber's.
- **Large saves are slow:** about 450 bytes a second each way. Virtua Fighter 2's 11 KB takes about 50 seconds before the start.
- **Memory:** the save sits where the game's own files will land unless it is moved first (`hook_boot`).
- **Leaving during a write:** `LS_LEAVE_HOLD` lets the write finish.
- **A clock stamp in the save** differs per console: answer with the save's own date.
- A question before the first shared step is answered on each console alone. One that comes after it is answered by the shared pads.

**In a new game:** look for the BIOS calls at 0x06000354 and 0x06000358. None means no save. Then boot once with empty memory and once with a full one, and write down every message.
