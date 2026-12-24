# Helper: updating and restarting on a DreamPi

**Question:** Does the service update, restart and check for calls without cutting one?

**Verdict:** Works in containers; not with a call up on a DreamPi.

**Setup:** Containers with a real systemd, two idle DreamPis.

## Runs, newest first

### 2026-12-23: Does the DreamPi call-check and its restart logic work under a real systemd?

- **Ran on:** Debian 10 container with real systemd 241 and a stand-in dreampi.py; Python 3.7
- **Result:** Test_service 114 run (2 skipped, 0 failed), later 120 run (3 skipped, 0 failed) with test_call_checks 28 cases for all three checks, all agree; 21 mutations of the checks caught. Cases: install in a call, timer in the call, timer after it, a route lost and put back by the watch, a stopped DreamPi. Extra start after a failed restart: started on the next check; failed twice and left alone; stopped by hand and left alone; held by the test kit then started. Found: the 15-minute updater replaces only sbhelper.py, so aether_service.py changes reach no existing install by themselves. Not run on a DreamPi.
- **Verdict:** works
- **Raw data:** branch claude/call-check ed78c4d, 8203213
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7991458638) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7992709908)

### 2026-12-23: Does the DreamPi call check (ss -Hunp) see a Saturn-to-Saturn call, and can the fix be trusted?

- **Ran on:** Debian 10 container with its own ss, Python 3.7.3; plus two idle real DreamPis (read-only as root)
- **Result:** Original check misses netlink.py's socket (bound, never connected; ss prints it only with -a): three more scripts had the same hole. Stand-in ss was wrong so nobody noticed. test_service 104 run (2 skipped, 0 failed), test_sbtest 55 OK, 19 of 19 mutations caught. On two idle real DreamPis: DreamPi's log ends with \<LISTENING> on both, and ss -Hunap shows no UDP socket of that process on either, so both read idle. Not run: the whole check on a DreamPi with a call up.
- **Verdict:** works
- **Raw data:** branch claude/call-check be65a56b
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990523282)

### 2026-12-23: Is the latency-evening test safe to run (its stand-in killed processes)?

- **Ran on:** Linux container, Python 3.7 and 2.7
- **Result:** At c9261487 a stand-in in test_dreampi_lab.py killed its own process group (could kill other programs on a normal machine); 54f7e3c3 never had the test. Fixed at f678701b (kills only own children, one pid at a time); checked with an unrelated program running. Harmless failure in about one run in four ('does not descend from the script under test'); gone at 68455c30 (20 of 20 runs). Other tests on 3.7: test_play_modem 37, test_lab_ec 19, test_sbtest 51, test_dreampi_answer 17, test_lab_mode 173, test_dreampi_testkit 19; wrapper part passes on 2.7.
- **Verdict:** works
- **Raw data:** branch claude/latency-evening f678701b, 68455c30
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7987178340) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7987671683) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7988316413)

### 2026-12-23: Is the lab script's DreamPi-restore design safe after the review fixes?

- **Ran on:** Stand-ins for systemd, Python 3.9 (not a real systemd, not a DreamPi)
- **Result:** Passes own tests with stand-ins; full helper suite 1031 OK before the last commit. Not run under a real systemd nor on a DreamPi; the real-systemd run waits until about January 4. Found on the way: sbtest.sh uses ss -Hunp, which does not list the UDP socket of a Saturn-to-Saturn call, so it can cut one. Emulator logs: host and guest delay agree within about 1% overall (302 and 298 ms), first 30 s differ by about 14%.
- **Verdict:** unclear
- **Raw data:** branch claude/latency-evening c92614874
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7985727655)

### 2026-12-23: Is the latency-evening lab script safe and right for a DreamPi (review by container run)?

- **Ran on:** Container laid out like a DreamPi, Python 3.7 and 3.12, fake modem
- **Result:** Passes: tree hash unchanged after off; a Dreamcast call got 0 extra commands; test_play_modem 18, test_dreampi_lab 24, test_lab_ec 17, test_dreampi_answer 17, test_delaylog 12; 17 of 18 mutations caught. Failures: interrupting play_modem.sh default leaves DreamPi down and off says exit 0; call_up sees only pppd and TCP 20011, so a call on another code was cut; the line 'ec lapm comp none' cannot print for this modem (CONNECT 14400/V32/LAPM/NONE/14400 reads comp unknown, seen 4 times in the helper journal); wrapper dying at start prints exit 0 with warning after 185 s; delaylog.py on a non-host log shows 372 ms / 6.0 runs where the host log (right) shows 260 ms / 4.2 runs; in the 12-22 Burning Rangers run the other helper's own 10 s lines say 257 ms / 4.20. Not run on hardware; full test_lab_mode in container gave no result in 15 min.
- **Verdict:** doesn't
- **Raw data:** branch claude/latency-evening 54f7e3c31
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7981286275)

### 2026-12-22: Does the helper always stop within 5 s of SIGTERM (test_e2e six-player lobby test)?

- **Ran on:** Host test suite, Linux container and Mac
- **Result:** Full suite 49 of 51 files passed; test_e2e test_six_players_one_lobby_off_and_the_hub_leaving once saw the first helper not exit 5 s after SIGTERM; same test passed 3 of 3 on each version (0.2-0.4 s), about 90 random-moment stops of a lone helper slowest 0.57 s, rerun all 31 tests passed slowest 0.32 s; the same test also errored once on another branch. Cause not found; candidate: SIGTERM landing in a weakref callback or __del__ is swallowed (confirmed in a small script on a Mac, not seen in the helper). test_lab_mode CPU-time test fails 1 run in 5 on a loaded PC (111 ms against 60).
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7958068043) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7958161381)

### 2026-12-22: Do the silence-logging helper (36f0979) and a self-update start on a real DreamPi?

- **Ran on:** 1 real DreamPi, no Saturn on it
- **Result:** Updated itself at 14:30:04 UTC and was back up in about 4 s with no errors. Covers start-up only; silence lines unseen on hardware.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7954752902)
