# Game: Puyo Puyo Sun

**Question:** Do two consoles stay in step through the whole game with our own networking?

**Verdict:** Works on the emulator: versus from a room and back, with players swapped between and during rounds.

**Setup:** The patch on `claude/puyo-puyo-sun`, made from Puyo Puyo Sun for SegaNet (Japan). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** This edition's menu hides one player and two players, but both are whole on the disc; the patch puts them back. **Never done:** a real Saturn, a line slower than 15 ms, the story and endless mode past their first minute.

## Runs, newest first

### 2026-12-30: Does it play it at full speed, with a whole picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at b02c059f, a build for this test only from an image that isn't in Redump's list, deleted since
- **Result:** A match for two at 500 fields for 500 steps, as over the NetLink; at most 14 bytes queued, delay 4 to 8 (NetLink 10 to 11), 0 desyncs, both back in the room. The registers are copied after the picture has begun in 304 and 321 of 3,901 fields (NetLink none): a masked status read makes the visit inside V-blank at line 241 and holds V-BLANK-IN up. Nothing wrong was seen in the pictures. Main processor's stack over the NetLink: not below 06001D00 in play
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, st-*, `report2/numbers.txt`

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 8,000 steps: a versus match to GAME OVER and back at the title. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 9 to 15 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/puyo`: room1.log, room1/report.json

### 2026-12-25: Is the match equal on both consoles?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek
- **Result:** 9,000 steps with rounds, pause and CONTINUE: both random states and both pads equal at every check. All of the game's memory was compared at step 1150: only the sound and stream libraries' own state differed. The first minute of one player and of the endless mode, with equal drives: equal
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/puyo`: summary.txt, a1 to b2
