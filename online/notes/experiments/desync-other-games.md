# Desync: Virtua Fighter 2, Fire Pro S, Street Fighter Alpha and others

**Question:** What split these games, and does the fix hold?

**Verdict:** Fixed on the emulator; Street Fighter Alpha's was only the first check.

**Setup:** Two emulated consoles, their state compared step by step.

## Runs, newest first

### 2026-12-24: Is Street Fighter Alpha's desyncs 1 at frame 0 reproduced and fixed?

- **Ran on:** Emulator, two consoles, rig build, 3D pad in analog mode on one
- **Result:** Old hook 1 difference at frame 0 and 149 equal checks after; new hook 150 of 150 equal; with two digital pads both hooks equal from the start
- **Verdict:** works (emulator)
- **Raw data:** claude/sfa-first-check ef1cd0832
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8029976265)

### 2026-12-24: Do the six discs with new hooks stay in step in two-console runs through two real helpers?

- **Ran on:** Emulator, two emulated consoles on one Mac, real helpers 92fe62a71 plus ids, random presses into play, line nearly perfect (3-14 ms)
- **Result:** Checks compared Adaptive / Per player, desyncs 0 in all: Street Fighter Alpha 3,264 / 3,441; Radiant Silvergun 3,694 / 3,694; Blast Chamber 1,223 / 1,451; Fire Pro Wrestling S 2,630 / 2,288; The Legend of Oasis 2,652 / 2,710; Saturn Bomberman 2,678 / 2,749; no Saturn
- **Verdict:** works (emulator)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8029976265)

### 2026-12-23: Did Street Fighter Alpha's checks really stop after frame 0?

- **Ran on:** 2 real Saturns (Farkus's log reread), Per player/Adaptive sessions
- **Result:** Corrects the "checks compared: 1 runs" claim: that was the first 10-second report; same sessions end with 1,011 and 1,007 runs compared, 1 differing (the first), until the second console left by script at runs 4047 and 4031; one difference at first check gone within four runs, about 1,010 equal checks after; console A had a 3D pad in ANALOG mode until 4:17 PM, both starts before that; Rudger's reading: the pad cook leaves block type/size F0 0F with zero pad words for analog 3D pad or empty port, 00 02 for digital; fix not yet confirmed on hardware
- **Verdict:** works (no second problem), fix unconfirmed
- **Raw data:** claude/sfa-first-check ef1cd0832
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8018055192) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8018323059)

### 2026-12-23: Does WarCraft II compare any checks?

- **Ran on:** 2 real Saturns, both modes
- **Result:** Helper compared no checks at all, inputs equal; expected, hook sends no checks
- **Verdict:** works (expected)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013827294) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013976499)

### 2026-12-23: Why did Street Fighter Alpha show desyncs 1 at frame 0 with no later checks compared?

- **Ran on:** 2 real Saturns, both modes; Rudger's side read code and logs
- **Result:** Host's ended line "desyncs 1 (first at frame 0 ...); checks compared: 1 runs"; all pad digests equal; Rudger's reading: frame-0 check covers pad blocks before the hook writes them (a 3D pad on one console gives different values) and runs ended too early (game reached only step 5 at 20 s after GO, full speed from about 28 s in launch check); fix: idle pad blocks before first shared step, tested without emulator only (74 prove_fail entries caught); not confirmed on hardware
- **Verdict:** unclear
- **Raw data:** claude/sfa-first-check ef1cd0832
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013827294) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8014029634) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8014176061)

### 2026-12-23: Is the Cho Aniki check word now tied to the game state (scores and positions)?

- **Ran on:** 2 Beetle consoles, rig, twocon.py --hold
- **Result:** Stage 1, both seats playing, one CD 150 ms slower: 3,300 steps held on both, memory equal at every step. Planted split (one score changed on one console at run 2,300): desync from 2,304 on, at all 49 checks. Cost 4 B, 8 B free. It sees only the players, not enemies.
- **Verdict:** works
- **Raw data:** branch claude/movie-skip-ports 5ce751dd
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7984986431)

### 2026-12-23: Is the Cho Aniki, Burning Rangers and Blast Chamber hook memory the same on both consoles (movie-skip-ports follow-up)?

