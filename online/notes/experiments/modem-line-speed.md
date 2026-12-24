# Modem: line speed and kind of line

**Question:** Is V.32bis better than V.34, and is 28800, 9600, 2400 or direct mode worth it?

**Verdict:** V.32bis answer helps a little and is on; all others closed.

**Setup:** The DreamPi's answer command chooses the line (`AT+MS=V32B` and others); direct mode is `\N1`. Link test disc, one Saturn.

**Read this first:** **The sources disagree:** the V.32bis answer gave about 120 ms in the lab session and 107 ms in the link test of the same night. On 2026-12-21 we wrote that 28800 had never been measured on our NetLink; that was wrong and corrected on 2026-12-23.

## Runs, newest first

### 2026-12-23: Is 28800 worth using, and does error correction off work? (corrects the 12-21 claim that neither had been measured)

- **Ran on:** Earlier switchboard #20 results, 2 real Saturns, NetLink
- **Result:** 28800 gave 84 ms, the same as a 14400 line at the same serial speed, so nothing to gain. Error correction off gave garbage on 2 of 2 calls; with the 1.1% loss as well, error correction off, 28800, 9600, 2400 and direct mode are dropped; no more tests of those.
- **Verdict:** doesn't
- **Raw data:** switchboard issue 20 (12-10)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7979151058)

### 2026-12-22: Modem run 2: what do the Japanese Saturn modem settings do to line round trip and loss?

- **Ran on:** 1 real Saturn, Japanese Saturn modem to a DreamPi, Diagnostics Tool, the lab plan for that modem, session S5F4F40E
- **Result:** Line RTT median/p90/p99 ms: default 99.8/115.3/134.1 (lapm, v42bis, 0 loss); v32b 99.8/115.9/130.7; default again 99.9/117.8/133.5; ec_comp_off 75.9/89.5/104.7 but loss 1.06%, 38 lost, 2 damaged at the Saturn, 0 resent (CONNECT 57600/V32B/NONE/14400). v32 (9600) pings about 313 ms and v22b (2400) about 328 ms with spikes 640, no line row. Direct rows (CONNECT 14400/9600, no LAPM) connect but the Diagnostics Tool hangs up within 1 s and redials every time. EC off saves about 24 ms but loses packets even on a short local cable; not proposed as default. Overruns 0 and framing 0 on the Saturn.
- **Verdict:** unclear
- **Raw data:** \~/modemlab/results-20261222.tgz on Farkus's DreamPi
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7951008254)

### 2026-12-22: Which modem settings are closed for further testing?

- **Ran on:** Simulation (LoopSim + recorded modem timings edge_a_leg.json) and hardware numbers above
- **Result:** Released delay code on recorded real-Saturn timings settles at 209 ms at 60 steps/s (hardware 200-217): about one frame above the least the line can carry (12 frames holds, 10 marginal, 8 fails). Margin 50 -> 17 ms saves 17 ms and about triples the waits. Closed: 28800 line speed, 9600, 2400, direct mode, EC off, smaller margin. Still open: compression off alone in a real game, faster serial on NetLinks only.
- **Verdict:** works
- **Raw data:** helper/tests/edge_a_leg.json (Aether repo)
- **Source:** R11's private notes: modem setting measurements

### 2026-12-21: What does each modem setting do to round trip on Farkus's Japanese Saturn modem (14400 max)?

- **Ran on:** 1 real Saturn, Japanese Saturn modem to a DreamPi, 2026-12-21 20:12-20:53 ET, single console unattended, the lab plan for that modem
- **Result:** Round trip in fields (median/p90/max): default (V32B 14400, \N3 Z) 5.99/7.09/9.09 (about 100 ms), 0 bad 0 lost; v32b 5.99/6.95/8.95, 0/0; v32 (9600) and v22b (2400) trained but lost the console (no PONG) on all 3 dials; ec_comp_off 4.63/5.42/7.36 (about 77 ms) but only on 1 dial of 3 (others fell back to \N3 Z, an EC mismatch where the call comes up and no data flows), 2 bad and 4 lost per 3,600; direct, direct_v32b, direct_v32: never sent \N1, no RESULT, 0 bytes from the Saturn. DreamPi modem reported +MS: V92, so the 14400 ceiling is the Saturn's modem. The link test's about 975 B/s each way is at 9600's capacity. S0 identity checks were bypassed locally so S0 identity results are not valid; --lab-dir was ignored.
- **Verdict:** unclear
- **Raw data:** raw logs kept locally, to go under online/notes/results/2026-12-21-modem/ (not yet pushed)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7935407340)

