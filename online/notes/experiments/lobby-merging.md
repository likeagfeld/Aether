# Lobby: everyone ends up in one group

**Question:** Do up to 21 helpers always end up in one lobby?

**Verdict:** Works; a rare late link remains.

**Setup:** Helper tests with many made-up players.

## Runs, newest first

### 2026-12-24: How long do several helpers joining the lobby together take to all link (test's 40 s limit)?

- **Ran on:** Simulation, release helper 3c68249c, random ids, seconds after last join until all linked
- **Result:** 11 helpers joining every 1 s: 400 tries, median 20, 95% 32, longest 60.5, over 40 s 13; 11 every 3 s: 150 tries, median 2.5, 95% 12, longest 13.5, 0 over; 6 every 1 s: 200 tries, median 22, 95% 54.5, longest 83.5, 13 over; 3 every 1 s: 200 tries, median 17, 95% 31, longest 31, 0 over; Farkus's id set linked in about 21 s in six runs (different random waits); two groups meet at the merge look 30-45 s later (next after 60-90 s); conclusion: test's 40 s is the wrong number, give it 150 s
- **Verdict:** works (as designed)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8032672157)

### 2026-12-24: Why does test_roster.Bytes.test_the_table fail ("linked: not within 40 s") now and then?

- **Ran on:** Simulated lobby, release helper 3c68249c, looped runs
- **Result:** 7 of 600 looped runs fail; 5 of 7 id sets replayed with only ids fixed fail 20 of 20; always the 11-helper group joining one per second: settles as 9 + 2, 5th and 11th helper linked only to each other, each group with its own door, both doors waiting and asking status every 3 s; healed by itself in 32 of 32 watched cases at 48.5 to 49.0 simulated s after last helper joined; test allows 40
- **Verdict:** unclear (design question open)
- **Raw data:** id set listed in the comment for test_rooms.Rooms.group
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8032443398)

### 2026-12-11: Does the lobby heal ladder fully fix the split over 100 seeds? (review by Rudger's side, then Farkus's side recheck)

- **Ran on:** Simulation (100 seeds, 2/3/6 helpers)
- **Result:** Rudger's side: main 47/100 seeds over 120 s; with ladder 3 still over 120 s (seed 26 at 141 s, seed 48 at 140 s, seed 36 at 361 s via refresh); about 1 extra match request and 0.7 extra waits per helper per step, 3 steps at most; test_twenty_links 3/12 fail on both branch and main; Farkus's side after rework: 291 of 300 cold starts merge within 120 s and every one by 348 s; test_twenty_links left as open flake; full suite 40 modules 1147 tests OK
- **Verdict:** unclear
- **Raw data:** branch aether-batch-fixes, main d742485
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7621435979) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7623012625)

### 2026-12-11: Does the lobby split (two pairs joining at once) reproduce on main?

- **Ran on:** Simulation (test_lobby, py3.14)
- **Result:** 13 of 30 seeds still split at 120 s, merging only at REWAIT (334-350 s); Split test RED on main; test_twenty_links did not flake there (0/30); each heal ladder step may pop up to 21 entries, about 2x lobby-size matchmaker requests per step; repeats Farkus's side finding
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7615105448)

### 2026-12-10: Does the lobby heal ladder fix the lobby split (test_twenty_links)?

- **Ran on:** Simulation (test_lobby, py3.7)
- **Result:** Split tests RED on 13622bb (0 match requests in 120 s; 8 of 30 seeds unlinked) then GREEN with heal ladder; test_lobby 52/52; later on the sync branch main test_e2e.LobbyDistinct still flaky: fails 2 of 5 at 1297ae9 and 2c536ec; Docker py3.7 634 OK except that one
- **Verdict:** works
- **Raw data:** branch wip/lobby-heal 5bf8806; diff 07_lobby_split_heal_ladder.diff (batch post)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7605850572) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7607818566) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7609459361)

### 2026-12-10: Does an idle unattended helper stay in the lobby?

- **Ran on:** 1 real Saturn (Rudger's Saturn) + DreamPi, lobby 97
- **Result:** Rudger's Saturn's helper left the lobby idle after 10 minutes (18:41:17, hung up on 1) while nobody touched the Saturn; also Farkus's helper left after 10 idle minutes earlier; a remote pad nudge brought it back
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7596958614) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7593166077)

### 2026-12-10: Does the lobby always link 21 helpers into one group (test_twenty_links)?

- **Ran on:** Simulation, 21 in-process helpers, instrumented container
- **Result:** About 1 run in 6 at 1 GB memory (3 of 19 earlier) the helpers split into two groups (7+14, 6+15, 12+9) that never see each other within 120 s; last look ended at 25.6 s / 24.8 s, next refresh scheduled 303-419 s; one forced heal look at about 67 s merged all 21 by about 73.5 s; a simpler test with 2, 3 or 6 helpers joining in one tick: 8 of 30 cases stay apart, with 2-3 helpers (seeds 4, 5, 7) nobody links at all; cause is a real lobby heal-look bug, not flakiness
- **Verdict:** works
- **Raw data:** logs split_5.txt split_8.txt (not posted); local branch wip/lobby-heal 5bf8806
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586716936) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586816219)
