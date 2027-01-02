# Game: Decathlete

**Question:** Do two consoles stay in step through a whole Decathlon with our own networking?

**Verdict:** Works on the emulator, all ten events, from a room and back.

**Setup:** The patch on `claude/decathlete` (local), made from DecAthlete (USA). Two consoles with the same scripted presses, either compared byte by byte at every step, or in a real room with their own helpers.

**Read this first:** **Never done:** a real Saturn, a MiSTer, good players (the script fouls a lot).

## Runs, newest first

### 2027-01-02: Does the backdrop run ahead of the athletes while a step waits, as in Winter Heat?

- **Ran on:** Emulator, one console, 4,000 steps (100 m and the long jump begun), 394 waits of 1 to 4 pictures, against the same presses without waits
- **Result:** No. Of 7,214 pictures none is a pair of backdrop and athletes that the play without waits never shows. With Winter Heat's fix built in there were 501: this game changes its picture every 1/60 s, so the athletes keep up by themselves. The speed was the same either way. The hook stays as it is
- **Verdict:** works as it is (emulator)
- **Raw data:** `~/sblab/late2`: dec-old-0, d2-old-w, d2-new-w, `pair.py`, the tried change as decathlete-hold.diff; about the test: [backdrop and figures apart](backdrop-apart.md)

### 2026-12-25: Does the "no added delay" turn follow the seat when a watcher is swapped in?

- **Ran on:** Emulator, three consoles in a room with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 9,006 steps, 100 m and long jump. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs. A swap in the middle of a try hands the turn over at that very step: the new player plays it without added delay, the old one's pad no longer counts
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/decathlete`: room5

### 2026-12-25: Does a whole Decathlon run in a room, and do both come back?

- **Ran on:** Emulator, two consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Ten events to the final results, 79,360 steps, 0 desyncs; 39 tries were played without added delay by the player whose turn it was; both left with A+B+C+Start and were on their room screens after 14.7 and 14.1 s. A first run stopped at the start of the tenth event because the script misread its title card. On a line at 60 ms with 1% damaged frames: three events, 18,990 steps, 0 desyncs, delay 21
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/decathlete`: full2, full1, room3, room4; launch check in launch/

### 2026-12-25: Is the game's memory equal on both consoles at every step?

- **Ran on:** Emulator, two consoles, one with other processor timing and a slower drive (400 or 200 ms a seek)
- **Result:** All ten events and the credits, 72,001 steps: equal. The host's save shared, and no save: equal. Arcade, Practice, Options and pausing: equal. Without our fix for the loading screen they split at step 1,098, so the comparison can fail. Left out: the disc library's own data, drawing flags, the read-ahead buffer, memory nobody owns
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/decathlete`: summary.txt, c3, svh, sve, m1 to m3, mp; numbers in the patch's NOTES.md
