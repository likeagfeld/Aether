# Helper: load on small processors

**Question:** Is a DreamPi or a MiSTer fast enough to host?

**Verdict:** A Pi 2 is near its limit with four. In simulation single long pauses cause the waits, not the load. The lighter helper was only measured on a MiSTer.

**Setup:** Processor share of one core in a real battle.

## Runs, newest first

### 2026-12-25: What makes the hosting helper so busy on a Pi 2, and does it cause the waits in play?

- **Ran on:** A Mac only: one real hosting helper (d1e8b425a) with three more and four scripted Saturns on loopback at about 45 runs a second, Python 3.14 and 3.9; plus simulation. No Pi. No sourced Mac-to-Pi 2 factor, so shares only
- **Result:** The cost is spread: some 4 passes of the loop per run, none dominant. Per player / Adaptive, share of the host's work: the game step 42% / 37%, reading datagrams 18% / 21%, the modem side 12% / 10%, sending datagrams 5% / 6% (partly inside the step), logging under 0.5%; the page read 4 times a second adds 6% / 10% more instructions. Longest regular pass: Per player's once-a-second budget, 6 to 7 times a normal pass; a page read 3 to 5 times. Simulated, four members, after the first minute, passes as slow as on the Pi 2: twice as fast helper 3.6 -> 0.5 pictures lost a minute in Per player and 1.0 -> 0.9 in Adaptive (the model has fewer long turns then, too); but with the same slow passes and no long turns 0.1 in both. The rate and length of the long turns are assumed (262 over 50 ms in the evening; those of 10 to 50 ms unknown). A budget three times as cheap or no page read: 5.1 -> 4.7 and 5.8 -> 5.1 pictures, within the scatter of 2 seeds
- **Verdict:** unclear (single long turns cause the waits in simulation, not the load; what they were on the Pi is not known. The state file's save every 30 s fits, but an earlier look at 11 games found no 30 s rhythm, see below)
- **Raw data:** real.py, twice.txt, pauses.txt, hostcpu.py, prof-edge.out, prof-adaptive.out
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8047492219) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8052056066)

### 2026-12-24: Does the helper-live-status reporter cost the helper or the game anything?

- **Ran on:** Host test loops (Python 3.7, 3.9, 3.14) on a fast Mac and Farkus's runners
- **Result:** LIVE_STATUS False gives the same 1,353 datagrams as the base helper, no thread, no call; loop costs 0.16 microseconds a pass and 3 microseconds for the once-a-second look; one report with TLS handshake never held the test loop up measurably; 300 reports triggered no full garbage collection; first report's ssl.create_default_context() about 17 ms here (far more on a Pi 2 surely, not measured); failures tried (untrusted certificate, unknown name, closed port, no route): one dropped report each, at most 4 s, in the thread only; stop waits at most 0.5 s; Farkus: 60 reports an hour in idle lobby, 49 in 45 minute evening with two games, 39 mutations caught; real Pi and old DreamPi image certificates not measured
- **Verdict:** works
- **Raw data:** claude/helper-live-status ca0bbbcd4
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8035758368) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8036070730)

### 2026-12-24: Is the new helper head 1ed3445a5 slower per pass on Python 3.7 (red test test_s5_trace_loading_never_blocks_a_loop_pass)?

- **Ran on:** One PC python:3.7 (Rudger's side) and Farkus's runner, 4 rounds per tree in the 593-test process
- **Result:** Rudger's: longest pass 9 rounds alone 21 ms on 92fe62a71 and 21-22 ms on 1ed3445a5 (limit 60 ms); after test_lab_mode and test_edge_pass 21, 32 vs 26, 22; CPU of about 3,480 passes outside loading per run (3 runs) 379-425 ms vs 339-372 ms; Farkus's runner had read 75 and 61 ms; Farkus's cause: one full (generation 2) garbage collection from loading 8 traces (about 350,000 objects) lands in a trace-loading pass: 62.5 and 61.0 ms of which 56.7 and 55.2 ms the collection on 1ed3445a5, 42.4 ms collection and pass 46.0 ms on 92fe62a71; collector off for that test: longest pass 20.9 to 21.5 ms on both, 4 of 4 rounds green; alone in fresh process 21 to 25 ms, 24 of 24 green; Per player byte for byte equal to 92fe62a71 in 13 of 13 games, mixed rooms same frames in 44 of 44 Adaptive and 13 of 13 Per player games; 27 new mutations caught
- **Verdict:** works (head not slower; lab-only test artefact)
- **Raw data:** claude/helper-rc3-adaptive 1ed3445a5 (release file md5 5e66d6a8acf5d23f7736701d03cab36d, 830,634 bytes)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8033700910) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8035573013)

