# Delay: Adaptive, Fixed, At breaks, Per player

**Question:** Which way of choosing the input delay is smoothest?

**Verdict:** Adaptive is the safe one; Per player equal or better in some runs, unsettled.

**Setup:** Two-minute paint runs or real games with the same input. "Edge" is the old name of Per player. Stalled = time the picture stood still; behind = how far the game fell behind real time.

**Read this first:** Fixed 12 holds only on a clean line; Fixed 8 and 10 fell behind; At breaks never rose under constant input, and in Winter Heat it met no break in 5 minutes. Numbers cannot say which one feels better.

## Runs, newest first

### 2027-01-02: Do a chosen Fixed number, measured Fixed and At breaks play in real games?

- **Ran on:** 2 emulated consoles on one Mac, 14,400 bps and 15 ms each way in the line, pads driven by script, Aether's menu, about 5 minutes a game; helper of claude/room-choices-helper, games 1-4 at 5ff31c60, 5-7 at f929dd1e
- **Result:** All 7 games in step to the end (digests equal) and back in the room. Saturn Bomberman at 60 steps/s except at the same loads of each game: Fixed 12 held 12 from frame 0; At breaks went 6, 10, 9 and then 17 at a break, though the consoles asked for 11: every wait before the break had added 3 to the raise put off. After the fix (f929dd1e) 6, 11, 10, 11. Winter Heat with measured Fixed, At breaks and Adaptive ran at 10-30 steps/s (30 is its full speed) with the Mac's load at 13-58, so its feel says nothing. At breaks met no break there in 5 minutes, before and after the fix: 6 all the time.
- **Open:** In the slow Adaptive game of Winter Heat the delay stood at 15 for about 100 s though the helper wanted 4-5; the script's constant presses may be why (a lowering needs two equal pad frames in a row). To be repeated on a calm Mac.
- **Verdict:** works (Saturn Bomberman); unclear (Winter Heat)
- **Raw data:** \~/sblab/room-settings-2027-01-02/logs (before-fix: games 1-4)

### 2026-12-23: Does Winter Heat driven by script reach real play on 2 Saturns?

- **Ran on:** 2 real Saturns, public path, scripted, Per player then Adaptive, turn-taking on
- **Result:** Per player delay per seat 6 -> 12/13 -> 11/12 runs; Adaptive 6 -> 14 -> 7 and 6 -> 12 -> 6; in step throughout
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012185295) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012503545)

### 2026-12-23: Does Per player mode compare console checks and how does its delay behave in Winter Heat?

- **Ran on:** Emulator, Winter Heat rebuilt disc, two consoles, 5.5 minutes, from a session file
- **Result:** 2,076 checks per console compared, no desync, bundle digests equal; delay rose to 14 runs after loads and came down one run every 10 s, Adaptive 5-6; extra traffic about 105 B/s each seat and 75 B/s per seat from host at 60 runs/s; helper suite 1,329 run, 5 skipped, 1 failure (test expects disc version 5, now 6); later correction: not load time counted as line time but EdgeDelay.budget with under 200 samples, 12 runs of 200 ms at 60 become about 390 ms at 30
- **Verdict:** works
- **Raw data:** claude/edge-checks-rc dcc335812
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8002111820) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8002202456)

### 2026-12-23: How do Adaptive and Per player (edge) delay compare in Winter Heat over about 5 min on two emulated consoles?

- **Ran on:** Emulator (Beetle pair), disc fe31984d (not the active-player hook), helpers rc (aafe42d9) and wh/helper variants
- **Result:** Adaptive runs: 0 desyncs, 12-14 digests compared; stalls console 1 / 2 = 145 / 41 (round trip 108 / 104 ms) and 23 / 130 (108 / 106); delay moved 8 -> 11, 11 -> 6, 6 -> 5 across rate changes and ended at 5 then 9. Edge (decided per player) run 115236: 176 / 47 stalls (113 / 109 ms), per-seat delay 6 -> 14, at 30 runs/s average 365-447 ms and settled in up to 48.2 s; release stalled up to 12 s at frame 6 at start. Edge with per-player-delay (133450): 135 / 23 stalls (93 / 142 ms), delays 6 \<-> 5. Edge with both fixes (143244): at 30 runs/s old delay 352 ms settled in 13.3 s (worst 48.2) vs new 212 ms in 0.4 s (worst 2.1); at 60 runs/s old 220 ms in 1.1 s vs new 215 ms in 2.0 s (worst 5.8). That run's check FAILED on seat 1 not compared; seat 2's A+B+C+Start leave left seat 1 playing on 53 s with ten stops of 0.23-2.95 s.
- **Verdict:** works (30 runs/s much better; leave left stops)
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-114632..., -115236..., -115824..., -133450..., -143244... (SIDE-BY-SIDE.txt)
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-143244-winter-heat-two-consoles-edge/RESULT.txt and SIDE-BY-SIDE.txt