- **Ran on:** 2 Beetle consoles, rig (reported by Rudger's side)
- **Result:** Cho Aniki memory compared at every step for 3,301 runs with one drive slower: equal; planted split shown. Burning Rangers boot intro plays in step and either Start skips it; lost bundle in a movie: each hold over in 40-41 fields. Saturn Bomberman movie-skip merge: test_host 9, test_lsnet 64, test_cho 30, test_br 109 pass (retail-disc parts skipped).
- **Verdict:** works
- **Raw data:** branches claude/movie-skip-bomberman ae92a7c3e, claude/movie-skip-ports 5ce751dd5
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7983398563)

### 2026-12-23: Does Fighting Vipers have the same slave random-state fault?

- **Ran on:** 2 Beetle consoles, rig, one session
- **Result:** Slave loads of its random state 0x060FFF3C: 0 of 1,868 (1,202 runs, into a fight, slow frames on seat 0); 0 of 300 checks failed. One match, one seat slowed.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7976390318)

### 2026-12-23: Is the Virtua Fighter 2 desync caused by the slave SH-2 calling slRandom unlocked, and does the hook fix cure it?

- **Ran on:** 2 Beetle consoles, rig (twocon.py), ten sessions
- **Result:** 1,500 runs, 375 checks a session. Before fix 10 of 10 sessions split; after 0 of 10, plus 4 more slow-frame sessions 0 of 14 in all, 5,250 checks, 20,981 runs compared, 18,630 in the fight. Slave loads of 0x060FFF34: 0 of 6,194 after (44,599 of 127,599 in 7,006 runs before). 7 sessions show one 3-field step sampled mid-step, not a split. Tests: 44 mutations caught. One match (Akira v Lion, one stage); no K.O. confirmed, no online layout, MiSTer or real Saturns.
- **Verdict:** works
- **Raw data:** branch claude/vf2-desync
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7976390318)

### 2026-12-23: Is the Fire Pro display-off window real, and does the first-split record cost frames in its six-man match?

- **Ran on:** 2 Beetle consoles, runs 860-2600, seat 0's CD 0-7 ms slower
- **Result:** Display-off: in 14 display-offs, boot to match, one returned from frame() with a frame still due; held there until a vblank-in ran gave no extra step, held a whole field gave one extra step on both; needs a handler about 35 lines longer, no fix made. Record: 85.2 cycles with, 69.4 without (+16, every 4th run); highest single check 208 against 160; extra fields per console 51.1 with, 49.4 without, paired +1.8 (95% interval -4.8 to +8.3); no pause of 2 or more fields in either build; 0 desyncs in all 16. One-on-one pause at runs 1178-1187: 15 of 17 CD timings with record, 15 of 18 without (p = 0.53); length 3.6 vs 4.0 fields (-0.4, interval -1.4 to +0.6). Verdict: record stays in Fire Pro.
- **Verdict:** works
- **Raw data:** branch claude/sync-fixes
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7972603914) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7972783550)

### 2026-12-22: Does forcing the Fire Pro Wrestling S window make the two consoles differ?

- **Ran on:** 2 Beetle consoles, rig
- **Result:** Window forced on one console: part 2 (fields) differs at the next check, run 8; part 1 (fpf) from run 20; state and the hint stay equal.
- **Verdict:** works
- **Raw data:** NOTES.md on claude/sync-fixes
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973704099)

### 2026-12-22: What does the first-split record (parts) cost in Fire Pro?

- **Ran on:** Beetle, one-on-one match, runs 800-2500, against a build with it compiled out
- **Result:** +14 cycles every 4th run (72.8 against 58.7), about 0.13 us a run; 7.132 B a run up in both. One pause of 1-4 extra fields near a CD seek in both builds: 5 of 5 CD timings with the record, 4 of 6 without. Size 44-64 B per port (18 ports built or tried). Not run: other ports, Fire Pro's six-man match, real Saturn.
- **Verdict:** unclear
- **Raw data:** branch claude/sync-fixes (04dd2a77)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966724712)

### 2026-12-22: Does the Fire Pro Wrestling S desync fix hold under CD seek delay?

- **Ran on:** 2 Beetle consoles, modelled timing (--cd-delay), no Saturn
- **Result:** Display-on in the vblank with FRAME_DUE set gave one pad step with no frame. 0-90 ms random extra seek time on seat 0, same seed, 2,500 runs: old hook 623 of 625 checks differ, first at run 8, RNG differs at the end; fixed 0 of 625; seat 1 at 400-600 ms fixed 0 of 625. Hardware log B7AE29A1 has the same signature; that it is this path is inferred.
- **Verdict:** works
- **Raw data:** branch claude/sync-fixes (bbbdeede)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966724712)
