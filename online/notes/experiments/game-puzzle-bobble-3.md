# Game: Puzzle Bobble 3

**Question:** Do two consoles stay in step through versus matches with our own networking?

**Verdict:** Works on the emulator: matches from a room and back, with players swapped between and during matches.

**Setup:** The patch on `claude/puzzle-bobble-3`, made from Puzzle Bobble 3 for SegaNet (Japan). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** Stepping at every slSynch failed: the loading screens call it as often as each console's own drive needs. The step belongs in the game's own exchange. **Never done:** a real Saturn, a line slower than 15 ms.

## Runs, newest first

### 2026-12-30: Does it play it at full speed, with a whole picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at b02c059f, a build for this test only from an image with a changed boot area, deleted since
- **Result:** **Slower:** 653 fields for 500 steps in the first stretch of matches, 669 to 675 later (NetLink 499). It shows 240 lines, the visits begin at line 252 to 253 and are cut at the row's limit of 24 (464 of 1,048), so over 46 bytes stay queued in 310 of 784 fields and the steps wait. Registers late in 72 of 784 fields (NetLink none), one picture with a wrong strip at the top edge (step 1250). Delay 8 to 17 (NetLink 10). 0 desyncs, both back in the room. That a limit of 38 cures it is a reading, not tried. Main processor's stack over the NetLink: not below 06001D00 in play
- **Verdict:** slower over the adapter (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, st-*, `report2/numbers.txt`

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
