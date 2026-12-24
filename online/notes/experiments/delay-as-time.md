# Delay: counted in time instead of game steps

**Question:** Do games that run at 15-30 steps a second feel quicker when the delay is counted in time?

**Verdict:** Works: about half the added delay early in Burning Rangers.

**Setup:** The same helper with the delay held in milliseconds. Burning Rangers and Winter Heat run slower than 60 steps a second.

**Read this first:** The fault "stuck at 60 steps a second" was only ever seen in simulation, not in 18 or more emulator sessions or on hardware.

## Runs, newest first

### 2026-12-22: Does the stuck-at-60 runs/s case happen in a real game, and does the rate fix help?

- **Ran on:** Mac emulator, 18 sessions, Burning Rangers and Die Hard, normal and bad line, line 14400,15
- **Result:** Corrects the earlier simulation: stuck at 60 has not shown up; the released helper left 60 runs/s within 10 s every time. Burning Rangers, median of 3 (AO 36f0979e / released / fix): delay at 30-70 s 424 / 214 / 217 ms; press to game 300 / 250 / 250 ms; rate-driven changes of N 0 / 17 / 1; host waited 9% of runs against 0% (ranges overlap). Flapping reproduced and cured, but the fix gains nothing in delay. 15.1 vs 17.4 runs/s: no difference of that size from the helper, so it looks like the scene. Rig adds about 25-55 ms of its own from Saturn to helper.
- **Verdict:** works
- **Raw data:** branch claude/delay-as-time (d41d7422e)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7963917418)
- **Second record of this run:** 0 desyncs. Burning Rangers 14400,15 (medians AO / release / fixed): delay at 30-70 s 424 / 214 / 217 ms, last minute 216 / 215 / 219, press to game 300 / 250 / 250; rate-driven delay changes 0 / 17 (7-20) / 1; possibly more host waits on the fixed one (host median 9% vs 0%, ranges overlap). BR on 14400,60: delay all-session 432 / 383 / 385 ms, rate changes 0 / 13 / 1, reaction 450 / 417 / 417. Die Hard 60: 427 / 410 / 411 ms, reaction 417 all, rate changes 0 / 3 / 4. Stuck-at-60 not seen. 15.1 vs 17.4 runs/s: no helper effect seen. The rig adds 25-28 ms per packet, so absolute reactions are 25-55 ms too high. Hold on d41d7422e: only gain fewer delay changes. (\~/Projects/scratchpad/aether-delay-evidence/2026-12-22-three-helpers/tables.txt; R11's private notes: game-feel audit)

### 2026-12-22: Does the released delay-as-time helper hold in a second Burning Rangers session?

- **Ran on:** 2 real Saturns (Farkus's), helper d56f850e
- **Result:** Burning Rangers 10 minutes: mean delay 199 to 222 ms in every stretch from 26 s on, 333 ms at most. All 15 digests matched, 0 desyncs, 0 rx errors. Rate left 60 after 26 s, so this run says nothing about the stuck-at-60 fix.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7960340611)

### 2026-12-22: Does a slow game whose host waits in nearly every second stay stuck counted at 60 runs/s (delay-as-time rate fault)?

- **Ran on:** Simulation (real LsFeed and _adapt_delay; 1 console, 100 ms modem, 30 ms host path, even waits, 5 seeds)
- **Result:** Added delay in last minute, AO / a13d7fa82 / d41d7422e: 17 runs/s 10% waited 659/235/235 ms; 17 runs/s 20% 706/765/235; 20 runs/s 10% 590/263/240; 20 runs/s 20% 600/640/240; 30 runs/s 10% 400/393/233; 30 runs/s 20% 400/433/233. Where it sticks, a13d7fa82 is about as slow as AO, at worst about 8% slower. Replay of session 92FC9ED5: rate-driven changes of N 6.1 -> 1.6, all changes 10.2 -> 5.0; a steady 60 s rate cycle gets worse (8 rate-driven changes instead of 5). 92FC9ED5 itself did not stick (waits came in clumps). Even spreading is an assumption.
- **Verdict:** works
- **Raw data:** branch claude/delay-as-time (d41d7422e), tests/trace_92fc9ed5.py
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7957724122)
- **Second record of this run:** Released code in a slow game with a host wait in nearly every second stayed counted at 60 runs/s all session: at 17 runs/s and 20% waits AO 706 ms, release 765, fixed 235; at 30/s 400/433/233. It did not happen in real games (see the emulator comparison). (R11's private notes: game-feel audit)

### 2026-12-22: Was the Plan A delay flapping harmful?

- **Ran on:** Simulation (LoopSim, 3- and 4-field frames mixed, 3 seeds, 40-160 s) plus the session's log
- **Result:** Corrects the "it flaps" report: the 18 changes were 7 rate conversions, 6 raises after a wait, 3 LEAD lowerings, 2 put-backs. By 10 s stretch, those starting at N=3 showed host waiting on 0% of runs and guest on 3%. Sim did not reproduce flapping: 1, 2 and 0 changes; mean delay 228 ms against 277 on AO; waits 46, 20, 15 against 17, 11, 3; treating 15 and 20 as one rate gave 231 ms and 26, 19, 15 waits. No confirmed cause, no evidence of harm; hysteresis request withdrawn.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7956974061)

