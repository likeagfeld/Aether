# The games at a glance

What each patch has to deal with, read from the hooks and the notes per game on `claude/release-0.3b7` (369c47ca8, 2026-12-24). **"Not checked" means that neither the code nor the notes settle it.** Nobody should read it as "no". When you find an answer, change the cell here and the game's own notes.

New game? Go through [the checklist](new-game.md). Problems and their fixes, one file each:

| File | What it is about |
| --- | --- |
| [drive-waits](drive-waits.md) | The game waits for its own disc drive, a track or a voice |
| [random-start](random-start.md) | Random numbers that start or run differently |
| [second-processor](second-processor.md) | The second processor shares something with the first |
| [own-clock](own-clock.md) | The game counts pictures, not steps |
| [late-frame](late-frame.md) | A late message pushes the picture's work into the next picture |
| [movies-together](movies-together.md) | Openings and endings that must start, skip and end together |
| [save-at-start](save-at-start.md) | The game reads, makes or asks for a save at the start |
| [pads](pads.md) | Pads, multitaps and the 3D pad |
| [leaving](leaving.md) | A+B+C+Start and the way back to Aether |
| [finding-a-split](finding-a-split.md) | How to find out why two consoles differ |
| [sega-online-versions](sega-online-versions.md) | How Sega's own online Decathlete and Sega Rally work, and what to learn from them |

## Games played step by step

"Seeded" = every console gets the room's start value. "Shared" = every console plays with the host's save and only the host's is written. "Late picture" is [this fault](late-frame.md). Room = bytes left for our code in the build of 2026-12-24 (`common/hooksize.py`); the hooks have not changed since.

