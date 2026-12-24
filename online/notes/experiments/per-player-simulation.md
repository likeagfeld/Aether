# Delay: Per player in the simulator

**Question:** Does deciding each player's input at their own helper cut the pauses for up to 10 players?

**Verdict:** Works in simulation; never proven with 10 real consoles.

**Setup:** The simulator with made-up lines first, then lines measured in session S0FF11EF.

**Read this first:** Simulation only.

## Runs, newest first

### 2026-12-10: Can an edge game be ended safely in helper 77ed6a8?

- **Ran on:** Simulation (two helpers on test_rooms simulated net and clock, Bomberman room; wip/edge-end-test 7a5d136)
- **Result:** Host mode PASS (both reset, both end, same frames); edge FAIL: neither console resets, both stay in the session, host stop stuck at frame 0 and consoles run on (917/918 runs against a stop at 137); root cause: edge never feeds the relay so stop frame is 0 and the end/watchdog block is skipped; after fix all 8 test_edge_end cases pass including host helper dying
- **Verdict:** works
- **Raw data:** local branch wip/edge-end-test 7a5d136
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7588828283) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7589755217)

### 2026-12-10: Does the always-on LEAD measure survive real-helper guard checks?

- **Ran on:** Simulation / helper tests (claude/session-helper 77ed6a8)
- **Result:** Without the go-back guard samples on a 60 ms line fell to 12.7 ms; a 5-field pause gave a 150 ms sample; start-of-session samples were 425-475 ms; guards added; WH 4P at 3 seats Beetle-proven (21,270 frames, 0 desyncs) but never on real Saturns; an edge seat actually lowering through real helpers not yet measured; e2e 31/31, lockstep 155 pass
- **Verdict:** unclear
- **Raw data:** branch claude/session-helper 77ed6a8
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587000649)

### 2026-12-10: Why does the sim predict edge WH p90 one frame worse than host at the same fixed delay?

- **Ran on:** Simulation per-press traces
- **Result:** Cause is a sim artifact: at WH fixed 7 seed 1, 77% of edge presses are moved 1-7 frames (318 of the 326 at or above p90), host moves none; Bomberman seed 3: 93 moved presses (3%) are exactly the p99 tail; without moved frames WH 7/7/9 and Bomberman 12/12/12, at or under host; helper has no owner deadline so hardware expected near host's 8/9/11-12; corrects the pre-registered rows
- **Verdict:** works
- **Raw data:** scratchpad trace_press.py, branch aether-sim
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586493980)

### 2026-12-10: What does the sim predict for the first 2-Saturn session (pre-registered before hardware)?

- **Ran on:** Simulation (aether-sim c5972ac, 2 seats, div-4 lines 84 ms modem RTT, seeds 1/2/3/7, 56 runs, 0 desyncs)
- **Result:** Press-to-reaction median/p90/p99 and stalls per min: WH host fixed 7 8/9/11-12, 283-300; WH edge fixed 7 8/10/11-14, 25-36; WH host fixed 6 8/9/11, 383-449; WH edge fixed 6 8/10/12-13, 44-48; Bomberman host adaptive 12/13/13-14, 2.1-2.4; Bomberman edge as today 10-12/11-12/12-14, 1.3-3.7; Bomberman edge with LEAD 11-12/12-13/13-14, 0.9-2.9; fixed 6 gives no better median than 7
- **Verdict:** works
- **Raw data:** branch aether-sim c5972ac
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586334153)

### 2026-12-10: Does an always-on path measure from the LEAD field let edge per-seat delays come down again?

- **Ran on:** Simulation (aether-sim c5972ac local; reads 2, loss repair, own down leg, cap 2; seeds 1,2,3,7)
- **Result:** Calibration 4 and 10 players 5 min: pauses with lead 0 in all 8 runs vs host x2 0/0/127/95 and 0/0/114/51 per 10 h; mean delay lead 14.25-14.78, oracle 14.0-14.46, host x2 17.5-18.7; p99 equals the oracle's or +1; seat 2 spiked +150 ms each way for 60 s over 10 min: waits-only raised to 30-34 and never lowered, lead came back down a field a minute and ended within 1 field of the oracle; pauses lead 0-30.6 vs host x2 15-153 per 10 h; helper-only, not yet validated
- **Verdict:** works
- **Raw data:** branch aether-sim c5972ac (local, not pushed)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7584802085)

### 2026-12-10: Sim rerun of edge vs host at FIFO window 1.35 and 1.0 for 6-10 players