### 2026-12-18: How does "Per player" (edge v2) feel in real games on the public test?

- **Ran on:** 2 real Saturns (Rudger's DreamPi/Saturn + Farkus's), NetLink, public internet
- **Result:** Burning Rangers in a Per player room: lead of about 14-17 frames with round trip about 107-123 ms on Rudger's side. Feel: Legend of Oasis snappy, Virtua Fighter playable but noticeable latency, Burning Rangers a mess but no worse than before (mess is the game patch, not the delay); overall "it felt good". Per player holds about 17-20 frames against Adaptive's 11-13 on a clean line, but stays about 0.2 s behind under jitter where Adaptive is about 1 s.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7861122530) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7876147010)
- **Second record of this run:** User feel on Per player: Oasis snappy, VF playable but noticeable latency, Burning Rangers a mess (a patch problem, not delay). Seat swap from the host page did not work in VF or Oasis. Per player on hardware measured 20 (cap) / 14 with stall-raise off, worse than Adaptive. (R11's private notes: aether online plan; R11's private notes: game-feel audit)

### 2026-12-18: Is edge v2 without stall-raise (edge_stall 0) smoother than adaptive?

- **Ran on:** 2 real Saturns, same day's sweep
- **Result:** Edge v2 with edge_stall 0 smoothest: 0.25-0.44 s behind per 2 min, about 14 frames clean, about 20 jittered; adaptive 0.3 s clean, about 1 s jittered, 11-13 frames. Numbers cannot say which feels better.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7854383058)

### 2026-12-18: Sweep runs 17-24 on the jittered P2 line

- **Ran on:** 2 real Saturns, NetLink
- **Result:** Every run drew the same picture. Lag/stalls/delay, bursty: edge old 7.66 s/505/17; edge v2 0.20/23/20; adaptive 0.96/56/21; lower_step 0.99/53/21; raise_now 0.94/50/21; fixed 12 32.95/2025/12. Heavy: edge old 6.91/441/21; edge v2 0.20/16/20. Edge v2 best or tied in every condition (0.2-0.35 s behind per 2 minutes) but delay 17-20 frames on clean line vs adaptive 11-13; level on jittered (20 vs 21). Fixed 12 holds only on a clean line.
- **Verdict:** works
- **Raw data:** branch claude/test-tonight
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7851875392)

### 2026-12-18: Sweep runs 1-16 of delay methods on two real Saturns (clean line and jittered P2 line)

- **Ran on:** 2 real Saturns (Rudger's DreamPi + Farkus2), NetLink
- **Result:** Every run drew the same picture. Lag/stalls/delay, heavy input: adaptive 0.31 s/30/13; lower_step 0.42/18/13; at breaks raise_now 0.47/21/14; fixed 12 0.31/12/12; edge old 7.20/487/15; edge v2 0.22/6/20. Bursty: adaptive 0.30/13/12; lower_step 0.29/29/13; raise_now 0.39/18/13; fixed 12 0.33/14/12; edge old 4.51/287/12; edge v2 0.35/15/20. Heavy, P2 jittered (40 ms, +-30 ms, 2% loss bursts of 2): adaptive 0.89/45/22; lower_step 1.33/72/21; raise_now 1.03/55/21; fixed 12 37.1/2358/12. Lag measured at 59.825 Hz. At breaks with raise_now ends 0.4-0.5 s behind (was about 78 s). lower_step no gain. Run 17 (old edge, jittered): Saturn re-attached at 51 s, 8.7 s behind, room broke up.
- **Verdict:** works
- **Raw data:** branch claude/test-tonight (d19ab30de)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7851348995)
- **Second record of this run:** Sweep 1 (runs 1-16): Adaptive lag 0.31 s, 0 s/min, 30 stalls, delay 13; step1 0.42; breaks 0.47; Fixed 12 0.31; old Edge 7.20 s behind (+4.490 s/min, 487 stalls, delay 15) heavy and 4.51 s (+3.154) bursty; Edge v2 0.22 and 0.35 s (delay 20). With jitter: Adaptive 0.89 (delay 22), step1 1.33, breaks 1.03, Fixed 12 collapsed to 37.06 s behind (+14.688 s/min, 2358 stalls). Run 17 (edge, heavy, jitter) ended at 51 s, 8.7 s behind when Rudger's Saturn re-attached (no result file). Sweep 2 (runs 17-24): edge 7.66 s (+3.719), edge v2 0.2, adaptive 0.96, step1 0.99, breaks 0.94, Fixed 12 32.95 s (+13.078). Every run ended with identical CRCs on both consoles. Also seen: diag leave did not stop a far-behind run, and A+B+C+Start on the paint disc landed on 'Game over: press Reset'. (\~/Projects/retro/saturn/apps/aether/.claude/worktrees/room-seats-discs/online/notes/results/2026-12-18-two-saturn/README.md; sweep1-runs1-16-compare.txt)