### 2026-12-10: What does a peer link test between two real Saturns show?

- **Ran on:** 2-3 real Saturns, link test, helpers linked
- **Result:** Default settings: own-leg round trip rose to 147-160 / 186-188 / 199-203 ms (from about 110 solo) because the down stream doubled to about 1,930-2,090 B/s, more than a 14,400 line carries (about 1,700 B/s). At rate 2 (every 4th frame): 81 / 98 / 130 ms, down about 490-520 B/s, 0 lost. 3-way test: own leg 80 / 112 / 130 ms, down about 740 B/s, peers lost 3 each.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: Does V32B answer (AT+MS=V32B) lower RTT?

- **Ran on:** 1 real Saturn + DreamPi, Mac Beetle
- **Result:** Helps div-8 callers 121 to about 107 ms, costs fast-serial callers nothing (84 ms either way); live on Rudger's DreamPi, Python 2 and 3 tested
- **Verdict:** works
- **Raw data:** switchboard PR 44 branch claude/v32b-answer
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7577984557)

### 2026-12-09: Does 28800 work on a real NetLink, and does the serial speed or the line speed matter?

- **Ran on:** 1 real Saturn, NetLink, SBLINKF test disc, DreamPi with V.32bis forcing off
- **Result:** SBLINKF with Serial 38400 + V.34 28800: CONNECT 28800 on both sides, link-test round trip median 84 ms, p90 about 98, 0 lost over about 60 s (vs V.34@14400 121 and V.32bis@14400 107). Serial-speed matrix (40/36 samples each): serial 28800 or faster with V.34 28800: median 84, p90 85-86; serial 28800 on a V.32bis 14400 line: median 84, p90 86-90; serial 14400 on V.32bis: median about 95-102, p90 about 118, min about 81. Conclusion: the Saturn's serial speed is the lever; the line rate does not matter at fast serial. The 14400 cap was the Saturn UART divisor, not the NetLink. NetLink accepts +MS=10 from the Saturn side.
- **Verdict:** works
- **Raw data:** none named; reference lists SBLINKF 2026-12-10 (#20 comment 06:56Z)
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: Does V.34 / V.32bis / error correction change the real round trip? (LINK TEST, 60 s each, 18 samples)

- **Ran on:** 1 real Saturn, NetLink, DreamPi, remote-driven
- **Result:** V.34 answer: +MCR V34 but +MRR 14400; median 118-125 (121/122), p90 131-136, min 103. V.32bis at 14400: median 107, p90 119, min 90, 0 lost (about 15 ms lower). Error correction off: CONNECT 14400 then about 6,000 garbage bytes and 0 frames per call, Saturn hangs up in 25 s, 2 of 2 calls: unusable. (Note: the 12-09 session table above gives about 120 for the V.32bis answer; this run gave 107.)
- **Verdict:** works (V.32bis better; EC off unusable)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-08: Do error-correction-off dials work on a real NetLink and DreamPi?

- **Ran on:** 1 real Saturn, NetLink, DreamPi (Rudger's) vs Farkus's Beetle, session S92161FE
- **Result:** First reading that EC-off dials fail was retracted: ec_off, ec_comp_off, comp_off passed at attempt 0 or on retry (ec_off #2 failed once, then passed). Only v14 (AT\N1, direct mode) failed all three attempts, 6 of 6 dials with 0 frames for 2-5 min after CONNECT at 14400; wrapper showed GSTN CLEARDOWN for EC-off and LINK DISCONNECT for EC-on; AT%L and AT%Q came back empty; v14 dropped from the plan
- **Verdict:** works
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7518284962) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7518808595) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521619207) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7522246314) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7525078862)
