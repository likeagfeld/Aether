# Plays for the helper's clean-up: the emulator against the MiSTer

**Question:** Does the tidied helper play like the one before it?

**Verdict:** Yes so far: the connection, the console's pace, the part about the other helpers, the game in step, the rooms and the Saturn's requests play like before, each tried in Winter Heat and Saturn Bomberman.

**Setup:** The emulator on R11's Mac (line model 14400 bps, 15 ms) against R11's MiSTer in the same house, Winter Heat (30 steps a second, the one who competes plays its own pad at once) and Saturn Bomberman (60 steps, both play all the time; no computer players, both walk, bomb and take cover), Adaptive, scripted presses on both pads, private room 93. The MiSTer runs the tested helper from its own folder; the installed one is only stopped meanwhile.

**Read this first:** It proves nothing about a real modem. The delay changes in the disc's loads, where the game's pace is measured again; compare the delays in play (5, and 9 or 10 at 60 steps a second).

## Runs, newest first

### 2026-12-30: The game in step, the rooms and the Saturn's requests, each in parts (Lockstep, Rooms, Helper)

- **Ran on:** emulator (host, player 1) and MiSTer (player 2), the same helper on both, md5 a3018bf1
- **Result:** like the runs below; 0 differences, no go-back, both consoles back in the room after 18.0 to 18.5 s, both players act in the pictures.

| Game, minutes | Steps a second, median | Delay, lines with 9 / 10 / 11 or more | Emulator's round trip, median | MiSTer's | Checks compared |
|---|---|---|---|---|---|
| Winter Heat, 11 | 30 | 5 / 12 / 3 (35 with 5, 13 with 6, 1 with 7) | 101 ms | 13 ms | 4,531 |
| Saturn Bomberman, 11 | 60 | 12 / 55 / 0 | 100 ms | 8 ms | 9,154 |

  An independent check drove the old and the new code with the same simulated network (367 runs, 2 to 4 helpers, 4.9 million datagrams, about 1,480 games started) and recorded 1,900 tests in both: identical.
- **Verdict:** works
- **Raw data:** `~/sblab/helper-cleanup/mister/results` (split-heat, split-bomb) on R11's Mac

### 2026-12-30: The part about the other players' helpers (Links) in thirteen parts

- **Ran on:** emulator (host, player 1) and MiSTer (player 2), the same helper on both, md5 dd564ef7
- **Result:** like the runs below; 0 differences, no go-back, both consoles back in the room after 17.9 to 18.5 s.

| Game, minutes | Steps a second, median | Delay, lines with 9 / 10 / 11 or more | Emulator's round trip, median | MiSTer's | Checks compared |
|---|---|---|---|---|---|
| Winter Heat, 11 | 30 | 3 / 15 / 2 (37 with 5, 8 with 4) | 99 ms | 10 ms | 4,481 |
| Saturn Bomberman, 11 | 60 | 40 / 27 / 0 | 99 ms | 9 ms | 6,680 |

  Delay 4 came after two seconds the helper read as 20 steps a second; that rule is not new. Three pictures of Winter Heat are black on both consoles: they fell into its loads. An independent check drove the old and the new code with the same simulated network (230 runs, 2 to 12 helpers, 14 million datagrams): identical; it found one broken command of the test rigs (`ctl`), repaired.
- **Verdict:** works
- **Raw data:** `~/sblab/helper-cleanup/mister/results` (links-heat, links-bomb) on R11's Mac

### 2026-12-30: How much a console takes and how long its line takes, in parts of their own (RoundTrips, SendRoom, HeldBundles)

- **Ran on:** emulator (host, player 1) and MiSTer (player 2), the same helper on both, md5 d606fd65; before it = the run below
- **Result:** like before; 0 differences in every game, both consoles back in the room after 17.9 to 18.0 s.

| Game, minutes | Steps a second, median | Delay, lines with 9 / 10 / 11 or more | Emulator's round trip, median | MiSTer's | Checks compared |
|---|---|---|---|---|---|
| Winter Heat, 11 | 30 | 12 / 6 / 2 (36 with 5, 13 with 6) | 99 ms | 10 ms | 4,487 |
| Saturn Bomberman, 5 | 60 | 9 / 24 / 0 | 98 ms | 9 ms | 3,794 |
| Saturn Bomberman, 5 | 60 | 3 / 28 / 2 | 100 ms | 10 ms | 4,313 |

  One go-back in the Winter Heat game, as in the run below. Beside the games, an independent check fed the old and the new code the same simulated consoles (432 games, 192 sessions of 2 to 10 helpers): bytes, times and log lines were equal.
- **Verdict:** works
- **Raw data:** `~/sblab/helper-cleanup/mister/results` (pace-heat, ab1-pace-bomb, ab2-pace-bomb) on R11's Mac

### 2026-12-30: The Saturn's connection in a part of its own (SaturnLine, SaturnCall)

- **Ran on:** emulator (host, player 1) and MiSTer (player 2), the same helper on both; before = md5 d5a3aede, after = 7ececa26
- **Result:** the same within a run's own spread; 0 differences in every game, both consoles back in the room each time.

| Game, minutes | Helper | Steps a second, median | Delay, lines with 9 / 10 / 11 or more | Emulator's round trip, median | MiSTer's | Checks compared |
|---|---|---|---|---|---|---|
| Winter Heat, 11 | before | 30 | 11 / 7 / 0 (45 with 5) | 97 ms | 9 ms | 4,221 |
| Winter Heat, 11 | after | 30 | 1 / 18 / 2 (45 with 5) | 104 ms | 11 ms | 4,491 |
| Saturn Bomberman, 5 | before | 60 | 13 / 19 / 2 | 97 ms | 8 ms | 4,354 |
| Saturn Bomberman, 5 | after | 60 | 20 / 13 / 0 | 98 ms | 10 ms | 3,280 |
| Saturn Bomberman, 5 | after | 60 | 10 / 21 / 2 | 98 ms | 9 ms | 4,309 |

  Leave to the room 17.3 to 18.5 s in all. One go-back in the Winter Heat game after, none elsewhere. The MiSTer's round trip hangs on its first few waits: it read 8 to 15 ms from one start to the next with the same helper.
- **Thrown away:** a 25-minute Winter Heat that stood in pause (a START press), and four Bomberman games in which the MiSTer's player never walked (its pad map has the stick, not the cross, as directions); the user saw it in the pictures.
- **Verdict:** works
- **Raw data:** `~/sblab/helper-cleanup/mister/results` (saturnline-2026-12-30, ab1-*, ab2-*) on R11's Mac

### 2026-12-30: What are the numbers of the helper before the clean-up?

- **Ran on:** emulator (host, player 1) and MiSTer (player 2), both with helper md5 d5a3aede197170022b003224515ec969, 11 minutes, events 1 to 5 of 11
- **Result:** Room, start, play, leave on the emulator, both back in the room.

| | Emulator | MiSTer |
|---|---|---|
| Game steps a second, median of 65 lines of 10 s | 30 | 30 |
| Delay, lines with 5 / 6 / 9 / 10 frames | 45 / 2 / 11 / 7 | 44 / 2 / 11 / 8 |
| Round trip helper to console, median (range) | 97 ms (80-116) | 9 ms (8-11) |
| Go-backs, receive errors | 0, 0 | 0, 0 |

  0 differences in 4,221 checks. Start to GO 24.1 s; leave to the room 17.3 s on the emulator, 17.5 s on the MiSTer (looked at every 2 s).
- **Verdict:** works
- **Raw data:** `~/sblab/helper-cleanup/mister/results/today-2026-12-30` on R11's Mac, the scripts beside it
