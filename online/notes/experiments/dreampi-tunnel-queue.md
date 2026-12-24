# DreamPi: the tunnel's queue

**Question:** How much does the DreamPi's own tunnel program add to a round trip?

**Verdict:** 11-33 ms on Python 2.7 on a PC; never measured on a DreamPi.

**Setup:** The tunnel's queue code under Python 2.7 (what a DreamPi runs) and Python 3, with a made-up serial port.

**Read this first:** The fix exists (`claude/dreampi-queue`). **The one-DreamPi test has steps written and was not run.**

## Runs, newest first

### 2026-12-24: What does the delay budget look like from Rudger's recorded leg and simulation?

- **Ran on:** Rudger's own recorded Saturn-helper leg, simulation, emulator (Bomberman 2,300 runs)
- **Result:** Own recorded leg: median 116 ms, 95% 144, 99.5% 160; bytes about 8 ms, tunnel queues about 11-16 ms at 60 packets/s, helper little, leaves about 90 ms for modem pair and Saturn's side; recorded leg shows humps about 16 ms apart; simulated gain from queue fix: Per player 0 to 1.2 frames, Adaptive 0.8 to 1.6 (corrects the earlier guess of 1 to 2 frames); resting at the ask after 30 or 60 s saves about 4 ms at 60 runs/s but rougher (7.7 instead of 6.5 waits a minute); without the half field 9.6 instead of 6.5 waits a minute for 6 ms; Bomberman's step sends 0.2 ms after the pad read (median, line 2; 2,300 runs in emulator); two hooks by reading have a gap of about 14 ms: Legend of Oasis and Death Tank
- **Verdict:** works (partly simulation)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8032698328)

### 2026-12-24: How much does the public tunnel's queue add to every round trip on a DreamPi (Python 2.7)?

- **Ran on:** PC/Mac running the tunnel program's own queue code under Python 2.7 (not a DreamPi)
- **Result:** First run, today vs queue that wakes at once, median / worst 0.5%: 60 packets/s 11 / 30 ms vs 0.3 / 1 ms; 30/s 20 / 45 vs 0.5 / 1; 20/s 33 / 76 vs 0.4 / 1; second run (netlink.py's own server, median / 99.5%): 60/s 11 / 33 ms vs 0.4 / 1.6; 30/s 21 / 46 vs 0.5 / 1.1; 20/s 31 / 81 vs 0.6 / 2.7; estimate 1 to 2 frames less at 60/s, Python 3 does not have the fault; not run on a DreamPi
- **Verdict:** works (measured off-DreamPi)
- **Raw data:** claude/dreampi-queue 9f9e9e023 (dreampi_answer.py sha256 16838d8421ee26641c9bbc107495b0f5f78e6b3c9439a15cae41c9b60f1ffa6a)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8030569734) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8031326682)
- **Second record of this run:** Round trip wait median / 90% / 99.5%: Python 2.7 60 packets/s 10.9 / 18.6 / 30.1 (later runs 10.8-11.0 / 28-35), 30/s 20.0 / 32.1 / 45.3, 20/s 32.6 / 63.1 / 76.2; Python 3.7 0.3-0.5 / under 1.2 at all rates; 2.7 with a plain get() 0.3 / 0.5 / 0.8. Our wrapper under 2.7: 0.4-0.6 ms median, 1.0-2.7 (99.5%); netlink.py's own fix 0.3-0.5 median. 60 calls with threads 1 and files 5; idle call 0.40% of a processor (0.00% with the fix). Test of the fix on one DreamPi (SB_TUNNEL_QUEUE mode 1 vs slow) has steps written but was not run. Effect: the recorded leg S0FF11EF estimated 116 -> 100 ms median, 160 -> 131 at 99.5%. (\~/Projects/scratchpad/aether-delay-evidence/2026-12-24-tunnel-queue/RESULT.txt; R11's private notes: modem setting measurements)
