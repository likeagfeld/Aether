# Game: Virtua Fighter Remix

**Question:** Do two consoles stay in step through the whole game with our own networking?

**Verdict:** Works on the emulator: arcade, versus, the ranking and the demos, from a room and back, with players swapped mid-fight.

**Setup:** The patch on `claude/virtua-fighter-remix`, made from Virtua Fighter Remix for SegaNet (Japan). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** The SegaNet disc showed only one versus match over its call, but its program still holds the whole game, so that is what we run. **Never done:** a real Saturn, a line slower than 15 ms.

## Runs, newest first

### 2026-12-30: Does it play it at full speed, with a whole picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at b02c059f, a build for this test only from an image with a changed boot area, deleted since
- **Result:** A match for two at 1,000 fields for 500 steps, as over the NetLink; at most 14 bytes queued, delay 3 to 4 (NetLink 5 to 6), 0 desyncs, both back in the room. Late scroll in about half the fields on both consoles; over the NetLink on console 2 only (915 of 2,139; console 1 has 1). Stacks over the NetLink in play: main processor not below 06001D00, second processor down to 06000F88
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, st-*, `report2/numbers.txt`

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places mid-fight?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 5,004 steps: a versus match to GAME OVER, the title and the next match. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 14 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/vfr`: room1.log, room1/report.json

### 2026-12-25: Is the game equal on both consoles at every step?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek
- **Result:** 12,000 steps from arcade with the second player joining, and 9,000 from versus: equal but for each console's own drive state, vblank counts and load buffer. A first run stopped after GAME OVER, where the disc's program left for its network menu; that call is taken out
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/vfr`: summary.txt, a1 to b4