| Game | Players and multitap | Sega library | Music | Waits for its own drive or music | Save | Random start | Steps per second | Second processor | Late picture | Movies | Room left |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [Saturn Bomberman](../../patches/bomberman/NOTES.md) | 10. Two six-player taps, made up online | SBL | CD tracks and streams from data | **Open:** the last two bosses and the credits split with a slower drive (emulator); fixed on a branch, holds on the emulator | Shared (12 B). Question at start: not checked | Fixed value 1234; left as it is | 60 in play, 46-50 with ten bombers | Not checked | Fixed | Played, anyone skips for all | 4,904 B, boot part 296 B |
| [Winter Heat](../../patches/winter-heat/NOTES.md) | 4. One tap | SGL and SBL | CD tracks | None; equal with a slower drive (emulator); loads and stopping a voice stand still without a step | Shared (2,244 B). Makes a new one, no question seen | Seeded at the title; retail start not checked | 30 in events | Library's drawing only, by reading | Not masked | Not checked | 396 B |
| [Guardian Heroes](../../patches/guardian-heroes/NOTES.md) | 6 in versus, 2 in story. One tap | SBL | CD tracks | **Open:** background reads in some story scenes stop a console whose drive reports late; fixed on a branch. Music: none found by reading | Shared (1,160 B). **Asks at start**, alike on all | Clock on the retail disc; seeded | 60 | Yes, a job list; two writers damaged it, fixed | By reading: safe but for one jump after a movie | Played, anyone skips for all | 332 B, data 40 B |
| [Fighters Megamix](../../patches/megamix/NOTES.md) | 2. No tap | SGL and SBL | CD tracks | Loads block; music: none found by reading | Shared (1,396 B). **Message at start** if there is none | Seeded at the title | 30 in menus, up to 60 in fights | **Open:** runs player 2's fight step; four races, fixed on a branch, holds on the emulator | Not masked | Attract off; others not checked | 12 B |
| [Virtua Fighter 2](../../patches/virtua-fighter-2/NOTES.md) | 2. No tap | SGL | Not checked | Loads take one step on every console; music: none found by reading | Shared (11,432 B). **Message at start**, see [save-at-start](save-at-start.md) | Seeded at the title | Not checked | Runs player 2's step; random numbers fixed. **Open:** splits when player 1 crouches or guards during an attack; fixed on a branch, holds on the emulator | Not checked | Attract off; ending not checked | 456 B |
| [Fighting Vipers](../../patches/fighting-vipers/NOTES.md) | 2. No tap | SGL | CD tracks | As Virtua Fighter 2; music: none found by reading | Shared (3,088 B). **Message at start** if there is none | Seeded | Not checked | **Open:** the same four races as Megamix, fixed on a branch, holds on the emulator | Not checked | Attract off; others not checked | 1,024 B |
| [Street Fighter Alpha](../../patches/street-fighter-alpha/NOTES.md) | 2. No tap | SBL | CD tracks | Fixed: the step waits for the music's command. A drive fault would hold it for good | Shared (2,004 B). Question at start: not checked | Seeded; retail start not checked | Not checked | Yes, unpacks files; also over Aether's return code, handled | Not checked | Opening in step; skipping not checked | 96 B |
| [Battle Garegga](../../patches/battle-garegga/NOTES.md) | 2 | SGL | CD tracks | None; equal with a slower drive (emulator) | Shared (5,328 B). Question at start: not checked | Never seeded, stirred by the beam position; seeded | Not checked | Idle | Not checked | Not checked | 188 B |
| [DoDonPachi](../../patches/dodonpachi/NOTES.md) | 2 | SGL | CD tracks | Fixed for loads; music: none; equal with a slower drive (emulator). Its check gives a false alarm there, fixed on a branch | Shared (448 B). Own check before the session, can ask | Table, starts at a constant; seeded | Not checked | Library's work only | Not checked | Company movie runs before the session | 200 B |
| [Guardian Force](../../patches/guardian-force/NOTES.md) | 2 | SGL, own kernel | Sequenced | The ending waits for the music's end; equal with a slower drive (emulator) | Shared (464 B). Question at start: not checked | Set to 0 at every scene; left as it is | Not checked | Library's work only | Not checked | Not checked | 204 B |
| [Cotton Boomerang](../../patches/cotton-boomerang/NOTES.md) | 2 | SGL and SBL files | Not checked | **Open:** loads and fades count each console's own fields | Shared (1,624 B). Makes a new one, no question seen | Not checked | Not checked | Not checked | Not checked | Not checked | 31,428 B |
| [Cho Aniki](../../patches/cho-aniki/NOTES.md) | 2 | Not checked | CD tracks; movies | None seen with one slower drive, stage 1 and movies only | None | Not found | Not checked | Not checked | Not checked | Played, anyone skips for all | 92 B |
| [Radiant Silvergun](../../patches/radiant-silvergun/NOTES.md) | 2 | SGL | CD tracks; movies | Fixed: shared wait | Shared (1,868 B). Asks only if the save is broken | Set to 0; seeded (two of them) | 60 | Library's work; three stages' own calls not read | Not checked | Played, anyone skips for all | 16 B |
| [The Legend of Oasis](../../patches/legend-of-oasis/NOTES.md) | 2. Second player is a copy of the first | SBL | Sequenced; movie from data | Fixed for the movie | Shared (696 B). Question at start: not checked | Fixed value; seeded | 59 (emulator, experiment log) | Not checked | Fixed | Attract: anyone skips for all | 12 B, others 0 |
| [Die Hard Arcade](../../patches/die-hard/NOTES.md) | 2 | SBL | CD tracks on the disc; use in play not checked | Fixed: early loading switched off. The attract still streams | None | From the step count; seeded | 30 in play | Idle counters only | Not checked (step runs in the main program) | Not checked | 1,924 B |
| [Burning Rangers](../../patches/burning-rangers/NOTES.md) | 2 | Its own | Sound chip; voices and movies from data | Fixed for voices and scene cuts. Other stream checks **open** | Shared (1,856 B). Question at start: not checked | Three generators, two from the clock; seeded | 20, credits 30, movies 60 | Yes, draws the map; differs by timing, no effect seen | Not masked | Played, anyone skips for all | 1,292 B, boot part 72 B |
| [Blast Chamber](../../patches/blast-chamber/NOTES.md) | 4. Game's own tap mode | SGL | CD tracks; which plays when not checked | None found by reading | Shared (912 B). **Asks at start** if the memory it sees is full or unusable | Never seeded; seeded | 20 in a match, 60 in menus | Runs 11 jobs in a match; no effect seen in six disturbed runs | Not checked | Played, anyone skips for all | 12 B and 8 B |
| [Death Tank Zwei](../../patches/death-tank/NOTES.md) | 7. Two six-player taps, made up online | SBL | CD tracks | Fixed at the title; one more place takes no steps | Shared (3,200 B). Makes one without asking | Table, always from 0; seeded | 60 | Draws smoke only | Not checked | Not checked | 1,428 B |
| [Fire Pro Wrestling S](../../patches/fire-pro-s/NOTES.md) | 6. One six-player tap | SBL | Streamed from data | One check in the opening unresolved; matches and loads equal with a slower drive (emulator) | None online | From the frame count; seeded | 60 at most (one per picture); measured rate not checked | **Open** | Fixed | Opening ends together; skipping dropped (black title) | 1,196 B |
| [Keriotosse](../../patches/keriotosse/NOTES.md) | 4 | SGL | CD tracks | Fixed: the track's end is counted in steps | Shared (92 B). No question online | Seeded; retail start not checked | 30 in the versus menu; play not checked | Not checked | Not masked | Opening: anyone skips for all | 10,888 B |
| [Three Dirty Dwarves](../../patches/three-dirty-dwarves/NOTES.md) | 3. Game's own mode | SBL | CD tracks; movies from data | Fixed: background reads end on one step | Shared (9 B). No question seen | Fixed value; seeded | 60 (real play, experiment log) | Not checked | Silence during loads, mostly fixed | Skipped for all; ending leaves at one step | 8,172 B |
| [WarCraft II](../../patches/warcraft-ii/NOTES.md) | 2. Its own network mode, not lockstep | SGL and SBL | Not checked | Not checked | None online, no question | Its own seed, from the first console | Not checked | Not checked | Not checked | Opening not run | Not checked |
| Decathlete (branch `claude/decathlete`) | 2. No tap | SGL and its own file code | CD tracks | Fixed: the loading screen before an event waits for each console's own drive | Shared (1,208 B). No question seen | Library's; seeded | 60 in play, about 30 on some event screens | Library's drawing only, by reading | Not checked | None | 332 B |
| NBA Jam TE (planned) | 4. One tap, made up online | Its own, with SBL file code | CD tracks | None found by reading | 1,490 B; question at start not checked | Never seeded; seeded in the old patch | 60 in menus, 30 in play | Unpacks pictures; waited for | Not masked in the old patch | Not checked | 52 KB |
| Astal (planned) | 2. Second pad takes over the bird | SBL | Streamed from data | **Yes:** voices, scenery and pause | None found | Fixed value, again at every stage | Not checked | Yes, works out what is near the screen; may race | Not checked | In four places, to be done | 42 KB, not proven free |

NBA Jam TE has an old patch that was never merged (switchboard `c6b2ee0`); Astal has been read, not begun. Their values come from the program files, not from a run on today's code.

## Older discs that use the game's own online mode

These pass the disc's own network messages through the helper. They have no hook and no notes here, so nothing in the table above has been checked for them: library, music, waits, save, random start, steps, second processor, late picture, movies and room are all **not checked**. All are for two players. They are to be replaced by versions with our own networking.

Virtual-On, Daytona USA Circuit Edition, Puzzle Bobble 3, Sega Worldwide Soccer 98, Shadows of the Tusk, Sega Rally Championship Plus, Virtua Fighter Remix, Decathlete, Puyo Puyo Sun.
