# Modem: how long a round trip takes

**Question:** How long does one modem leg take, and where does the time go?

**Verdict:** About 100-125 ms a leg, nearly all of it in the modems.

**Setup:** The time from the helper to the Saturn and back, through the DreamPi and both modems.

**Read this first:** Every number taken through a DreamPi before 2026-12-24 includes the tunnel's own queue (see [dreampi-tunnel-queue](dreampi-tunnel-queue.md)).

## Runs, newest first

### 2026-12-24: What does the delay budget look like from Rudger's recorded leg and simulation?

- **Ran on:** Rudger's own recorded Saturn-helper leg, simulation, emulator (Bomberman 2,300 runs)
- **Result:** Own recorded leg: median 116 ms, 95% 144, 99.5% 160; bytes about 8 ms, tunnel queues about 11-16 ms at 60 packets/s, helper little, leaves about 90 ms for modem pair and Saturn's side; recorded leg shows humps about 16 ms apart; simulated gain from queue fix: Per player 0 to 1.2 frames, Adaptive 0.8 to 1.6 (corrects the earlier guess of 1 to 2 frames); resting at the ask after 30 or 60 s saves about 4 ms at 60 runs/s but rougher (7.7 instead of 6.5 waits a minute); without the half field 9.6 instead of 6.5 waits a minute for 6 ms; Bomberman's step sends 0.2 ms after the pad read (median, line 2; 2,300 runs in emulator); two hooks by reading have a gap of about 14 ms: Legend of Oasis and Death Tank
- **Verdict:** works (partly simulation)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8032698328)

### 2026-12-24: What does Farkus's delay budget from two-Saturn logs say (35d060f2e, two members, Bomberman)?

- **Ran on:** 2 real Saturns, 2 DreamPis, helper logs
- **Result:** Chosen delay 10-12; median round trip 103-124 ms (about 7 fields), its 0.995 point 123-129 ms in calm battle (single waits 143-161); helper-to-helper and FIFO wait never the longest leg (0 of 22 lines naming one); Pi 2's median 10-18 ms higher hosting than as guest, Pi 3's not; of 115 ms only about 8 ms is bytes on the line, so about 95 ms is modem pair plus DreamPi side (MiSTer's 18-19 ms suggests this); hypothesis from reading tunnel program (Python 2 timed get may cost 0 or about 15 ms a hand-off) not measured; proposals only (1 ms bins, Fixed 9/10/11 comparison)
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8020329847)

### 2026-12-21: Round trip per modem leg versus a MiSTer

- **Ran on:** Real Saturns (12-18 two-Saturn session) vs MiSTer without a modem
- **Result:** Roughly 116 ms round trip per console in the 12-18 two-Saturn session against 16-22 ms on a MiSTer with no real modem; about three quarters of input delay sits in the modem legs. Rudger's recorded calls also trained at 14400, so 28800 has never been measured on the NetLink.
- **Verdict:** works
- **Raw data:** online/notes/results/2026-12-18-two-saturn/
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7931156761)

### 2026-12-10: What does a peer link test between two real Saturns show?

- **Ran on:** 2-3 real Saturns, link test, helpers linked
- **Result:** Default settings: own-leg round trip rose to 147-160 / 186-188 / 199-203 ms (from about 110 solo) because the down stream doubled to about 1,930-2,090 B/s, more than a 14,400 line carries (about 1,700 B/s). At rate 2 (every 4th frame): 81 / 98 / 130 ms, down about 490-520 B/s, 0 lost. 3-way test: own leg 80 / 112 / 130 ms, down about 740 B/s, peers lost 3 each.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: Calibrate the simulator from session 0FF11EF: legs, drift, up/down split

- **Ran on:** Simulation calibrated on 2 real Saturns' data
- **Result:** A modem leg RTT median 121.6 ms, p90 139, p99 149, max 198, 2.8 spikes/min of 40 ms or more, 0 lost of 32,400; B modem leg min 105.2, median 129.0, p90 144.7, p99 160.6, 4.2 spikes/min, 0 lost of 32,400; internet leg 595,300 echoes over 170 min median 21.2, p90 25.7, p99 38.2 ms, 7.5 spikes/min, loss about 0.007%, drift -1.22 ppm; both Saturns show about 1,890-1,950 ppm drift vs nominal 59.94 Hz (field rate about 59.825 Hz, so the 50 ppm check rejected it); up/down variation after removing drift A 10/38 up, 21/49 down, B 16/37 up, 16/46 down (median/p99 ms); absolute one-way not measurable
- **Verdict:** works
- **Raw data:** aether-sim cef14ed, 01a4b4f (sim/calib/0ff11ef.json)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7540025856) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7540669092) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7541206129)

### 2026-12-09: What are the round trips for the modem settings on our own NetLink (default, V.32bis answer, compression off, error correction off, both off)?

- **Ran on:** 1 real Saturn, NetLink, DreamPi, session S0FF11EF (also listed as 0FF11EF), 7,200-sample runs
- **Result:** Median round trip: default about 130 ms; V.32bis answer about 120 (now sent by the DreamPi by default); compression off alone about 122, 0 of 7,200 lost; error correction off 88-100, 0-3% lost; both off about 97. Rtt256 field is x256.
- **Verdict:** works
- **Raw data:** gist 8ad4f76f9eaff00b462e6d5c3f48c723 (B0FF-session-results.jsonl)
- **Source:** R11's private notes: modem setting measurements

### 2026-12-08: What were the line numbers of the first real two-system session (S92161FE END screen)?

- **Ran on:** 1 real Saturn, NetLink, DreamPi (B) vs Farkus's Beetle (A), public internet
- **Result:** Modem RTT median/p95: A line 124/166 ms, B line 112/165 ms; internet leg 15/31 ms (p99 1,592 ms, later shown to be a tool stall, not network); loss A 0.9%, B 12.7% (one lone redo, B's typical about 1.6% per line); throughput about 985 B/s each way; connect A 0.2 s, B 21.9 s; frame rate A 59.5, B 59.4, drift 24 ppm; 57 of 68 attempts ok on A. Rudger's side later: with EC off RTT fell to about 90-100 ms but with more loss
- **Verdict:** works
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521406943) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7522246314) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7530570613)