### 2026-12-24: Can the state file's fsync (every 30 s) stall a game on a slow SD card?

- **Ran on:** Code reading plus Farkus's DreamPi disk counters (nothing reproduced)
- **Result:** DreamPi disk counters 42 ms per write request on average over 60 days; no 30 s rhythm found in the waits or status lines of 11 of its games (logs say little); a POLL has two tries of about 1 s, menu calls line lost after three unanswered, about 7 s; in a game a write longer than the spare delay (often 50-100 ms) makes every console wait; asked Farkus to look in today's DreamPi logs for "long turns" about every 30 s
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8032672157)

### 2026-12-24: Can a slow SD card holding the helper's POLL loop matter in a call?

- **Ran on:** One runner, release helper on Python 3.7 (unconfirmed)
- **Result:** Once a POLL stayed unanswered 3 s or more, twice in 33 s; not reproduced in 240 looped runs; fsync measured at most 0.44 s on a busy runner disk; candidate cause: loop writes state file with os.fsync when a link is made
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8032443398)

### 2026-12-24: Is Adaptive's host lighter with the helper-rc3-adaptive changes?

- **Ran on:** MiSTer as Adaptive host, each player stopped 50-160 ms on 0.4% of runs; plus simulation
- **Result:** 4 seats before / now: frames/s 57.7 / 57.8, delay 10 / 8, longest step 217 ms / 87 ms; 2 seats frames/s 58.4 / 58.4 (two runs), times delay lowered in a run 12 / 3 and 2; simulation: 1 to 7 lowerings instead of 21 to 24 at 0.5 to 0.9 frames more on average; 35 whole simulated games identical; tests 1,731 run, OK, 3 skipped; 22 of 137 mutations done, all caught; not run on a Saturn, DreamPi, or Per player with 4 or 6 seats and a leave on the MiSTer
- **Verdict:** works (MiSTer and simulation)
- **Raw data:** claude/helper-rc3-adaptive 1ed3445a5, sbhelper.py md5 7241e8a3661c8b7a2de0fccfa14238fc
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8031065388)

### 2026-12-24: Does the lighter per-player-delay head reduce the helper's CPU load on a MiSTer?

- **Ran on:** MiSTer, 800 MHz ARM, Per player, one run each
- **Result:** 4 seats host longest step 533 ms before, 63 ms now (once 98); round trip to its own Saturn median 154-168 ms before, 18-19 ms now; its own delay 20 before, 6 now; 6 seats guest frames/s 21-36 before, 56.7 now; MiSTer as host with 4 seats still 95% busy, 2 seats 72-74%; Adaptive host path (Pi 2 at 99%) not in this; jump to 20 at the start: 0 of 288 simulated games reach 16; 70,273 path comparisons equal; tests 1,390 all pass on Python 3.7
- **Verdict:** works
- **Raw data:** claude/per-player-delay f9fd00695, sbhelper.py md5 ca41123bd3494a9fb1610d36eece49f5
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8019256002)

### 2026-12-24: Is the helper too slow on a small processor in four-member Per player games?

- **Ran on:** MiSTer, four seats in Per player, three scripted
- **Result:** Helper 99% busy for the whole game, single steps of 200 to 400 ms; with two seats a small share; cause: full step calculation repeated for every packet; once-a-second delay calculation 74 to 350 ms; fix being built; DreamPi not measured; four-member games without the MiSTer also had waits
- **Verdict:** doesn't (helper too slow on MiSTer)
- **Raw data:** claude/per-player-delay (fix planned)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8014568643)

### 2026-12-23: Were Farkus's two DreamPis throttled during the CPU table?

- **Ran on:** 2 DreamPis read idle in lobby with vcgencmd get_throttled
- **Result:** 0x0 on both; Pi 2 900 MHz of 900, 42 C; Pi 3 1,200 of 1,200, 46 C; no under-voltage line in dmesg; so the Pi 2 at a full core was at full clock
- **Verdict:** works (not throttled)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8018152797)

### 2026-12-23: How busy is the helper's CPU on the two DreamPis in a two-member Saturn Bomberman battle?

- **Ran on:** 2 real Saturns, 2 DreamPis (Raspberry Pi 2 Model B host, Pi 3 Model B guest), 35d060f2e, sampler every 5 s, 24 to 28 samples a game, one round
- **Result:** Share of ONE core, median/max: Pi 2 host Per player 95%/102%, Pi 2 host Adaptive 99%/104%, Pi 2 guest Adaptive 71%/73%, Pi 3 guest Per player 49%/51%, Pi 3 guest Adaptive 43%/45%, Pi 3 host Adaptive 80%/92%; in lobby 18% (Pi 2) and 6% (Pi 3); whole machine 24 to 31% busy (four cores); sampler's own cost not measured; every game that night was hosted on the Pi 2
- **Verdict:** doesn't (Pi 2 host at a full core)
- **Raw data:** table in Farkus's comment; no file named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016438092) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016534975)

