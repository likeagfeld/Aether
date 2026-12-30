# Plays for the helper's clean-up: the emulator against the MiSTer

**Question:** Does the tidied helper play like the one before it?

**Verdict:** The numbers of the helper before any change are in; the tidied parts are compared with them.

**Setup:** The emulator on R11's Mac (line model 14400 bps, 15 ms) against R11's MiSTer in the same house, Winter Heat, Adaptive, scripted presses on both pads, private room 93. The MiSTer runs the tested helper from its own folder; the installed one is only stopped meanwhile.

**Read this first:** It proves nothing about a real modem. The delay changes in the disc's loads, where the game's pace is measured again; compare the delays in play (5, and 9 or 10 at 60 steps a second).

## Runs, newest first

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
