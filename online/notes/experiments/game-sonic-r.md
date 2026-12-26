# Game: Sonic R

**Question:** Can Sonic R be played online, each player with a full screen: the race for two, and the Grand Prix with up to five people?

**Verdict:** Works on the emulator: menus, race, results and the next race; from a room and back, with players swapped in play. The Grand Prix with up to three consoles.

**Setup:** The patch on `claude/sonic-r`, made from Sonic R (USA, Brazil). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** The retail game has no online play, only a race for two on a split screen. Both consoles calculate both runners from the same pads, and each draws only its own runner's view, the way the game draws a race for one. **Never done:** a real Saturn, a line slower than 15 ms, more than three consoles.

## Runs, newest first

### 2026-12-26: Can up to five people race in the Grand Prix, to its end and into the next race?

- **Ran on:** Emulator. Two consoles compared step by step, up to three more seats by script; then rooms of three consoles, each playing, with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Compared: characters, race, finish and results 1,674 steps; the race after RETRY 1,600; five seats with one person standing still, over the 45 seconds after the first, 2,325; 1,050 on each of the four other courses; two seats nobody answers for and one that stops, 2,002; the race for two 2,902. All equal. The laps were set by hand in most of these. Four rooms, 4,200 to 13,800 steps: players who steer along a recorded line finished three real laps in two of them, the race ended 45 seconds after the first, each console showed its own results, and in one the race after RETRY ran. Two rooms had a swap of seats 2 and 3, the view went with the seat. 0 desyncs, all records of the pads equal, all back in the room after 9 to 14 s
- **Seen on the way:** in one room console 3 waited briefly for the pads at about every third step from step 3,000 on (2,081 waits), in the others hardly ever; speed stayed at 30 steps a second
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/unlocks/five`: summary.txt, roomA to roomD (log, report.json), keep; `claude/sonic-r-five` 1bbfb2fc, match id 97D81060

### 2026-12-26: Is everything open without a save, and does a race with it stay in step?

- **Ran on:** Emulator, two consoles, no save on either; one console for erasing a save file. No modem line model
- **Result:** All nine runners and all five courses are on the menus. Metal Sonic against Egg Robo on the fifth course, not run to its end: 5,002 steps compared from the character select on, no difference in what the race counts. Two more places differ by view and are left out of the comparison: how long GO stays on the screen, and how loud each sound is. A file erased in LOAD DATA keeps everything open
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/unlocks/sonicr`: summary.txt, k3; `claude/unlocks` 8f0f8b6d, match id 168AF5D0

### 2026-12-26: Can a person take a computer runner's place in the Grand Prix?

- **Ran on:** Emulator, two consoles, a trial build that is in no branch
- **Result:** Yes. Runner 2 given the pad routine with console 2's buttons: without buttons he stood at the line for 700 steps, with buttons he ran, turned and stopped by them. With console 2's camera set to him, console 1 showed Sonic and console 2 Tails, each full screen, all five runners in the race. 0 differences in 550 and 500 checks. What five players would still need: [more-players](../games/more-players.md)
- **Verdict:** works (emulator), nothing built
- **Raw data:** `~/sblab/more-players`: g1, g2, g3

### 2026-12-26: Three consoles in a room: does everyone stay in step when the watcher and a player trade places in a race?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 5,400 steps, a race for two from step 1,700. The watcher took player 2's place and gave it back, then player 1's; the view went with the seat. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 13 to 15 s. The same run on an earlier build: equal. A room before those, 5,500 steps, ran the one-player time trial because a scripted press got lost: also equal
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/sonicr`: room3.log, room2.log, room1.log

### 2026-12-25: Is the game equal on both consoles, and does the picture look like the game's own?

- **Ran on:** Emulator, two consoles
- **Result:** The race's memory compared at each of 2,400 steps: a race, its end (the lap set by hand), WIN on one and LOSE on the other, results, EXIT, menus, next race: equal. The runners' records every fourth step over 3,600 steps of one race, a RETRY, four courses and the balloon game: equal. The pictures look like the one-player race; 30 pictures a second, as there
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/sonicr`: summary.txt, b5, d1, d2, e1 to e4

### 2026-12-25: What went wrong on the way to the full screen

- **Ran on:** Emulator, two consoles
- **Result:** Full height for both views locked the second processor up: its table of background lines has room for two half views only. Counting the game's turns twice a picture left player 1's place on the course standing still, so no scenery was drawn for them. Both fixed. The first online build also kept code and the save where Aether's own reset routine lives on a real Saturn, which the emulator can't show; the test for that caught it, and they moved
- **Verdict:** fixed
- **Raw data:** `~/sblab/sonicr`: b1 to b4
