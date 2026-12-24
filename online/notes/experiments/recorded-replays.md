# Sync: replaying recorded input

**Question:** Does the same recorded input give the same game twice?

**Verdict:** Works; the differences were a random seed and a drive hint.

**Setup:** Recorded button input of Winter Heat and Bomberman, played back.

## Runs, newest first

### 2026-12-23: Do Death Tank Zwei etc. have a usable in-match flag so scripts can prove real play, and can per-run checks match an emulator run?

- **Ran on:** Rig and emulator runs plus code reading, 22 games
- **Result:** Table of addresses: seen in runs for Saturn Bomberman (0x060C17DC=2), Winter Heat (0x060601B4=1, 0x060601B6=0x0A), Fighters Megamix (0x060E105C=8), Burning Rangers (0x060FFC00=7), Keriotosse (0x06018C01 = 11-19), Legend of Oasis; Blast Chamber, Die Hard Arcade, Three Dirty Dwarves read only; no flag found for Street Fighter Alpha, Battle Garegga, Cotton Boomerang, Fire Pro Wrestling S, DoDonPachi, Guardian Force, WarCraft II (sends no check); checks match emulator only until movies/waits for the drive; no comparison of an emulator with a real Saturn known; a check has 6 bits
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996664108)

### 2026-12-09: Do the rebuilt SBWH4 and SBBOMB discs replay recordings with equal digests?

- **Ran on:** Mac rig (emulator replay)
- **Result:** SBWH4 5AD43FB7 13/13 digests, 0 desyncs; SBBOMB 15/15, 0 desyncs; 5 and 1 differing hashes all at runs equal to 12 mod 16 (cd hint part), old build differs at same runs; same-build record and two replays both ok
- **Verdict:** works
- **Raw data:** branch claude/read2 0acb94c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7559599312)

### 2026-12-09: Is Bomberman deterministic across two real Saturns, and why did S7 fail its budget?

- **Ran on:** 2 real Saturns (Rudger's and Farkus's), session 0FF11EF
- **Result:** Replay of 9,127 bundles ran in lockstep at about 33 frames/s to frame 9026; digests at every 600 bundles to 0-8999 (last 2fabb99f88d75bf9) identical on both sides, 0 desync lines; S7 still failed "console did not call back" because its budget was 360 s against about 410 s needed (about 273 s play + about 60 s loads + about 45 s return/redial)
- **Verdict:** works
- **Raw data:** gist 8ad4f76f9eaff00b462e6d5c3f48c723; gist 7dd9ce309d213137ee2c0d86511ffb65
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539204094) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539560423)

### 2026-12-07: Which check part differs in the replays?

- **Ran on:** Emulator (Mac Beetle), same four replays, per part
- **Result:** Parts 0-2 (state, fpf, fields) equal at every common run; only part 3 (cd hint) differs: SBWH4 13/496 and 8/496, SBBOMB 0/454 and 1/454; so the replays are deterministic; corrects the hash-identical worry
- **Verdict:** works
- **Raw data:** gist 0aa4309098d9734f8404701d6b00d181
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7499334443)

### 2026-12-07: Are new recorded-input replays of SBWH4 and SBBOMB hash-identical?

- **Ran on:** Emulator (one Mac Beetle host, headless bot seat), main 2212266
- **Result:** SBWH4 7,950 bundles: bundle digests 13 of 13 equal; state hashes 1,972 and 1,977 of 1,985 equal (runs 0-5,960: 1,487 and 1,485 of 1,490); two more replays 1,962 and 1,954 of 1,985; single-seat lsreplay 2 of 901 differ. SBBOMB 9,127 bundles: digests 15 of 15, hashes 1,779 of 1,779 and 1,792 of 1,793. Differences sat in windows around disc loads
- **Verdict:** unclear
- **Raw data:** gist 0aa4309098d9734f8404701d6b00d181
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7498937116)

### 2026-12-07: Do recorded Winter Heat and Bomberman inputs replay deterministically?

- **Ran on:** Emulator (Beetle), recordings SBWH4 seed D36A68CB (7,950 bundles) and SBBOMB seed 00D6A7EB (9,127)
- **Result:** Bundles identical in all replays; Bomberman hashes about exact; Winter Heat state hashes differed in 3-13 of 1,985 short windows around disc loads and recovered. Per-part check: every difference was part 3 (the CD hint); parts 0-2 equal at every run.
- **Verdict:** works
- **Raw data:** gist 0aa43090
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-05: Do B's own reload after EXIT and the S6/S7 hashes work at c6cf47c?

- **Ran on:** Emulator (Mac Beetle) + MiSTer
- **Result:** B reloaded itself 18-19 s after each EXIT; S6 seed 2CE546A4: 1,490 hashes A vs B 0 differ, each vs recording 0 differ; S7 seed DC3B5CEE: 827 common hashes 0 differ; bundle digests equal the recording; one S7 try failed because a by-hand load came late
- **Verdict:** works
- **Raw data:** gist 5178e5021472ed691b0f45b49b521345
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7442826314)

### 2026-12-05: Do WH and Bomberman replays match across A, B and the recording at 7e51e18?

- **Ran on:** Emulator (Mac Beetle + MiSTer)
- **Result:** S6 Winter Heat seed 2CE546A4: A state hashes 1,490 of 1,490 equal, bundle digests equal 9 of 9; S7 Bomberman 1:00 seed DC3B5CEE: 751 of 751 equal, digests 10 of 10; B wrote no hash file in S6; both needed B's game load done by hand. Aether returned by itself after S6/S7
- **Verdict:** works
- **Raw data:** gist 5e1a437f4d5281bab386755ac39f34d5
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7437262901)

### 2026-12-05: Are recorded Winter Heat and Bomberman replays repeatable on the Mac plus MiSTer pair?

- **Ran on:** Emulator (Mac Beetle + MiSTer), scripted presses
- **Result:** SBWH4 9,707 bundles past frame 5,960: bundle digests equal in recording and two replays; A's state hashes differed in 98% of 2,425 runs (different session ids). SBBOMB two matches recorded, 50,213 and 34,506 bundles, not replayed (10-23 min at 36-60 fps vs 360 s budget)
- **Verdict:** unclear
- **Raw data:** gist eca652af2cb198ef5e740f1f3b101cba
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7432004635)
