# Delay: how much to ask for

**Question:** How should the helper size the delay, and how fast may it come down?

**Verdict:** Today's rule stays; a smaller margin only adds waits.

**Setup:** Simulation on made-up and recorded lines, checked against logs.

**Read this first:** Closed on 2026-12-22: a margin under 50 ms (17 ms saved, about three times the waits). "One-way path plus 50 ms" failed.

## Runs, newest first

### 2026-12-26: Can Adaptive raise the delay before the game has gone from 30 to 60 steps a second?

- **Ran on:** Simulation on recorded real modem lines, whole games of 205 s with Bomberman's steps, the same seeds before and after
- **Result:** Waited a console in the first 60 s, then a minute after them: Bomberman with 2 consoles 615 -> 358 ms, 140 -> 139 (24 seeds); with 4 634 -> 409, 267 -> 269 (standard error 1.9, 104 seeds); a game going back and forth between 30 and 60, 2 consoles 723 -> 396, 273 -> 102; 4 on modems 847 -> 518, 300 -> 294; games at 20 or 30 throughout within 3 ms either way. Per player already did this and is unchanged. Left at the start: the time until 30 round trips are known, and waiting for another console's load
- **Verdict:** works (simulation only)
- **Raw data:** \~/sblab/room-labels/start; claude/room-labels b3b1de5e
- **Source:** R11's own run

### 2026-12-24: What would fixing the tunnel queue and other delay rules save in a simulated game?

- **Ran on:** Simulation (bud.py, run1.py, run2.py), recorded real-Saturn leg timings, 2 and 4 seats at 60/30/20 runs/s, lines clean, +60/2%, jitter
- **Result:** Real leg, 2 seats 60/s: now delay 11.3 runs / 189 ms, waits 6.0 a min; rest 60 s 185 ms; rest 30 s 187 ms; no half 183 ms (waits 8.9 a min); quarter 184 ms. 4 seats 60/s: now 12.0 runs / 199 ms, waits 10.7 a min; no half 188 ms but waits 19.1 a min. 30/s: 7.2 runs / 242 ms vs rest 30 + thin 208 ms (waits 2.7 a min); 20/s: 5.0 runs / 250 ms unchanged. 'Per player as recorded' 12.0 runs / 200 ms vs 'tunnel of Python 2' 11.4 runs / 189 ms. Verdict: rules all rougher at 60 runs/s for 2-10 ms saved, leave; only 'rest 60 s' worth a hardware try after the tunnel fix. Delay savings ranked: tunnel fix 0-1.6 frames, Per player default, faster serial perhaps 15-35 ms (NetLink only), earlier pad send in Oasis and Death Tank up to 14 ms, compression off alone about 8 ms (one test), Per player resting one frame lower about 8 ms.
- **Verdict:** works (simulation)
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-24-delay-budget
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-24-delay-budget/run1.txt, run2.txt; R11's private notes: aether online plan

### 2026-12-23: Does a better delay start rule help over many lines? (1,728 simulated cases, 12 seeds)

- **Ran on:** Simulation (matrix4.py), old start (rc) vs new start (rcnew), lines clean, leg, +60/2%, jitter, bad, bad@20, load, fast.1%, fast2%, 60/30/20/17 runs/s, 2 and 4 consoles
- **Result:** Clean 60/s 4 consoles: start delay median 300 -> 166.7 ms, settling 35.05 -> 0.182 s; leg 60/s 4c: start 500 -> 183.3 ms. On +60/2% the new start lost 753 vs 653 ms (median) but fewer worst-case (3,270 vs 6,354); bad@20 lost 1,203 vs 4,733 ms median. Overall clean median settled 150 ms both; 30 and 20 runs/s identical. No desync lines.
- **Verdict:** works
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-delay-start-12-seeds (b911yp17c.txt, m12.jsonl)
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-delay-start-12-seeds/b911yp17c.txt

### 2026-12-22: How long does Blast Chamber's movie wait read as a round trip, with and without a closing packet?

- **Ran on:** Simulation, AO's helper, simulated 110 ms line
- **Result:** Round trip median reading 214 ms (p95 about 238) with the current fix; helper's held round trip rose to 181-214 ms, so the delay ask grows about 70-100 ms. With a closing packet the same simulation gives a median of 147 ms. Not run on a rig.
- **Verdict:** works
- **Raw data:** branch claude/sync-fixes
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966872102)

