# Games: skipping the opening movie together

**Question:** Does one player's Start skip the opening for everybody at the same step?

**Verdict:** Works on the emulator.

**Setup:** Two emulated consoles, also with lost packets and slow drives.

## Runs, newest first

### 2026-12-23: Does the movie skip work for Radiant Silvergun, and does A+B+C+Start leave when the partner is gone?

- **Ran on:** 2 Beetle consoles, rig
- **Result:** Found: with the partner gone, A+B+C+Start did not leave (hook looked at the pad once a pass, and a held pass never ends); fixed, same run before and after: 4,590 fields in the wait; leaves. Attract movie with a bundle lost on each console and one CD 150 ms slower: skipped by either seat, both leave at 1,388; 5,817 runs, 1,450 checks, 0 desyncs. Nobody presses: 5,091 runs, 1,271 checks, 0 desyncs. Some runs were before the last 4-line fix.
- **Verdict:** works
- **Raw data:** branch claude/movie-skip-silvergun 0da1de0c
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7984986431)

### 2026-12-23: Do five games' movie-skip ports work on the rig (Oasis, Cho Aniki, Blast Chamber, Guardian Heroes, Burning Rangers)?

- **Ran on:** 2 Beetle consoles, line 110 ms, delay 3, modelled timing
- **Result:** Oasis: movie skipped by either seat, both leave at run 607 (also with lost bundle, 150 ms CD delay, 90 fields skew); 2,300 runs, 575 checks, 0 desyncs; A+B+C+Start leaves 5 fields after press in play, 2 in movie. Cho Aniki: 4,203 runs, 1,050 checks, 0 desyncs, screens equal 43 of 43; leaves 3 fields after press. Blast Chamber swap: 6,002 runs, 1,500 checks, 0 desyncs. Guardian Heroes: 6,001 runs, 1,500 checks, 0 desyncs; leaves 6 fields after press; the earlier room figure (464 B) was wrong, .text2 had 28 B (corrects 12-22 table). Burning Rangers: 0 of 3,583 compared runs differ; lost bundle in a movie not run. No Saturn or MiSTer.
- **Verdict:** works
- **Raw data:** branch claude/movie-skip-ports d540fdac
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7978552394)

### 2026-12-23: Does the shared movie call and first-split record fit in each port's hook?

- **Ran on:** Scratch builds, no run
- **Result:** B left without -> with: Saturn Bomberman main block 39 -> 65 over (3 B left with movie call, 65 B over with both; stale-pad fix needs 8 B more); Burning Rangers 156 -> 156 (.text2 544 left); Guardian Heroes 128 -> 64; Legend of Oasis 8 -> 4 over (fits with step_main moved: 12 and 124 left); Cho Aniki 84 -> 4. Nothing run or changed in these five.
- **Verdict:** unclear
- **Raw data:** branch claude/sync-fixes (530406eb)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7972603914) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7972783550)
