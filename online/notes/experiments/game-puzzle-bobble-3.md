# Game: Puzzle Bobble 3

**Question:** Do two consoles stay in step through versus matches with our own networking?

**Verdict:** Works on the emulator: matches from a room and back, with players swapped between and during matches.

**Setup:** The patch on `claude/puzzle-bobble-3`, made from Puzzle Bobble 3 for SegaNet (Japan). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** Stepping at every slSynch failed: the loading screens call it as often as each console's own drive needs. The step belongs in the game's own exchange. **Never done:** a real Saturn, a line slower than 15 ms.

## Runs, newest first

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 9,011 steps with three matches. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 8 to 18 s (the 18 s one left during a loading screen)
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/pb3`: room1.log, room1/report.json

### 2026-12-25: Is the match equal on both consoles at every step?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek
- **Result:** First try, the step at every slSynch: out of step from the first load (step 640). Second, the step in the exchange: only the random numbers and the blinking differed, because slSynch draws a number each time and the vblank counts the blinking. With both tied to the step: 12,000 steps with four matches, then 9,000 with every step's memory compared, equal but for the title's "PLAYER n SIDE"
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/pb3`: summary.txt, a1 to b7
