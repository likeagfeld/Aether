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
| waits for the drive to stand still | **shared wait**: every pad message says "still" or "moving", and all go on at the step where somebody says still and nobody says moving | Radiant Silvergun, `rsg_gate.h` |
| waits for a track to end | count its length in steps | Keriotosse |
| waits for a voice or a scene's stream | take the end from the session, not from the drive | Burning Rangers (`hook_voice_now`) |
| waits until a stream has loaded | the step says "ready" and waits for all | Saturn Bomberman |

The shared wait needs bits in the pad that no button uses. A console that left says nothing and holds nobody.

**Open**
- Guardian Heroes, story: our own `hook_nwfread` counts a background read as done when its bytes are in, but the library may still say "busy" until the drive reports the end. Shown on the emulator in ST021: with a report 1 to 3 fields late that console stops for good. Fixed on `claude/gh-background-read`, not in the release yet.
- Saturn Bomberman, story for two: the last boss (0x06090068), the boss before him (0x0608C018) and the end of the credits (0x0606492C) split with a slower drive on the emulator; fixed on `claude/bomberman-drive-waits`, holds on the emulator. It also clears what a movie leaves in memory: the game builds its objects there without clearing, and the last boss split on it. The results screen's two questions (0x06056830, 0x0605689A) are harmless by reading.
- Guardian Force: the ending waits for the music's end; equal on the emulator with a slower drive and with an uneven line.
- Cotton Boomerang: waits in loads and fades count each console's own fields.
- Burning Rangers: other callers of the stream's status.
- Street Fighter Alpha: a drive that never answers would hold the step for good.

## Played how far with one slower drive

Emulator, two consoles, one drive 400 to 600 ms slower unless noted. "Equal" only covers what was played. The runs are in [the experiment log](../experiments/slower-drive.md).

| Game | Played up to | Result |
| --- | --- | --- |
| Saturn Bomberman | bosses of worlds 1 to 5, credits; with the fix also most stages of worlds 1 to 5 | release splits at the last two bosses and in the credits; equal with the fix. **Wanted: a real playthrough of world 4.** The game, retail disc too, crashes when a script marks stage 4-3 as cleared; whether it also does when players clear it is not known |
| Radiant Silvergun | past several bosses in Saturn mode | equal |
| Cho Aniki | stage 1 boss, movies, continue, game over | equal |
| Street Fighter Alpha | two versus matches | equal |
| Die Hard Arcade | scene 2, one cut scene | equal |
| Burning Rangers | most of mission 1, voices and scene cuts | equal by checks and pictures; no boss |
| Death Tank Zwei | several rounds and a new game | equal |
| Guardian Force | stage 1; ending, credits, ranking | equal |
| Winter Heat | speed skiing, ski jumping, start of the downhill | equal |
| Battle Garegga | stage 2, game over | equal |
| DoDonPachi | first boss, game over, demo | equal; the release's check gives a false alarm |
| Cotton Boomerang | first boss, stage 2, game over | equal by its checks |
| Blast Chamber | whole matches, 300 to 800 ms | equal |
| Keriotosse | level select and a match, 150 to 250 ms; how slow in the level select is not noted | equal |
| Guardian Heroes | story stage ST021, with late reports instead of slow seeks | release stops; fixed on a branch |
| Fighters Megamix, Fighting Vipers, Virtua Fighter 2 | not run with a slower drive | by reading: loads take no steps |
| The Legend of Oasis | house and village, no fight | equal |
| Three Dirty Dwarves | stage 1, game over, back to the room | equal |
| Fire Pro Wrestling S | one whole match, half of a second | equal |
| WarCraft II | not run: needs two consoles in a room in real time | open |

Astal will need the shared wait in at least three places.
