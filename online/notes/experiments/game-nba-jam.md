# Game: NBA Jam TE

**Question:** Do two to four consoles stay in step in the game's own MULTI PLAY mode?

**Verdict:** Works on the emulator; the patch is old and was never merged.

**Setup:** The patch of switchboard commit `c6b2ee0`, `patches/nba-jam`. The script `nba_bits` plays every seat.

**Read this first:** **Never done:** a whole game to its end, a slower disc drive, leaving, a MiSTer, a real Saturn.

## Runs, newest first

### 2026-11-29: Do four consoles stay in step in real time?

- **Ran on:** Emulator, two consoles and two bots, modelled 14400 line at 15 ms, then two of them at 60 ms
- **Result:** 0 desyncs over 35,399 frames, the same bundles on all four; 59 frames/s in menus, 30 in play; delay 6-13, then 11-14; receive errors 63 and 64, go-backs 43 and 47 in the first phase. Run with the hook from before the demo fix below.
- **Verdict:** works
- **Raw data:** none kept beyond the commit message
- **Source:** switchboard `c6b2ee0`

### 2026-11-29: Is the game's state the same with four players when one console has a poor line?

- **Ran on:** Emulator, one console at a time with the same input, the second run with 40% of fields sent nothing
- **Result:** 20,000 steps, 0 differ. Before the fix the pads differed at about step 3,658: the demo flag changed between a field's pad read and the step. With the hook not putting the step's pads back, 1,912 of 3,000 steps differ, so the comparison can fail.
- **Verdict:** works
- **Raw data:** none kept beyond the commit message; numbers in `patches/nba-jam/NOTES.md`
- **Source:** switchboard `c6b2ee0`
