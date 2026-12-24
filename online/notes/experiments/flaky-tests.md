# Tools: tests that fail now and then

**Question:** Which test failures are the test's own fault?

**Verdict:** Several found and fixed; some never reproduced.

**Setup:** The helper's and menu's tests, repeated under load.

## Runs, newest first

### 2026-12-23: Does the test_peer_bounds game-list test failure mean a peer misses a game list?

- **Ran on:** Helper tests with variations at 9f1a2117
- **Result:** Test is out of date: made-up player had no game list; with a list 50 questions in a burst get one answer and a later one the next; empty list still answered; list arriving late or lost and returning is read 1.0 s later; with limit removed the test fails (50 answers)
- **Verdict:** works
- **Raw data:** claude/lobby-people 8c19274
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7999970847) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8000199927)

### 2026-12-23: Do the lobby-people-discs panel tests and mutations pass on Linux and Mac?

- **Ran on:** Host tests, gcc 14 and Mac
- **Result:** After adding -D_POSIX_C_SOURCE=200809L: test_panel 1094, test_sbc_room 14, test_main_hello 10, test_card 132; 216 panel mutations all caught (the earlier non-compiling one now builds). Found: panel prove_fail.py could count a non-building mutant as caught when an earlier test had passed; fixed. No disc code changed (the three bins byte for byte the same).
- **Verdict:** works
- **Raw data:** branch claude/lobby-people-discs 89cb2b0c5
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7985434190)

### 2026-12-23: Which test file catches the mutations (ordering of the full mutation run)?

- **Ran on:** Host tests, Windows PC under load, sample of 31 of 170 mutations (picked, not random)
- **Result:** 23 caught by test_sbhelper or test_lobby, 5 by test_links, 1 by test_rooms, 0 by test_lockstep, 2 passed all six quick files; no mutation found that only test_rooms catches. One pass of test_lockstep 277-381 s, test_e2e 436-465 s on that PC. PROVE_STATIC 823 of 823 on branch, 937 of 937 on a trial merge. Full run planned in three parts (624 quick, 143 ls, 170 helper), about 8.5 h; not yet run.
- **Verdict:** unclear
- **Raw data:** branch claude/prove-fail-upkeep (0bf634ba6)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7972963038)

### 2026-12-22: Do the same two failing helper tests pass on Linux?

- **Ran on:** Helper tests on Linux, Python 3.12 and 3.7
- **Result:** Candidate and plain AO give the same: sbtest 51, dreampi_testkit 19 (2 skipped, they need a DreamPi's real netlink.py), so the Mac failures (37 + 1) are not in the code as Linux runs it; cause on the Mac not found. Full table on final head (3.12): 51 files, 1,723 tests, one failure, the known timing one in test_lab_mode (0.136 s against 0.06 s, passes alone). Install and undo scripts run in a 3.7 container laid out like a DreamPi: every refusal case refuses with no restart, a candidate that dies at start is put back. Repeats and corrects the Mac result.
- **Verdict:** works
- **Raw data:** candidate 629049956 vs AO d56f850e
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7976206136) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973806726)

### 2026-12-22: Do the helper-candidate tests pass on Rudger's Mac?

- **Ran on:** Helper tests on Mac, Python 3.9
- **Result:** 49 of 51 files pass; test_sbtest has 37 failures and test_dreampi_testkit 1; both fail in the same numbers on plain AO there, so not from this build. 57 mutations stale because prove-fail-upkeep is not in the candidate.
- **Verdict:** unclear
- **Raw data:** branch claude/helper-candidate 629049956
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973806726)

### 2026-12-22: Do the stale mutation checks (prove_fail) still catch breaks, and how long does a full run take?

- **Ran on:** Host tests, Mac and Farkus's PC
- **Result:** 57 mutations had stopped applying and 7 never compiled (4 C ones fail -Werror), so 64 "caught" results proved nothing; all 64 repaired, 12 of them re-checked as real catches. Timings of one clean pass: seven-file group (170 mutations) 482 s of which test_e2e 290 s; test_lockstep (143) 119 s; every other group (510) 21 s or less each; about 28 hours if every mutation ran its whole group; Farkus's PC measured 1,193 s on a busy PC for a group. PROVE_STATIC=1 checks all 823 in 36 s. A typo in PROVE_ONLY prints "0 of 0 mutations caught" and passes (to fix).
- **Verdict:** works
- **Raw data:** branch claude/prove-fail-upkeep (218688127)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7969193897) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7969914424)

