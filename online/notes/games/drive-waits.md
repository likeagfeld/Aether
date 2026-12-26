# The game waits for its own disc drive or music

Two consoles never finish reading, playing or speaking at the same moment: other drives, other cards (Satiator, Fenrir, MiSTer), a worn disc. If the game goes on when *its own* drive is done, the consoles go on at different steps and stay apart.

**How to recognise it**
- On paper: look for every reader of the drive's status (`0x25890008`, `0x25890018` or the library's status call) and of a stream's "finished" answer, outside the file library itself.
- In a run: `rig/twocon.py GAME disc out --hold --cd-delay 0:400`, then with seat 1. A split at the first music change is this. Play past the first boss: Saturn Bomberman's splits come only at the end of the game.
- A script must keep the pad's spare bits as the hook sends them (Radiant Silvergun, Burning Rangers), or the shared wait never ends.

**What we do about it**
| The game | Fix | Where |
| --- | --- | --- |
| loads a file and stands still meanwhile | nothing: no step is taken, so no console gets ahead | most games |
| reads in the background and asks "done?" | finish the read at the first question | DoDonPachi, Guardian Heroes (see Open), Die Hard Arcade (early loading off), Three Dirty Dwarves (`cdgate`) |
| unpacks files piece by piece, one piece a picture | do all of it inside the step, before the pads are asked for | NiGHTS (`step`), Sega Rally's demo |
| moves its objects or its clock in the vblank while it loads | the step does that work, a fixed amount each, with interrupts off; the vblank's own call does nothing | NiGHTS (`load_picture`) |
| waits for the drive to stand still | **shared wait**: every pad message says "still" or "moving", and all go on at the step where somebody says still and nobody says moving | Radiant Silvergun, `rsg_gate.h` |
| waits for a track to end | count its length in steps | Keriotosse |
| reads files and sound banks in the background while two play | shared wait: a pad's free bits say which read is done here; at the step where everybody says so, all go on. A seat silent for 120 steps has left | Sexy Parodius (`GATE`) |
| waits until the music has begun | the question itself waits, inside the step, once a field | Puzzle Fighter (`hook_music`) |
| waits for a voice or a scene's stream | take the end from the session, not from the drive | Burning Rangers (`hook_voice_now`) |
| waits until a stream has loaded | the step says "ready" and waits for all | Saturn Bomberman |
| **shows a loading screen that goes on drawing** and asks each picture "is it in?" | the simplest one: when the game asks, wait right there until it is in, without a step. Other consoles stand at the same step and wait for our message, so nobody gets ahead | Decathlete (`hook_reads`), Shadows of the Tusk (`hook_loaded`), Puzzle Bobble 3 and Puyo Puyo Sun (the loader draws without stepping), Worldwide Soccer 98 |

**Loading screens, in short.** Never let a loop that waits for this console's own drive take steps. Either it takes none (above), or every step in it carries a "still loading" bit and all leave together (shared wait). While it takes none: the helper must hear signs of life or know the silence is allowed, A+B+C+Start must still work, and a random number drawn at every picture must not move on (put the last step's number back, as in Shadows of the Tusk).

The shared wait needs bits in the pad that no button uses. A console that left says nothing and holds nobody.

**Solved in batch 1** (`claude/next-helper`, emulator only, comes with the next update)
- Guardian Heroes, story: our own `hook_nwfread` counted a background read as done when its bytes were in, while the library still said "busy" until the drive reported the end. With a report 1 to 3 fields late that console stopped for good (ST021).
- Saturn Bomberman, story for two: the last boss (0x06090068), the boss before him (0x0608C018) and the end of the credits (0x0606492C) split with a slower drive. The last boss also split on [what a movie leaves in memory](movies-together.md).
- DoDonPachi: the check's false alarm with a slower drive.

**Open**
- Guardian Force: the ending waits for the music's end; equal on the emulator with a slower drive and with an uneven line.
- Cotton Boomerang: waits in loads and fades count each console's own fields.
- Burning Rangers: other callers of the stream's status.
- Street Fighter Alpha: a drive that never answers would hold the step for good.

## Played how far with one slower drive

Emulator, two consoles, one drive 400 to 600 ms slower unless noted. "Equal" only covers what was played. The runs are in [the experiment log](../experiments/slower-drive.md).

| Game | Played up to | Result |
| --- | --- | --- |
| Saturn Bomberman | bosses of worlds 1 to 5, credits; with the fix also most stages of worlds 1 to 5 | release 0.3b7 splits at the last two bosses and in the credits; equal with batch 1. **Wanted: a real playthrough of world 4.** The game, retail disc too, crashes when a script marks stage 4-3 as cleared; whether it also does when players clear it is not known |
| Radiant Silvergun | past several bosses in Saturn mode | equal |
| Cho Aniki | stage 1 boss, movies, continue, game over | equal |
| Street Fighter Alpha | two versus matches | equal |
| Die Hard Arcade | scene 2, one cut scene | equal |
| Burning Rangers | most of mission 1, voices and scene cuts | equal by checks and pictures; no boss |
| Death Tank Zwei | several rounds and a new game | equal |
| Guardian Force | stage 1; ending, credits, ranking | equal |
| Winter Heat | speed skiing, ski jumping, start of the downhill | equal |
| Battle Garegga | stage 2, game over | equal |
| DoDonPachi | first boss, game over, demo | equal; the check's false alarm is fixed in batch 1 |
| Cotton Boomerang | first boss, stage 2, game over | equal by its checks |
| Blast Chamber | whole matches, 300 to 800 ms | equal |
| Keriotosse | level select and a match, 150 to 250 ms; how slow in the level select is not noted | equal |
| Guardian Heroes | story stage ST021, with late reports instead of slow seeks | release 0.3b7 stops; fixed in batch 1 |
| Fighters Megamix, Fighting Vipers, Virtua Fighter 2 | not run with a slower drive | by reading: loads take no steps |
| The Legend of Oasis | house and village, no fight | equal |
| Three Dirty Dwarves | stage 1, game over, back to the room | equal |
| Fire Pro Wrestling S | one whole match, half of a second | equal |
| NiGHTS into Dreams | a whole match, Spring Valley, Twin Seeds, 300 ms | equal |
| WarCraft II | not run: needs two consoles in a room in real time | open |

Astal has the shared wait in five places (`ast_gate.h`): the pad's three free bits say yes or not yet, and a question opens at the step where everybody has said yes.