- **Ran on:** Simulation (S0FF11EF calibration, 5-minute sessions, seeds 1,2,3,7)
- **Result:** At 1.35 edge fails p99 (6 players 18-23, 8 players 20-24, 10 players 22-24 vs host x2 20-24, one-bad 42-86 vs 42-46) with 3-14 overruns per 5 min; at 1.0 edge passes every row except one-bad seed 3 (38 vs 37); delay edge 14.0-15.0 vs host x2 18.1-19.1 frames; cause is overruns in the 0.85-field gap after a modem leg delay drop, about 20 bytes vs 16-byte FIFO; with no overruns 1.35 and 1.0 give the same numbers; real 10-seat S0FF11EF single-read runs show 0 overruns (S5 fixed 15 attempts 0 and 1 about 17,500 runs each; fixed 12 rx_bad 4), so the sim overruns look like a line-model artifact
- **Verdict:** unclear
- **Raw data:** branch aether-sim b7e8f4f cb1bde2; rows.jsonl and nobunch.jsonl local, not posted
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7583869796)

### 2026-12-09: Does edge equal host in R-F with fixed delay on the Mac rig with probe discs?

- **Ran on:** Mac Beetle + bot, fixed delay, --lag-probe
- **Result:** Bomberman delay 6: R-F 7 (200/200 presses), 0 pauses/min, 25/25 digests equal; Bomberman on 14400,15 line delay 10: R-F 11, 0 pauses, equal; WH delay 6: R-F 8, 0 pauses, equal; edge equals host on every run; design gap: delays only go up because per-seat samples exist only while a console waits
- **Verdict:** works
- **Raw data:** branch claude/edge 43c8517
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7566498594)

### 2026-12-09: How much delay do edge and host models add at 2-10 players, calibrated on two real homes?

- **Ran on:** Simulation calibrated on two real homes (measured lines)
- **Result:** Per home Saturn-to-DreamPi RTT about 121/129 ms, DreamPi to DreamPi about 21 ms; delay edge vs host: 2 players about 13.3 vs about 14.1 frames, 4-10 players about 15 vs about 18-19; press-to-reaction p50/p90/p99 at 10 players edge 14/15-17/17-19, host x2 18-19/19-20/20-21; all edge numbers are sim numbers, hardware not yet proven
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7559738748)

### 2026-12-09: Does EdgeDelay on real samples agree with the simulator?

- **Ran on:** Simulation / replay of real samples
- **Result:** S0FF11EF A's samples through EdgeDelay gave 198.2 ms, 13 fields, matching the sim's 13
- **Verdict:** works
- **Raw data:** branch wip/aether-edge a18e37d
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7550591064)

### 2026-12-09: Does the re-evaluation rule and one-bad scenario keep edge acceptable in the sim?

- **Ran on:** Simulation (synthetic one-bad line, 5-10 min sessions)
- **Result:** Re-evaluation every 60 s, 300 quiet runs to lower: no added pauses at 2/4/10 players in 5 min, but at 10 players 10 min 3 pauses vs 1 fixed. One-bad at 10 players seeds 1-3 (delay / pauses per player-min): median seat 25.9 / 0.304, worst seat 27.5 / 0.361, host x2 24.6 / 3.849. Press-to-reaction p50/p90/p99 measured lines 14/15/17 to 14/15/18 vs host x2 18-19/19-20/20-21; one-bad seed 3 p99 38 vs 37; per-seat delay: measured lines 10 players 0 pauses 14/16-17/18-19, one-bad seed 1 stays 1-2 frames over host p99 under every cap
- **Verdict:** works
- **Raw data:** aether-sim 8ca421f ec95f7f 517d114
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7550591064) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7551901331) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7554514438) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7555493697)

### 2026-12-09: Do loss-driven repair and two reads per field fix edge at 6-10 players in the sim?

- **Ran on:** Simulation (seeds 1-3, held-out 7)
- **Result:** Delay / pauses per min / stalls per min at 10 players: host 19.1 / 1.635 / 12.9, host x2 19.1 / 0.027 / 3.2, edge 21.3 / 0.331 / 7.5, edge+a 16.0 / 0.391 / 1.3, edge+b 15.3 / 0.010 / 2.2, edge+a+b 15.3 / 0.003 / 1.9; at 6 players edge+a+b 15.3 / 0.000, 8 players 15.3 / 0; loss-driven repair alone added pauses (78/113/218 FIFO overruns at 6/8/10 players each resent at a round trip), 0 overruns with two reads; held-out seed 7 edge+a+b 17 / 0 vs host x2 20.0 / 0.010
- **Verdict:** works
- **Raw data:** aether-sim fb615b6
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7542409910)

