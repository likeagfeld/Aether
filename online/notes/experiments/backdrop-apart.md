# Picture: backdrop and figures apart while a step waits

**Question:** Does the backdrop run ahead of the figures, or behind them, while a console waits for the other one's buttons?

**Verdict:** Winter Heat did, fixed on the emulator. Decathlete and Duke Nukem 3D don't. Virtua Fighter 2 does by one step, too little to see in stills.

**Setup:** One emulated console with a core that notes every write to the picture chips. Of two plays with the same presses, one gets its steps 1 to 4 pictures late, every tenth step or so. Counted: registers sent without a new picture behind them, and pictures the play without waits never shows.

**Read this first:** What counts as a fault depends on how the game changes its picture. If it does so every 1/60 s, registers sent without a new list of sprites are right, and holding them back is wrong: the first count alone would have called Decathlete faulty. An interlaced picture is two halves, and the play without waits shows each step in one of them only: compare halves. **Never done:** a real Saturn or a real screen.

## Runs, newest first

### 2027-01-02: Does a wait pull backdrop and fighters apart in Virtua Fighter 2, and is there a single early picture?

- **Ran on:** Emulator, one console, Akira against Lion, 2,500 steps, 244 waits of 631 pictures in all, against two plays without waits (one a picture later, for the other half of the lines)
- **Result:** 56 of the 176 waits in the fight could be compared, the others lay too close to pictures that differ anyway. In all 56 the fighters stand one step ahead of ring and backdrop, for the length of the wait and one picture more. Not to be seen in the stills looked at. The single early picture expected from reading does not happen: registers went out without a new list 6 times with waits, 5 times without
- **Verdict:** a small fault, left as it is
- **Raw data:** `~/sblab/late2`: vf2-0, vf2-1, vf2-w, `late.py`

### 2027-01-02: Do the fix for the events and the one for a lost call work together in Winter Heat?

- **Ran on:** Emulator, `claude/winter-heat-both` 1976072c. One console with 5,880 steps, every fifth late by 1 to 4 pictures; two consoles, both with messages late all the time
- **Result:** Registers ahead of the picture in 13 of 10,458 pictures of the events, none to be seen (281 before the fix, 31 of them to be seen; 15 without waits). 23.6 steps a second, as before. Two consoles: 5,901 steps through speed skiing and ski jumping equal at every step, more than every second step waited for, 0 desyncs; on a better line 6,000 steps equal. `test_hook.py`: 8 of 8
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/late2`: wh-flick, wh-two, wh-two2, wh-test.log; before the fix `~/sblab/wh-flicker`: old6, ref

### 2027-01-02: Why does the backdrop flicker in Winter Heat's events, and does holding it back cure it?

- **Ran on:** Emulator, title to the end of ski jumping, the same presses, every picture compared with a play without waits
- **Result:** The library sends the scroll and brightness of the next frame, then changes the picture only if that frame is ready. In a wait it is not: 281 pictures with the backdrop ahead, 13 with the fix. Pictures the play without waits never shows: 47 before, 1 after. The original disc: 10 such pictures, none to be seen
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/wh-flicker`; `claude/winter-heat-flicker` cf1a901f
