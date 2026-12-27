# Game: Elevator Action Returns

**Question:** Can two people play it together online?

**Verdict:** Works on the emulator: a game for two, the start of all six missions, and a room of three with a player swapped in play.

**Setup:** The patch on `claude/elevator-action`, made from Elevator Action^2 - Returns (Japan), the Redump image. Two or three consoles with scripted play, compared step by step, or in a real room with their own helpers.

**Read this first:** The first Elevator Action is on the disc too, for one player: player 1 plays it, the others watch. **Never done:** a real Saturn, a mission played through (the rig ended them), bosses, the ending, name entry, mission 6's read in the middle of play.

## Runs, newest first

### 2026-12-27: Does the finished disc run in a room, with a swap in play and a lost call?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 4,100 steps into mission 1. The watcher in for player 2 at step 2600 and out at 3401. Player 2's line cut at 4102: back in the room by itself after 15 s. 0 desyncs, equal digests, the others back in the room in 9 to 14 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/elevator/r1`; match id D1FF0866

### 2026-12-27: Do two consoles stay in step?

- **Ran on:** Emulator, two consoles compared at every held step, one drive 300 ms slower. No modem line model
- **Result:** 16,005 steps: a game for two, game over, a second game with player 2 joining in play. 16,005 steps: the start and some play of all six missions. 6,605 steps of the first Elevator Action. No difference. Found on the way: part of the hook lay where mission 3's map is loaded, and one console stopped there; moved
- **Verdict:** in step (emulator)
- **Raw data:** `~/sblab/elevator`: summary.txt; the patch's NOTES.md
