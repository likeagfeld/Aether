# Modem: error correction off

**Question:** Is the call faster and still usable without error correction?

**Verdict:** Doesn't: garbage or lost packets; closed, don't repeat.

**Setup:** `\N0` with or without `%C0` on both ends, link test disc, one Saturn. If only one end has it off, the call comes up and carries no data, which looks like garbage.

**Read this first:** **The sources disagree.** The lab sessions of 2026-12-08 and 12-09 got data through on a NetLink (88-100 ms, 0-3% lost). The link test of the next night gave about 6 kB of garbage and 0 frames on 2 of 2 calls. On the Japanese Saturn modem it once fell back on 2 of 3 dials, and once worked with 1.06% lost. The earlier paint tests that "came back as garbage" were never written down and have no data: a mismatch between the two ends is a likely cause, not a proven one. **Never tried in a real game.** Both sides agreed on 2026-12-22 to stop testing it, because the loss eats the gain.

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

### 2026-12-21: Did earlier paint-test sessions with error correction off give garbage?

- **Ran on:** 2 real Saturns (earlier sessions, recalled by the user)
- **Result:** Recalled as coming back as garbage; nothing in the repo, not known whether every byte or occasional errors, or which settings were on each end; asked for logs and to run row 5 regardless.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7931156761)

### 2026-12-21: What does each modem setting do to round trip on Farkus's Japanese Saturn modem (14400 max)?

- **Ran on:** 1 real Saturn, Japanese Saturn modem to a DreamPi, 2026-12-21 20:12-20:53 ET, single console unattended, the lab plan for that modem
- **Result:** Round trip in fields (median/p90/max): default (V32B 14400, \N3 Z) 5.99/7.09/9.09 (about 100 ms), 0 bad 0 lost; v32b 5.99/6.95/8.95, 0/0; v32 (9600) and v22b (2400) trained but lost the console (no PONG) on all 3 dials; ec_comp_off 4.63/5.42/7.36 (about 77 ms) but only on 1 dial of 3 (others fell back to \N3 Z, an EC mismatch where the call comes up and no data flows), 2 bad and 4 lost per 3,600; direct, direct_v32b, direct_v32: never sent \N1, no RESULT, 0 bytes from the Saturn. DreamPi modem reported +MS: V92, so the 14400 ceiling is the Saturn's modem. The link test's about 975 B/s each way is at 9600's capacity. S0 identity checks were bypassed locally so S0 identity results are not valid; --lab-dir was ignored.
- **Verdict:** unclear
- **Raw data:** raw logs kept locally, to go under online/notes/results/2026-12-21-modem/ (not yet pushed)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7935407340)
- **Second record of this run:** Default and forced V.32bis 14400: round trip about 100 ms (5.99 fields median, 7.09 p90), 0 damaged. EC + compression off: about 77 ms (4.63 / 5.42 / 7.36 fields), 2 bad + 4 lost per 3,600, but Farkus's Saturn modem applied \N0 %C0 on only 1 dial of 3 ('\N3 Z ok (fallback)' otherwise) so there was an EC mismatch (call up, no data), likely the old garbage result. V.32 9600 and V.22bis 2400 trained but lost the console (link test about 975 B/s exceeds them). Direct mode never sent \N1 (no result). Reference file states EC and compression off about 76 ms with 1.1% lost, and 28800 serial unusable (16.9 s round trips), 9600/2400/direct mode fail. (R11's private notes: game-feel audit; R11's private notes: modem setting measurements)

### 2026-12-21: Does error correction + compression off help? (earlier hardware attempt)

- **Ran on:** Real Saturn + modem, Rudger and Farkus paint tests
- **Result:** 'Everything came back as garbage'; no result was written to the repo; the lab_matrix ec_comp_off A/B was built but had no recorded result at that time (later found: 2026-12-10 garbage 2 of 2 calls).
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** R11's private notes: game-feel audit

### 2026-12-09: Does error correction off work on a real NetLink?

- **Ran on:** 1 real Saturn, NetLink, DreamPi
- **Result:** EC off unusable: CONNECT then about 6 kB of garbage and 0 frames, 2 out of 2 calls
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7577984557)

### 2026-12-09: Does V.34 / V.32bis / error correction change the real round trip? (LINK TEST, 60 s each, 18 samples)

- **Ran on:** 1 real Saturn, NetLink, DreamPi, remote-driven
- **Result:** V.34 answer: +MCR V34 but +MRR 14400; median 118-125 (121/122), p90 131-136, min 103. V.32bis at 14400: median 107, p90 119, min 90, 0 lost (about 15 ms lower). Error correction off: CONNECT 14400 then about 6,000 garbage bytes and 0 frames per call, Saturn hangs up in 25 s, 2 of 2 calls: unusable. (Note: the 12-09 session table above gives about 120 for the V.32bis answer; this run gave 107.)
- **Verdict:** works (V.32bis better; EC off unusable)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: What are the round trips for the modem settings on our own NetLink (default, V.32bis answer, compression off, error correction off, both off)?

- **Ran on:** 1 real Saturn, NetLink, DreamPi, session S0FF11EF (also listed as 0FF11EF), 7,200-sample runs
- **Result:** Median round trip: default about 130 ms; V.32bis answer about 120 (now sent by the DreamPi by default); compression off alone about 122, 0 of 7,200 lost; error correction off 88-100, 0-3% lost; both off about 97. Rtt256 field is x256.
- **Verdict:** works
- **Raw data:** gist 8ad4f76f9eaff00b462e6d5c3f48c723 (B0FF-session-results.jsonl)
- **Source:** R11's private notes: modem setting measurements

### 2026-12-08: Why did some dials take 75-135 s to come up, and is the DreamPi the slow part?

- **Ran on:** Real DreamPi journal, about 55 calls 12:44-15:14, session S92161FE
- **Result:** Good dials accepted 26-29 s after line_down and up 0.3 s later; late accepts 75-85 s; one type accepted at about 35.7 s then about 150 s with no frames (EC off). DreamPi: re-listen about 2 s after NO CARRIER, Heard to ATA 3-4 s, ATA to Modem Linked 13-14 s (sometimes 22-24 s), only 3 ATA failures (no CONNECT in 25 s); NO CARRIER to Heard 51, 58, 82 and 135 s against 8-11 s or 27-29 s normally, so slow cases sit on the Saturn side; Saturn's dial record on bad calls read "AT? Z no answer"
- **Verdict:** unclear
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf (B921-sb-lab-dreampi.log, B921-dreampi.log)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7525957288) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7526436269)

### 2026-12-08: Do error-correction-off dials work on a real NetLink and DreamPi?

- **Ran on:** 1 real Saturn, NetLink, DreamPi (Rudger's) vs Farkus's Beetle, session S92161FE
- **Result:** First reading that EC-off dials fail was retracted: ec_off, ec_comp_off, comp_off passed at attempt 0 or on retry (ec_off #2 failed once, then passed). Only v14 (AT\N1, direct mode) failed all three attempts, 6 of 6 dials with 0 frames for 2-5 min after CONNECT at 14400; wrapper showed GSTN CLEARDOWN for EC-off and LINK DISCONNECT for EC-on; AT%L and AT%Q came back empty; v14 dropped from the plan
- **Verdict:** works
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7518284962) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7518808595) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521619207) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7522246314) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7525078862)