### 2026-12-09: In the calibrated sim, does edge-decided stay at or below host delay with fewer pauses?

- **Ran on:** Simulation (2-10 players, 3 seeds x 10 min, 0 desyncs)
- **Result:** First table (delay frames / pauses per min): 2 players edge 20.3 / 0.00 vs host 13.4 / 0.05; 10 players 22.0 / 0.22 vs 18.8 / 1.65; at host's delay edge pauses 0.00 to 0.24 per min. Stacked per-leg q0.999 overstated the path q0.999 by 55-108 ms; with path q0.995 and decoupled FIFO term edge 13.3 / 15.3 / 16.3 / 16.7 / 18.5 frames at 2/4/6/8/10 players vs host 14.1 / 18.2 / 18.8 / 18.9 / 18.9; 10 players seeds 1-3 mean edge 21.3 / 0.331 vs host 19.13 / 1.635 pauses per min because of FIFO queue wait (p99.5 93-261 ms)
- **Verdict:** works
- **Raw data:** aether-sim cef14ed dac098b
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7540025856) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7540272537) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7541744427) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7541773309)

### 2026-12-09: Does the per-seat 'edge' delay hold the retail-plus-delay latency?

- **Ran on:** Mac emulator + bot, Winter Heat and Bomberman
- **Result:** Fixed-delay edge passed: press-to-reaction = retail + delay on 200 of 200, 0 desyncs, digests equal edge=host.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-05: Is the +6-7% total pauses from #31's watcher detach real?

- **Ran on:** Simulation (10 seats + 2 watchers, 20 min, seeds 1-20)
- **Result:** Pauses per 10 player-hours detach vs wait: all-good 411 vs 405 (+1.5%, p 0.58), home-mix 1,014 vs 1,026 (-1.2%), transcontinental 911 vs 865 (+5.2%, p 0.030), pathological 4,632 vs 4,310 (+7.5%, p 0.0006); watcher-caused player delay 0 vs 1.3/2.3/3.1/134.2 s per session-hour; 1.20-1.45 detaches per session; about 1.2 of 2 watchers detached even on all-good lines; 0 desyncs
- **Verdict:** unclear
- **Raw data:** aether-sim 3a0bf67
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7431693395)

### 2026-12-05: Does edge-decided input still beat the fixed (#28+#31) model, and does per-player delay help?

- **Ran on:** Simulation (synthetic lines, 20 min x 3 seeds)
- **Result:** Pauses per 10 player-hours fixed -> edge: 10+2 all-good 499 -> 176, home-mix 1,367 -> 145, one-bad 4,444 -> 399, transcontinental 1,233 -> 151, pathological 4,911 -> 519; 4 seats 266 -> 25, 629 -> 55, 4,144 -> 615, 489 -> 55, 4,063 -> 671; US geography 482 -> 73. Edge worse on moved presses (7-99 and 24-118 per 1,000 at 10+2 vs 0), 5-7x more overruns, pathological delay 41.3 vs 27.3. Per-player delay: US geography 40 pauses per 10 h (73 shared edge), 6 moved presses per 1,000 (15), bad modem about 0.9 s press to screen, at 10 seats stalls about 6-8x higher
- **Verdict:** works
- **Raw data:** aether-sim commits d078398 33a7d44 f1e4046
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7431139163)

### 2026-12-04: Does edge-decided input cut pauses against the pre-#28 model?

- **Ran on:** Simulation (synthetic lines, 3 seeds)
- **Result:** Pauses per 10 player-hours, old -> edge: all-good 718 -> 176, home-mix 2,124 -> 145, one-bad 5,173 -> 399, transcontinental 4,280 -> 151, pathological 6,582 -> 519 (4.1x-28.3x fewer); pauses caused by another player 1,745 -> 1 home-mix, 3,709 -> 1 transcontinental; edge had more stalls on all-good (1,355 vs 409 per player-hour); edge delay 12-26 frames (39-43 pathological); moved presses 30-217 per 1,000 against a target under 1. Earlier claim of 4-35x was corrected to 4.1-28.3x
- **Verdict:** works
- **Raw data:** none named (#26)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7430568424)