### 2026-12-22: Do the helper's web mutation tests actually catch breaks (prove_fail)?

- **Ran on:** Host test harness
- **Result:** Harness bug found: every "web:" mutation was reported caught regardless, because the mutant ran without themes/. After fix 70 of 76 caught; 4 truly missed (round 5 finished game still shows playing; round 5 host not told a seat left; countdown not shown; countdown no cancel), 2 stale patterns.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7954482419)

### 2026-12-11: Does test_s5 wall-time flake reproduce under load (check of Farkus's side claim)?

- **Ran on:** Simulation, busy host
- **Result:** At 30 busy loops 10 of 10 runs fail; confirmed flake; blind spot a 0.06-0.5 s I/O wait; repeats the earlier 4/10 at 36 loops
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7615105448)

### 2026-12-10: Why does test_s5_trace_loading_never_blocks_a_loop_pass fail under load?

- **Ran on:** Simulation, busy host
- **Result:** Wall-time bound 0.06 s vs a 20 ms slice; 0 of 20 fail idle or at 12 busy loops on 12 CPUs, 4 of 10 fail at 36 busy loops; fix bounds CPU time: 10/10 idle (CPU 22-24 ms) and 10/10 at 36 busy loops (CPU 13-24 ms, wall 40-55 ms)
- **Verdict:** works
- **Raw data:** diff 25_s5_cpu_time.diff (batch post)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7605850572)

### 2026-12-10: Do mutation runs of Aether PR 14 host tests really fail when the change is reverted?

- **Ran on:** Farkus's side host tests
- **Result:** Menu host-tests Makefile does not rebuild a test when its extra sources change, so the first mutation run silently used a stale binary; also test_probes_are_gzipped_whole_and_capped: nanosecond stamps give 118 KB against the 103 KB bound
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7585036842)

### 2026-12-10: Can the flaky test_launch_contract_env be reproduced?

- **Ran on:** Simulation tests
- **Result:** Not reproduced in 43 runs; next step 30 runs under CPU load with SIGABRT stack dump; test_twenty_links measurement still to do
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7584902609)

### 2026-12-10: Why does the S5 adaptive-change test fail sometimes?

- **Ran on:** Simulation, stepped-clock harness
- **Result:** Test sat exactly on SEAT_RUN_SHARE (30 f/s in a 2400-field window gives at most 1200 runs = 0.5 x 2400); stepped-clock harness fails 6/7 at 30 f/s and passes 6/6 at 32 f/s; helper not at fault
- **Verdict:** works
- **Raw data:** branch claude/edge 43c8517
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7584902609)

### 2026-12-10: Why does test_peer_frozen_mid_game_both_games_redial_and_rejoin fail about 1 in 5?

- **Ran on:** Simulation / test in Docker py3.7
- **Result:** Race in the test: A's first chunk reaches B's helper before it accepted B's redial; pausing B's helper 0.5 s after the redial fails 3/3, waiting for the game-called-back line passes 3/3
- **Verdict:** works
- **Raw data:** branch claude/edge 43c8517
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7584902609)

### 2026-12-08: Is the Bomberman and Winter Heat stress step flaky because of a helper bug?

- **Ran on:** Emulator (Rudger's Mac, host test, Python 3.14)
- **Result:** Test_two_consoles_input_stress failed 2 of 15 and 1 of 3 runs (virtual-seat fallback after 2 s); cause was a real helper deadlock (console's first stress packets arrived before the helper's window opened so sample 0 was never decided); after fix passed 15 of 15 and could hit real hardware if a first stress packet is lost
- **Verdict:** works
- **Raw data:** aether-lab-mode dcb6f3d
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7527249151) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7527827638) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7528926635) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7529032801)
