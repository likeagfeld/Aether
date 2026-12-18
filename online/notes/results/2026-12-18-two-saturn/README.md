# Two real Saturns, 2026-12-18

Diagnostics runs between two real Saturns, both on NetLink modems.

## Setup

- RUDGER: our real Saturn via DreamPi. FARKUS2: the other dev's real Saturn via DreamPi .97.
- Helper b4687b85, built from branch claude/test-tonight at d19ab30de.
- Paint test, 2-minute runs (`length` 120 s in every plan), disc 261218, NTSC on both.
- "P2 jitter" = 40 ms + 30 ms jitter + 2% loss in bursts of 2, applied to FARKUS2's path. The helper measured about 2% loss and 55 ms mean on it.
- Columns: lag s = lag at the end of the run; s/min = lag slope; stalls = worst stalled frames of the two seats; delay = final input delay. Every run in every sweep ended with identical CRCs on both consoles.

## Files

- `sweep1-runs1-16-compare.txt`: helper compare table, runs 1-16 (run 17 ended early, below).
- `20261218-195652-25cb17ad-2.json`, `20261218-200142-25cb17ad-3.json`: sweep 2.
- `20261218-205030-limits-sweep.json`: sweep 3.
- `session-20261218-183706-9ba861c3.jsonl`: a session log of 10 s snapshots (32 lines). No run labels in it.

## Sweep 1 (runs 1-16, heavy then bursty presses, then P2 jitter)

| run | label | lag s | s/min | stalls | delay |
|---|---|---|---|---|---|
| 1 | Standard, adaptive, heavy | 0.31 | +0.000 | 30 | 13 |
| 2 | adaptive step1, heavy | 0.42 | -0.010 | 18 | 13 |
| 3 | breaks now, heavy | 0.47 | +0.010 | 21 | 14 |
| 4 | Standard, fixed 12, heavy | 0.31 | -0.010 | 12 | 12 |
| 5 | Standard, edge, heavy | 7.20 | +4.490 | 487 | 15 |
| 6 | edge v2, heavy | 0.22 | -0.009 | 6 | 20 |
| 7 | Standard, adaptive, bursty | 0.30 | +0.000 | 13 | 12 |
| 8 | adaptive step1, bursty | 0.29 | +0.009 | 29 | 13 |
| 9 | breaks now, bursty | 0.39 | -0.010 | 18 | 13 |
| 10 | Standard, fixed 12, bursty | 0.33 | +0.000 | 14 | 12 |
| 11 | Standard, edge, bursty | 4.51 | +3.154 | 287 | 12 |
| 12 | edge v2, bursty | 0.35 | +0.000 | 15 | 20 |
| 13 | Standard, adaptive, heavy, impaired, P2 jitt | 0.89 | +0.009 | 45 | 22 |
| 14 | adaptive step1, heavy, P2 jitter | 1.33 | +0.000 | 72 | 21 |
| 15 | breaks now, heavy, P2 jitter | 1.03 | -0.010 | 55 | 21 |
| 16 | Standard, fixed 12, heavy, impaired, P2 jitt | 37.06 | +14.688 | 2358 | 12 |

Run 17 (edge, heavy, P2 jitter) ended at 51 s, 8.7 s behind, when RUDGER's Saturn re-attached. No results file was saved for it.

## Sweep 2 (runs 17-24 of the same plan)

Numbering follows file order (the files carry none), so run 17 here is a fresh run of the edge case that ended early in sweep 1. All with P2 jitter. The -2 file has bursty presses, the -3 file heavy.

