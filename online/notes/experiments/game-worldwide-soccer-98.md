# Game: Sega Worldwide Soccer 98

**Question:** Do two consoles stay in step through a match with our own networking?

**Verdict:** Works on the emulator: a match from a room and back, with players swapped in play, for two, three and four players.

**Setup:** The patch on `claude/worldwide-soccer-98`, made from Sega Worldwide Soccer 98 (Japan). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** The match uses both processors side by side. What broke the step was a job that is skipped when the second one is busy, and random numbers that both draw for the splashes in the rain. **Never done:** a real Saturn, four consoles in a room, cup and league with more than two, a line slower than 15 ms, cup, league, penalties, a second half to its end.

## Runs, newest first

### 2026-12-26: Does a match for three or four people stay in step?

- **Ran on:** Emulator. Four players: two consoles, seats 3 and 4 by the script, one drive 300 ms slower a seek, one console sent nothing in 5% of the fields. Three players: a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** The retail disc offers 1P+2P against 3P, 1P against 2P+3P and 1P+2P against 3P+4P in the friendly match as soon as it sees three or four pads; one pad a seat was all it took. Four players, 9,000 steps with a goal: random numbers and all four pads equal at 2,250 checks. The room, 6,000 steps: seats 2 and 3 traded places at step 3809 and back at 4401, equal digests on all three, 0 desyncs, all back in the room in 9 to 15 s. The whole memory differs in what each console draws, so it isn't compared
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/wws98`: summary.txt (a2, a3), room1/report.json; `claude/soccer-more` 219219de, next match id C3199A15

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places in play?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 6,000 steps, into the first half. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 9 to 14 s. In a first room of 8,000 steps everything was in step too, but nobody could leave: the game makes the call that watches for the buttons only with a call up. Fixed
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/wws`: room1.log, room2.log, room2/report.json

### 2026-12-25: Is a match equal on both consoles?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek, one console sent nothing in 5% of the fields
- **Result:** First tries, wet matches: out of step at step 3656 and 5676. With the splashes on their own random numbers and the skipped work waited for: 18,000 steps, a wet first half with a goal, half-time and into the second half, equal at every check; 7,000 steps each with three other kinds of timing, equal. Making the first processor wait for all of the second one's work was tried too: equal, but the match fell from 30 to about 23 pictures a second
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/wws`: summary.txt, a1 to b2