### 2026-12-18: Which room delay method (adaptive, fixed, at breaks, edge) is smoothest?

- **Ran on:** Overnight runs on real Saturn, MiSTer and Beetle; 40 two-minute paint runs
- **Result:** Picture matched on every console in every run. Adaptive and fixed 12 close to smooth on the real Saturn: stalled 0.13-0.42 s and 0.17-0.23 s per 2 minutes. At breaks never raises under constant input and fell about 78 s behind. Edge drifts after 30-60 s by 5-28 s per 2 minutes on the real Saturn; its 45-60 frame delay spikes came from the test's idle ending being counted as path time and carrying into the next run. Adaptive has occasional bursts from dropping 2-3 frames of delay at once. Old "behind" figure assumed 60 Hz but the console runs about 59.83 Hz, so part of it was a counting error. Fastest serial gave no visible gain over Standard. Results muddied by mixing in emulator and MiSTer.
- **Verdict:** unclear
- **Raw data:** branch claude/test-tonight
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7843542259)
- **Second record of this run:** Every run had identical pictures. Adaptive and Fixed (12) smoothest: about 120.0-120.5 s per 2-min run, at most 0.6 s stalled, delay 10-12. Edge started and stayed at delay 4 and cost 0.3-8.6 s per 2 min (drifting, 1-3 s behind, worst 8; a seat delay spiked to 45-60); 'At breaks' under constant mash never raised delay: 198 s per 120 s (78 s stalled). Real Saturn was in only 18 of 40 runs: on it adaptive 0.13-0.42 s per 2 min, fixed12 0.17-0.23, breaks 78, edge 4.75-28.6. Fastest serial gave no visible gain. An earlier run left the MiSTer out of the paint session and a Saturn started via the Aether menu was left out of plans that needed a speed check (fixed later). (R11's private notes: aether online plan)

### 2026-12-18: What do caps and no-stall-raise do to Edge v2, and does a low fixed delay work?

- **Ran on:** 2 real Saturns, same paint test (sweep 3, 12 of 14 planned runs)
- **Result:** Edge v2 cap 16 / 14 / 12 clean: lag 0.27 / 0.28 / 0.57 s, delay 16 / 14 / 12; no stall-raise delay 14, lag 0.44 s. With jitter: cap 16 0.59 s, cap 14 4.86 s behind (+2.670 s/min), cap 12 13.8 s behind (+7.614), no stall-raise 0.32 and 0.25 s at delay 20 and 19. Fixed 8 clean 12.41 s behind (+5.649 s/min, 747 stalls), fixed 10 clean 0.6 s. Plan stopped at run 12; runs 13-14 have no result. (The audit notes: Fixed 10 clean gave 30 stalled frames in 2 min vs Adaptive 12-13, one run.)
- **Verdict:** works (hard caps and low fixed delays fail)
- **Raw data:** \~/Projects/retro/saturn/apps/aether/.claude/worktrees/room-seats-discs/online/notes/results/2026-12-18-two-saturn/20261218-205030-limits-sweep.json
- **Source:** \~/Projects/retro/saturn/apps/aether/.claude/worktrees/room-seats-discs/online/notes/results/2026-12-18-two-saturn/README.md; R11's private notes: game-feel audit