| run | label | lag s | s/min | stalls | delay |
|---|---|---|---|---|---|
| 17 | Standard, edge, bursty, impaired, P2 jitter | 7.66 | +3.719 | 505 | 17 |
| 18 | edge v2, bursty, P2 jitter | 0.2 | -0.009 | 23 | 20 |
| 19 | Standard, adaptive, bursty, impaired, P2 jitter | 0.96 | +0.030 | 56 | 21 |
| 20 | adaptive step1, bursty, P2 jitter | 0.99 | -0.010 | 53 | 21 |
| 21 | breaks now, bursty, P2 jitter | 0.94 | -0.010 | 50 | 21 |
| 22 | Standard, fixed 12, bursty, impaired, P2 jitter | 32.95 | +13.078 | 2025 | 12 |
| 23 | Standard, edge, heavy, impaired, P2 jitter | 6.91 | +4.062 | 441 | 21 |
| 24 | edge v2, heavy, P2 jitter | 0.2 | -0.009 | 16 | 20 |

## Sweep 3 (limits-sweep.json)

edge_v2 with caps, with no stall-raise (`edge_stall` 0), and fixed 8 and 10. Plan was 14 runs; it stopped at run 13, so the file holds runs 1-12 and run 13 (and 14) have no result. Heavy presses; runs 8-12 have P2 jitter.

| run | label | lag s | s/min | stalls | delay |
|---|---|---|---|---|---|
| 1 | v2 cap16, heavy | 0.27 | -0.010 | 10 | 16 |
| 2 | v2 cap14, heavy | 0.28 | +0.050 | 8 | 14 |
| 3 | v2 cap12, heavy | 0.57 | +0.190 | 27 | 12 |
| 4 | v2 no stall-raise, heavy | 0.44 | +0.017 | 18 | 14 |
| 5 | v2 no stall-raise m0, heavy | 0.41 | +0.010 | 17 | 14 |
| 6 | fixed 8, heavy | 12.41 | +5.649 | 747 | 8 |
| 7 | fixed 10, heavy | 0.6 | +0.090 | 30 | 10 |
| 8 | v2 cap16, heavy, P2 jitter | 0.59 | +0.017 | 31 | 16 |
| 9 | v2 cap14, heavy, P2 jitter | 4.86 | +2.670 | 295 | 14 |
| 10 | v2 cap12, heavy, P2 jitter | 13.8 | +7.614 | 856 | 12 |
| 11 | v2 no stall-raise, heavy, P2 jitter | 0.32 | +0.060 | 10 | 20 |
| 12 | v2 no stall-raise m0, heavy, P2 jitter | 0.25 | +0.009 | 10 | 19 |

## Findings

- Old edge drifts everywhere: +4.49 s/min (heavy) and +3.15 s/min (bursty) clean, +3.7 to +4.1 s/min with P2 jitter, ending 4.5 to 7.7 s behind.
- edge_v2 holds 0.2 to 0.35 s lag in sweep 1 and 2, but its delay is 17-20 under P2 jitter and 20 even clean in sweep 1. Sweep 3 shows the delay follows the cap (16, 14, 12 clean give delay 16, 14, 12) and the stall-raise, not the input quality.
- edge_v2 with edge_stall 0 picks delay 14 clean and 19-20 under P2 jitter, and stays smooth (stalls 8-18 clean, 9-10 jittered, lag 0.25-0.44 s).
- edge_v2 with a hard cap collapses under jitter: cap 14 ends 4.86 s behind, cap 12 ends 13.8 s behind. Clean, cap 12 is already the worst edge_v2 result (0.57 s).
- Fixed delay: fixed 12 collapses under P2 jitter (37.06 s behind, +14.688 s/min, sweep 1 run 16 and 32.95 s in sweep 2 bursty) and is fine clean. Fixed 8 fails even clean (12.41 s, +5.649 s/min). Fixed 10 clean is fine (0.6 s).
- Adaptive, "breaks now" (raise_now) and adaptive step1 (lower_step 1) end within 0.3 to 1.3 s with delay 12-22 in every case; raise_now is about the same as adaptive (jitter: 1.03 vs 0.89 heavy, 0.94 vs 0.96 bursty). lower_step 1 gives no gain (1.33 vs 0.89 heavy, 0.99 vs 0.96 bursty).

## Bugs seen

- Run 17 ended when RUDGER's Saturn re-attached.
- `diag leave` did not stop a far-behind paint run.
- A+B+C+Start on the paint disc lands on "Game over: press Reset".