### 2026-12-22: Does the stall-shrinks-windows fault in the seconds-based delay windows reproduce?

- **Ran on:** Host export / simulation
- **Result:** Reproduced: 60 runs/s, one step holding 2 bundles, a 3 s pause 1 s later, then 100 runs. Old AO reports spare (2, ...) and does not lower; the branch reports (9, ...) and lowers 6 -> 2 with the 2-held step 2.7 s old. A 0.6 s stall reads 32 runs/s and halves the windows the same way. Three reverted-window copies each fail 2-3 DelaySeconds tests.
- **Verdict:** doesn't
- **Raw data:** branch claude/delay-abc (a6f1b2d84)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7943598008)

### 2026-12-22: Does sizing the ask as one-way path + 50 ms (plan B) pass the Dec 18 jitter profile?

- **Ran on:** Simulation (LoopSim plus datagram model, 3 seeds x 3 minutes)
- **Result:** Sim vs Dec 18 hardware: fixed 12 jittered +12.3 to 12.5 s/min (hardware +13.1 to 14.7); fixed 8 clean +4.9 (hardware +5.6); Adaptive jittered settles 19-20 (hardware 21-22); clean Adaptive 11-12 (hardware 12-13). At 60 runs/s with P2 jitter: Adaptive delay 18-20, slope 0.00-0.07 s/min, 0-10 stalls per 2 min; B (q95 of half loop) delay 16-18, +0.16 to 0.61 s/min, 18-780 stalls; B (median) 16-17, +0.27 to 1.18 s/min, 60-1150 stalls. Clean line B same delay as Adaptive (11-12). At 17 runs/s jittered: B settles 5 (+0.06 to 0.32 s/min, 16-375 stalls), Adaptive 6 (0.00-0.15 s/min, 0-12 stalls). Cause: in host-relay lockstep a seat's press goes seat to host to seat, i.e. the internet round trip. Desync not covered; no consoles used.
- **Verdict:** doesn't
- **Raw data:** branch claude/delay-abc (plan B not on branch)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7938915962)

### 2026-12-22: Does Adaptive with windows in seconds settle faster in slow games?

- **Ran on:** Simulation (LoopSim, real _adapt_delay/LsFeed)
- **Result:** At 17 runs/s with a 400 ms spell then a 110 ms line, delay settles in 35.4 s (was 123.9 s), same as at 60 runs (35.5 s); steady delay unchanged (4 at 17 runs/s). Hardware case expected about 40 s against 106 s plus about 20 s per lowering (about 3.5 min measured). 9 new mutations all caught.
- **Verdict:** works
- **Raw data:** branch claude/delay-abc (a6f1b2d8)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7938915962)

### 2026-12-22: Which modem settings are closed for further testing?

- **Ran on:** Simulation (LoopSim + recorded modem timings edge_a_leg.json) and hardware numbers above
- **Result:** Released delay code on recorded real-Saturn timings settles at 209 ms at 60 steps/s (hardware 200-217): about one frame above the least the line can carry (12 frames holds, 10 marginal, 8 fails). Margin 50 -> 17 ms saves 17 ms and about triples the waits. Closed: 28800 line speed, 9600, 2400, direct mode, EC off, smaller margin. Still open: compression off alone in a real game, faster serial on NetLinks only.
- **Verdict:** works
- **Raw data:** helper/tests/edge_a_leg.json (Aether repo)
- **Source:** R11's private notes: modem setting measurements

### 2026-12-21: Does the adaptive margin and Per player count runs correctly at low game frame rates?

- **Ran on:** Real Saturns (Farkus's side), Burning Rangers logs of Dec 18-19
- **Result:** Burning Rangers measured 15-19 runs/s online. LS_DELAY_MARGIN of 3 runs is 50 ms at 60 runs/s but about 176 ms at about 17 runs/s; on a 283 ms loop, new margin takes BR from 8 runs (about 470 ms) to 6 (about 350 ms). A 4.2 s path sample taken during a load set Per player delay 6 -> 20 at frame 119 (Dec 19 log). Fixed afterwards: floor 10 runs/s; at 17 runs/s 0.28 s gives 6 runs (was 7), 0.4 s gives 8. Not tested on hardware.
- **Verdict:** works
- **Raw data:** branch claude/edge-field-rate (accd08dd9)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7913068097) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7917057482) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7917247716) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7917473836)

### 2026-12-08: Does the real relay put a lowered delay back, and why did the lab adaptive settle at 19?

