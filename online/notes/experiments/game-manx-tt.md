# Game: Manx TT SuperBike

**Question:** Can two people race each other online, each with a full screen?

**Verdict:** Works on the emulator: a whole race with its result and the next one, and a room of three with a player swapped in play.

**Setup:** The patch on `claude/manx-tt`, made from Manx TT SuperBike (USA). Two or three consoles with scripted presses or a simple bot, either compared step by step, or in a real room with their own helpers.

**Read this first:** The retail game has this race on a split screen. Both consoles calculate both halves, each draws its own player's over the whole screen. The race has room for eight riders, but with two players the game leaves the computer's out; more people would need new set-up, pads, laps and finish. **Never done:** a real Saturn, seat 1 given up in play, courses other than Laxey, an uneven line.

## Runs, newest first

### 2026-12-26: Does a race run in a room, with a player swapped in play?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Both riding on Laxey, 5,000 steps. The watcher took player 2's bike at step 2817 and gave it back at 3800. Equal digests on all three, 0 desyncs, all back in the room in 9 to 14 s. In the room before, the console that changed seats kept showing the old player's place; fixed, and it shows the right one now. Best time and finished laps still stay the old player's until the next ones
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/manx/room2` (report.json), r2.png; `claude/manx-tt`, match id 2396A42F

### 2026-12-26: Do two consoles stay in step through a whole race?

- **Ran on:** Emulator, two consoles compared step by step, one drive 300 ms slower. No modem line model
- **Result:** Three laps on Laxey, WIN on one console and LOSE on the other, the menu and into a second race: 14,500 steps, no difference but in each console's own drawing, sound and clocks. Opening movie, title and demo, 3,200 steps, and a 3D pad's stick and right trigger, 2,200 steps: no difference. A save made in a session is written by the host alone and read by both in the next
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/manx`: summary.txt
