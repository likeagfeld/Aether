# Game: Virtual-On

**Question:** Do two consoles stay in step through matches with our own networking, each player with a full screen?

**Verdict:** Works on the emulator: matches from a room and back, with players swapped mid-fight.

**Setup:** The patch on `claude/virtual-on`, made from the NetLink Edition (USA). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** A session plays the versus game: machine select, settings, fight, replay, CONTINUE. Arcade and the records are not in it, and the Twin Stick can't be chosen. **Never done:** a real Saturn, a line slower than 15 ms.

## Runs, newest first

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places mid-fight?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 6,501 steps with matches, NO at CONTINUE and a new machine select. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal, and each console showed the robot of the seat it held. All three left with A+B+C+Start and were on their room screens after 9 to 14 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/von`: room1.log, room1/report.json

### 2026-12-25: Is the match equal on both consoles at every step?

- **Ran on:** Emulator, two consoles; again with one drive 300 ms slower a seek
- **Result:** 13,251 steps with five matches: the game's block with both robots equal at every step. Equal too with the slower drive, with the view traded in a fight and with NO at CONTINUE
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/von`: summary.txt, a1 to b2