### 2026-12-22: Does the delay-as-time helper (Plan A) settle sooner in Burning Rangers on two real Saturns?

- **Ran on:** 2 real Saturns (Farkus's two DreamPis), session 92FC9ED5, 15:11-15:21 UTC, vs AO's helper this morning (216D4BA7)
- **Result:** Mean added delay N / ms: 30-70 s after GO: AO 8.0 (about 640 ms), Plan A 5.0 (about 300 ms); 90-150 s: 7.4 (about 437 ms) vs 3.9 (about 233 ms); 150-250 s: 4.7 (about 267 ms) vs 4.2 (about 277 ms). No desyncs, bad packets, go-backs or rx errors. Runs per second 15.1 vs 17.4 over 150-250 s; host waited on 31% of runs, later 75% with guest holding 2-3 bundles. 14 rate changes and 18 delay changes in first 250 s (AO had 5); 8,820 frames, digests equal. User: "feels a little more responsive", "much better". One short session each with different scenes; not exact figures.
- **Verdict:** works
- **Raw data:** 10 s lines posted in the comment; helper md5 a90fa743
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7956558993) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7956628921) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7957085533)
- **Second record of this run:** 0 desyncs; user says a little more responsive. Added delay 30-70 s after GO about 300 ms vs about 640 ms on AO; 90-150 s 233 vs 437; 150-250 s about equal (277 vs 267). Flaps: 18 delay changes in 250 s vs 5 on AO (rate moved 15\<->20 14 times). Also 15.1 vs 17.4 runs/s late on (helper vs scene unknown). (R11's private notes: game-feel audit)

### 2026-12-22: Does delay-as-time keep Winter Heat in sync across rate changes?

- **Ran on:** Mac emulator, Winter Heat, 7 rate changes and 22 delay changes per run
- **Result:** Equal digests and 0 desyncs, on a clean line and with 2% damaged line frames. Helper suite 1,016 run, 0 failures. No hardware.
- **Verdict:** works
- **Raw data:** branch claude/delay-as-time (a13d7fa82)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7950855956)

### 2026-12-22: Does holding the delay as a time lower input delay in Winter Heat and Die Hard Arcade?

- **Ran on:** Mac emulator (Beetle), line model 14400,15; nothing outside the emulator confirms the milliseconds
- **Result:** Winter Heat ski jump on Adaptive 411 -> 277 ms; Die Hard Arcade held 10 runs for 75 s, then 6 -> 5 runs from 20 s. In Winter Heat the lowest delay a seat held was its own modem loop (seat at 4 runs = about 175 ms, 3 fails). Known cost: delay changes at every step-rate change (twice per Winter Heat event), which preceded the split in session 7DCCCA07.
- **Verdict:** works
- **Raw data:** branch claude/game-feel-audit (72c7547ac), later claude/delay-as-time
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7942705704)

### 2026-12-21: Does counting delay as time (not runs) help slow games?

- **Ran on:** Emulator, line 14400,15
- **Result:** Winter Heat ski jump reaction 411 -> 277 ms median (held 11 -> 7 runs; worst 469 ms in the first 2.2 s of an event). Die Hard held 10 runs for 75 s then 6 -> 5 runs from 20 s (reaction not measured; stalls 10/0 -> 12/3). 0 desyncs. Idea A (sample pad every field) gained nothing: hooks already sample per field.
- **Verdict:** works
- **Raw data:** branch claude/game-feel-audit (402b40916)
- **Source:** R11's private notes: game-feel audit
