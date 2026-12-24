# Sync: lost packets and calls during loads and movies

**Question:** What happens when a packet or the call is lost while a game loads or plays a movie?

**Verdict:** Works after fixes, on the emulator.

**Setup:** Rig runs with cut lines and lost packets.

## Runs, newest first

### 2026-12-23: Is every helper's "silent 3.0 s; last packet: run 0" log line at start expected?

- **Ran on:** 2 real Saturns, helper logs
- **Result:** Logged about 8 s after the session line in every session, both modes; Rudger's side: game says hello then goes quiet while loading; saw about 5.6 s of silence before first steps with rebuilt Saturn Bomberman
- **Verdict:** works (expected)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006809842) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006941432)

### 2026-12-23: Can the leave combo (A+B+C+Start) work during file loads in five games?

- **Ran on:** 2 Beetle consoles, rig
- **Result:** N=20 quiet fields. In-load leave 2-3 fields after press began in all five (Fighting Vipers, Cotton Boomerang, Battle Garegga, Street Fighter Alpha, Virtua Fighter 2); loads 21-402 fields with no step; every 30-field press left; a press shorter than about 22 fields at the very start of a load can be missed. Sessions: 3,000 runs each (FV, CB, BG), 2,500 SFA, 2,000 VF2: 0 bad pads, 0 naks. Release builds: all five leave in 2-3 fields; SFA's stub home already overwritten before arming, left by the guard's SYSRES. SMPC: Battle Garegga 320 hook requests in 320 fields, game 3,002 COMREG writes, 0 overlap; SFA 970 and 3,102, 0 overlap. SFA RAM differs in 11 bytes after 2,400 runs, added to noise list. VF2 on AO: random state differs from run 520 (1,477 of 2,000), on vf2-desync equal 2,000 of 2,000. Not timed in cycles. Hardware not run.
- **Verdict:** works
- **Raw data:** branch claude/leave-in-loads 220e79d
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7980300224)

### 2026-12-23: Do the Blast Chamber closing packet and boot-movie skip work?

- **Ran on:** 2 Beetle consoles, modelled timing (110 ms line rounded to 133 ms), delay 3
- **Result:** Closing packet: round trip held in the movie 244 ms at most without, 166 with; medians 225-233 without, 158-167 with; delay ask after the movie 138 ms without, 135 with, 133 in both after; 0 of 500 checks differ. Boot movies: one Start from any player skips them on every console at the same run; first run 12.5 s after power-on against 95 s unskipped; seat 1 presses: both stop at run 64 and leave at 67; seat 2 presses: both leave at 207; nobody presses: three movies end together at 162, 282 and 813; 0 of 1,125 checks differ; a bundle lost in the movie on each seat with one disc 150 ms slower: play goes on after 44-47 fields. Not run: hardware, more than two seats, a leave or dropped console during a boot movie.
- **Verdict:** works
- **Raw data:** branch claude/sync-fixes (80345fbc)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7972603914)

### 2026-12-22: What happens when a call is lost during a boot movie (Blast Chamber) with the sync-fixes hook?

- **Ran on:** 2 Beetle consoles, rig with modelled timing
- **Result:** Carrier low and both ways cut at field 1100 (run 56, first movie), once per seat, same figures for both seats. Console that lost the call: takes no more runs, Start at field 1200 does nothing, movie ends by itself and at field 1651 (551 fields, 9 s after the loss) the hook sees the carrier and plays on as the stock disc. Other console: stands at run 57 for 84 fields (rig gives the seat up 90 fields after the loss), then goes on with that seat idle; its Start skips the movie (run 123) and it reaches the title. A+B+C+Start held in the movie: ls_sysres 2 fields later on the console without a call (200 fields after the loss) and on the other (400 after); rig has no Aether guard. Third boot movie (about 51 s) with loss at its start: not run.
- **Verdict:** works
- **Raw data:** branch claude/sync-fixes 4119c25c
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973704099)

### 2026-12-22: Does the Blast Chamber movie stall and return stub work?

- **Ran on:** 2 Beetle consoles, modelled timing
- **Result:** Movie's pad poll never sent STALL so a lost bundle was never resent; both seats stood 388-396 fields to the movie's end. Now longest pause in the movie 72 fields, 0 of 435 checks differ. Boot movies skipped in a session: power-on to first run 95 s -> 27 s. Return stub: A+B+C+Start hold now goes through the stub (old layout raw reset). Hardware stops 25D8F10F, CB256DA7, 4850C2AF, CD4EF8B3, 35275E25 not explained. Effect on delay ask not measured.
- **Verdict:** works
- **Raw data:** branch claude/sync-fixes
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966724712)
