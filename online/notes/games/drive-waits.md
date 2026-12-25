# The game waits for its own disc drive or music

Two consoles never finish reading, playing or speaking at the same moment: other drives, other cards (Satiator, Fenrir, MiSTer), a worn disc. If the game goes on when *its own* drive is done, the consoles go on at different steps and stay apart.

**How to recognise it**
- On paper: look for every reader of the drive's status (`0x25890008`, `0x25890018` or the library's status call) and of a stream's "finished" answer, outside the file library itself.
- In a run: `rig/twocon.py GAME disc out --hold --cd-delay 0:400`, then with seat 1. A split at the first music change is this.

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

**Not checked:** everything in WarCraft II; loads in Fire Pro Wrestling S. Cho Aniki was equal with one drive 150 ms slower, but only through stage 1. Astal will need the shared wait in at least three places.
