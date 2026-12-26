# Game: Daytona USA C.C.E.

**Question:** Do two consoles stay in step through a race with our own networking, each player with a full screen?

**Verdict:** Works on the emulator: a whole race from a room and back, with players swapped mid-race.

**Setup:** The patch on `claude/daytona`, made from the NetLink Edition (USA). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** **Never done:** a real Saturn, a real 3D pad or wheel, a line slower than 15 ms, the courses besides Three Seven Speedway.

## Runs, newest first

### 2026-12-26: Are all cars open, and does a race with them stay in step?

- **Ran on:** Emulator, two consoles compared step by step, no save on either. No modem line model
- **Result:** The car screen lists Daytona, Uma and Uma 2 after the first eight. Uma 2 against Daytona into the second lap, 4,650 steps, no difference in what the race counts. Each console has two more things of its own, left out of the comparison: whether a horse's hoofbeats are near its camera, and the place in the race, counted from its own car
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/unlocks/day`: summary.txt; `claude/unlocks` d40c4305, next match id 9E374B4A

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places mid-race?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 18,500 steps through a whole race of 8 laps, the result, the menus and a second race. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal. The console showed its new car within 4 s. All three left with A+B+C+Start and were on their room screens after 9 to 14 s. An earlier run (7,600 steps) stayed black in step after EXIT in the pause menu, because the menus started in the wrong mode: fixed and played again
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/daytona`: room1, room2

### 2026-12-25: Is the race equal on both consoles at every step?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek, player 2 on a 3D pad
- **Result:** 13,096 steps with seven laps, pause and restart: both cars equal at every step but one byte marked now and then by the car shown. 21,002 steps with a whole race and the next one: equal by the check on the wire. The two kinds of pad trading seats in a race: equal
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/daytona`: summary.txt, a1 to b8