- **Ran on:** Simulation with the real relay, adapt and feed (Rudger's side) and S92161FE logs
- **Result:** Real relay on a steady 250 ms line goes 19 -> 18 -> 17 and is never put back; on jittery lines put-backs came 78-117 runs later on genuine spikes; the lab sent only 7 bundles ahead (QUEUE 7) while the hook holds 32 so A's console waited on nearly every run (runs 470-505: 125-157 ms each); after QUEUE 7 -> 31 at fixed 22 on a 250 ms line A waited on 912 of 918 runs before and none after, but then no lowering occurred (predicted held -1 vs about 4 in the relay); adaptive rows and pace-stall counts withheld as play behaviour
- **Verdict:** unclear
- **Raw data:** branch claude/adapt-putback a97497e; aether-lab-mode 0d5f8ea
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7528973593) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7530061056) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7531135155) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7531450702) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7531605246)

### 2026-12-08: Why did input stress read "no level clean" and intact NO?

- **Ran on:** Real Saturn + emulator, S5 input stress
- **Result:** At delay 8 (about 133 ms) every level was late because the path's ping is about 160-190 ms; separately after 8 merged changes at 60 per second the disc's matcher (look-ahead 8) lost its place and counted every later value as bad (169 never applied, 138 bad), fixed with one SBLINK rebuild
- **Verdict:** works
- **Raw data:** none named (fix 2a00909)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7522246314)

### 2026-12-07: Does the slow-line fix (#40) change stalls or desyncs?

- **Ran on:** MiSTer (holding core) vs Mac Beetle, Die Hard and Death Tank, 12 runs
- **Result:** 0 rx errors, 0 go-backs, 0 desyncs both arms; no stall difference; one freeze (dhl5) on main at a stage fade.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-05: Does the new helper (#28 + #33) delay and stall differently from the release helper in plain 2P Bomberman?

- **Ran on:** MiSTer + Mac Beetle, local fakemm, 5 min scripted battle x3 (OLD, NEW, OLD)
- **Result:** Delay mean 8.30 / 7.77 / 8.40 (max 10); stalls Mac/MiSTer 1034/31, 1523/9, 1094/23; stalls per 10 s at delay 7: 86 / 81 / 77, at delay 9: 0; fields/s 59.3 both consoles; time not advancing 1.1-1.5%; MiSTer helper CPU 37/40/37%; no desync. NEW no worse; but the helper keeps lowering to 7 where the \~106 ms Mac line stalls about 8 times a second and 9 is stall-free. Also: MiSTer helper at about 100% CPU in S5 was lab load, a plain game runs it at 37-40% CPU and 59.3 fps
- **Verdict:** works
- **Raw data:** none named (main 85ae3a0 vs c558745f)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7432950322)

### 2026-12-05: Does main's helper do worse than the release helper?

- **Ran on:** Mac Beetle + MiSTer, plain 2P Bomberman
- **Result:** Main (#28+#33) no worse than release c558745f: 59.3 fps, 1.1% not advancing on both. Both helpers lowered to delay 7 where the Mac stalls about 8 a second (0 stalls at 9), so the lowering rule is too eager.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-04: Does the #28 delay-ask fix cut stalls on long paths, and at what delay cost?

- **Ran on:** Simulation (synthetic lines)
- **Result:** Stalls per player-hour, delay in frames: 10+2 transcontinental 3,217 -> 483, delay 14.7 -> 21.3; 10+2 home-mix 894 -> 586, 14.7 -> 16.9; 4-seat transcontinental 4,088 -> 227, 13.8 -> 18.6; 4-seat home-mix 436 -> 295, 12.7 -> 14.1; at cap 15: 10+2 transcontinental 3,217 -> 2,129, 4-seat transcontinental 4,088 -> 630. Watcher-raised delay +46/+52 -> 0. Confidence given as judgement only (80%)
- **Verdict:** works
- **Raw data:** none named (#26, #28)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7430568424)

### 2026-12-04: How does today's helper delay ask behave on a long internet path, in the simulator?

- **Ran on:** Simulation (synthetic lines)
- **Result:** The ask measured only the modem leg, so the internet leg rode on the 3-frame margin; transcontinental case 3,217 stalls per player-hour (synthetic, not measured). Rudger's side confirmed the same reading from the helper code
- **Verdict:** works
- **Raw data:** none named (#26 draft, sim/scenarios.py)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7420890056) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7420947577)
