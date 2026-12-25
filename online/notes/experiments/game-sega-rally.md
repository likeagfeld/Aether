# Game: Sega Rally Championship Plus

**Question:** Does the NetLink Edition's race for two consoles, each with a full screen, run with our own networking instead of Sega's?

**Verdict:** Works on the emulator: whole races from a room and back, with players swapped in the middle of a race.

**Setup:** The patch on `claude/sega-rally`, made from the NetLink Edition (USA). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** **Never done:** a real Saturn, a line slower than 15 ms, the courses besides Desert, car settings, records.

## Runs, newest first

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places mid-race?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 12,002 steps through a race, its result and a second race. The watcher took player 2's place, gave it back, took player 1's, gave it back. 0 desyncs, every console's record of the pads equal. Each time the console showed its new car full screen within 4 s; the one who left kept watching the same car. All three left with A+B+C+Start and were on their room screens after 9 to 14 s. The final disc once more for 2,608 steps with one swap: the same
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: room1 to room3

### 2026-12-25: Is the race equal on both consoles at every step?

- **Ran on:** Emulator, two consoles, one drive 400 or 200 ms slower a seek, player 2 on a 3D pad with analog steering and pedals
- **Result:** Title, demo, menus, a whole race, result, second race, 12,002 steps: both cars equal at every step. Pause, restart and exit by either player: equal, 4,302 steps. Before the fix the title's demo ran 8 steps apart, because it waits for each console's own drive. A rematch in the disc's own online menus split the two consoles, so the race now ends in the normal game's result and menus
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: summary.txt, b1 to d1

### 2026-12-25: One race through the normal menus, each player's own full screen

- **Ran on:** Emulator, two consoles, digital pads, no line delay modelled beyond 5 fields each way
- **Result:** 2 Player Battle, both players choose their car, course, laps and options as in the normal game; then one 3 lap desert race until the time ran out, 11,002 steps. Each console showed its own car full screen and saw the other one. The lap times on both consoles agreed, and both came to the result screen with its rematch question. Memory was compared at the first race step only: both cars equal, apart from the mark for the console's own car and its view. Two earlier attempts stopped at boot, because of our own test disc and pad reading
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: summary.txt, a1 to a4