### 2026-12-23: How much of one core does the helper use on small processors?

- **Ran on:** Pi 2, Pi 3, MiSTer; Bomberman battles with build 35d060f2e
- **Result:** Pi 2 host with only two members 95% (Per player), 99% (Adaptive); Pi 2 guest 71%; Pi 3 host 80%, guest 43-49%; MiSTer 87-89% with 2 seats, 98% with 4, 100% with 6 (21-36 fps for everyone). Causes: the step runs for every packet as well as every loop pass; the delay calculation takes 74-350 ms each second; a costly Adaptive host path.
- **Verdict:** doesn't (too slow on Pi 2 and MiSTer)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan

### 2026-12-13: Cost and log-flood behaviour of the final helper-hardening branch

- **Ran on:** Python helper on PC, py3.10 and py3.7
- **Result:** Rudger's benchmark main 4629/4570 ns vs branch 4652/4600 ns (within noise); Farkus's side established path min ns per packet 6350/6297 to 6414/6299 (3.10), 8504/8852 to 8601/8747 (3.7), later 6439/6387 to 6385/6467 and 8590/8546 to 8606/8603; test_lockstep 182.4/182.7 to 182.9 s and 161.5 to 157.5 s, later 157.8 to 157.2 s; new-IP junk into a full strike table cost 259 us (3.10) and 282 us (3.7) before, 3.3 us and 3.9 us after; Rudger's side: 500 rotating-port first-contacts gave 500 log lines, after fix 500 ports from one IP give 1 line and 500 IPs give 24 lines plus 476 more; suite 688 to 697 OK, guard prove_fail 20/20
- **Verdict:** works
- **Raw data:** branch helper-hardening b092c1f
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7670531130) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7672279205) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7672986381)

### 2026-12-12: Does the second hardening round (IP-keyed strikes, LAN candidate cap) cost anything on the established path?

- **Ran on:** Python helper on PC, py3.10 and py3.7
- **Result:** Established path min ns per packet 6366/6482/6566 before vs 6493/6374/6575 after (3.10); 8590/8550 vs 8475/8613 (3.7); test_lockstep 158.4/158.0 s vs 157.9/158.0 s; suite 679 to 684 OK; repeats the 12-12 numbers with more changes
- **Verdict:** works
- **Raw data:** branch helper-hardening b0e912a
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7663035574)

### 2026-12-12: Does the helper hardening (strikes, first-contact cap) cost anything on the established link path?

- **Ran on:** Python helper on PC, py3.10 and py3.7 (Docker)
- **Result:** Established-path handler min ns per packet: 6605/6491/6706 before vs 6628/6459/6580 after (3.10); 8967/8790 vs 8968/8791 (3.7); test_lockstep 182.8/184.5 s before vs 183.9/183.5 s after; seeded fuzz of 4,000 mutated HELLO/first-contact/INTRO datagrams found no crash; suite 652 to 668 OK; sandbox drop-in tested on Rudger's Saturn ran normally with NoNewPrivs 1 and no journal errors
- **Verdict:** works
- **Raw data:** branch helper-hardening b2a168f 25d14ba
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7659657638) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7645837199)

### 2026-12-08: Where did the internet leg's multi-second maxima come from?

- **Ran on:** Real helper on the DreamPi, session S92161FE
- **Result:** One-way maxima grew from about 1 s to 2-7 s from about 2,760 s into the session while p50/p90 stayed 16/31 ms; cause: every 15 s the DreamPi helper re-sorted every modem sample in its main loop, stall 0.8 s at 12:58, 1.5 s at 13:34, 2.7-3.4 s at 15:00; so the spikes were the tool, not the network
- **Verdict:** works
- **Raw data:** none named (fix 5e0d263)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521406943) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7522246314)

### 2026-12-04: How much CPU does the helper burn while the link test is idle, before and after the fix?

- **Ran on:** Windows, Docker, half-CPU Pi stand-in, lab mode
- **Result:** Idle link-test helper CPU 0.904 -> 0.006 CPU-s/s on Windows, 0.874 -> 0.000 in Docker; Pi stand-in 0.437 -> 0.001 and worst echo 38.9 -> 0.71 ms; lab mode 1.0 -> 0.001, 0.023 in an S1 LINE; lockstep-game CPU and latency not measured
- **Verdict:** works
- **Raw data:** none named (#33)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7429912492) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7430568424)
