# Delay: what a patched game adds to a press

**Question:** How many frames lie between a press and the game's reaction, offline and online?

**Verdict:** Retail plus the session's delay; one extra frame found and removed.

**Setup:** A lag probe on the emulator or PC: the frame of the press, of the read and of the reaction.

## Runs, newest first

### 2026-12-22: How many fields from a press to the response in Saturn Bomberman's menu?

- **Ran on:** Beetle emulator, 60 runs/s
- **Result:** Press to cursor move: stock 2 fields (16 of 16 trials); N=4 6 fields; N=10 12 fields. The session adds exactly N runs. At the settled delay (about 10-12 on a cross-home line) that is 12-14 fields. For Burning Rangers at N=8 about 30 fields by the same formula, not measured directly.
- **Verdict:** works
- **Raw data:** branch claude/delay-abc
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7938915962)

### 2026-12-22: Does a pad press read just before a wait go up late (stale pad after a wait)?

- **Ran on:** Beetle, one console with in-process helper
- **Result:** Saturn Bomberman: press read in the field before a wait was carried by its run 0 of 10 times (one run late); after fix 10 of 10. test_hook 5 of 5 pass on fixed hook. Burning Rangers: stale, NOT fixed: after a forced wait run R+1 went up without A in 8 of 8 trials (A held 3-10 fields), R+2 carried it; 8 controls without a wait fine. Other ports read from code only, not measured.
- **Verdict:** works
- **Raw data:** branch claude/delay-abc
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7938915962)

### 2026-12-22: Was Burning Rangers' lag due to frame rate? (a rate first measured on the patched disc inside a session)

- **Ran on:** Beetle, two-console rig
- **Result:** Farkus's side retracts the first method: a number measured through our own hook cannot clear our hook. Measured properly on the vanilla disc afterwards: 3.16 fields/frame in play, 3.21 in menus; the conclusion happened to hold.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7937894244)

### 2026-12-21: How long is press-to-jump and how does Adaptive delay settle in Burning Rangers?

- **Ran on:** Beetle for stock/session numbers; real Saturn session logged on Farkus's DreamPi 12-21
- **Result:** Stock press-to-jump 4.8 fields; a session adds exactly N runs: 16.3 fields at N=4, 9.7 at N=2. Vanilla disc 3.16 fields/frame in play, 3.21 in menus (about 19 runs/s), same as the session. On hardware Adaptive held N=8 (about 440 ms) for about 1.5 min, then lowered one step per 300 runs, reaching 4 (about 220 ms) after about 3.5 min; ask floor 1,800 runs (about 106 s at 17 runs/s). Japanese Saturn modem about 100 ms round trip; EC off at 14400 measured about 77 ms median vs about 100 ms but the Saturn mostly fell back to defaults.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7934488927)

### 2026-12-09: What caused the 3 of 200 Bomberman presses with no reaction at delay 1?

- **Ran on:** Mac rig, probe builds
- **Result:** Root cause: Bomberman waits inside its pad read and sends a wait packet without the probe age, at delay 1 the waits kept landing on the probe's reporting runs so the report starved; fixed in probe builds only, now 200/200; corrects the earlier open item
- **Verdict:** works
- **Raw data:** branch claude/read2 c59346c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7566498594)

### 2026-12-09: What delay does online play add on top of retail (200 presses)?

- **Ran on:** Mac rig, online
- **Result:** Online R-F = retail + delay on every press; WH delay 6 gives 8, delay 10 gives 12 on the 14400,15 line; Bomberman delay 6 gives 7; 3 of 200 Bomberman presses at delay 1 had no reaction (on root-cause list)
- **Verdict:** unclear
- **Raw data:** branch claude/read2 0acb94c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7559599312)

### 2026-12-09: Combined pin acceptance: WH lag with read2 on vs off, hook idle, on the rebuilt discs

- **Ran on:** Mac rig (emulator)
- **Result:** WH P, F, G, R identical on 30/30 presses (R-F 4); first run showed a G difference, root cause lagbench.py read hook_per at a fixed address and read2 moves it 4 bytes (fixed 5f2b5b7); hook idle identical on/off 30/30 (R-F 2); the 30/30 Farkus's-side check covered their image not this one
- **Verdict:** works
- **Raw data:** branch claude/read2 0acb94c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7559599312) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7558608846)

### 2026-12-09: What is the Bomberman input lag with read2 off (baseline)?

- **Ran on:** PC lag rig (Windows)
- **Result:** Stock 1 frame; hook idle R-F 0-1; session 1-2 (30 presses each)
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557247093) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557794373)

### 2026-12-09: Does Winter Heat (WH) menu input lag change with ls_read2 off vs on (Farkus's side check)?

- **Ran on:** PC lag rig (Windows), stock WH Track 01
- **Result:** 30 menu presses: press, port-record and reaction frames identical per press with read2 off and on, 2 frames each; plain-hook build reproduces hook.bin md5 df965ae0
- **Verdict:** works
- **Raw data:** branch aether-read2 b36f18c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557946132) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7558117862)

### 2026-12-09: Does the Bomberman patch add lag?

- **Ran on:** Emulator (Mac Beetle, lagbench), "Which Mode?" cursor
- **Result:** Retail 1, hook idle 1 (press for press), session delay 1: 2 = retail + delay, 60/60 each, so Bomberman's patch adds no overhead; audit of the other hooks found only Winter Heat sampled the pad early
- **Verdict:** works
- **Raw data:** claude/lag-bench 3686383
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7550814348)

### 2026-12-09: Does reading SGL's pad record in the step remove a frame of Winter Heat lag?

- **Ran on:** Emulator (Mac Beetle, lagbench), Winter Heat
- **Result:** Menu press-to-reaction 5 -> 4 at delay 1, 10 -> 9 at delay 6 (60/60); event pad history 7 -> 5 (retail 3 + 1 of delay), object reaction 7 -> 5; hook idle unchanged (menu 2, events identical to --unhook 40/40); replay of the SBWH4 recording seed D36A68CB: 13/13 digests equal, check parts 0-2 1,489/1,489, cd hint 488/496; the remaining menu frame (step before the vblank wait) left alone
- **Verdict:** works
- **Raw data:** claude/lag-bench 5b09a08
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7550542760)

### 2026-12-09: Does the Winter Heat patch add lag over the retail game?

- **Ran on:** Emulator (Mac Beetle, lagbench), Winter Heat
- **Result:** Frames from press to reaction, menu, 60 presses each: retail 2 (all 60), patched hook idle 2 (identical press for press), session delay 1: 5, delay 2: 6, delay 6: 10; speed-skiing event pad history retail 3, hook idle 3, session delay 1: 7; so a session adds 2 frames on top of the delay; hook idle matches --unhook on all 40 phases; cause 1: hook_vbl samples port 1 before SGL refreshes its record
- **Verdict:** works
- **Raw data:** branch claude/lag-bench 3b9700f
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7549598478)

### 2026-12-09: How many frames does patching Winter Heat and Bomberman add to a press (lag probe)?

- **Ran on:** Emulator (Beetle), lag-probe bench
- **Result:** Winter Heat retail = patched idle (menu 2, event 3 frames). A session delay d adds d+2 frames. After the hook fix (sample before SGL refresh): menu 5->4 frames at delay 1, event 7->5 (= retail + delay). Bomberman measured retail 1 = idle 1, session delay 1 = 2 (no overhead); only Winter Heat sampled pads early. A second read per field (read2) gained only about 10% of window; a mid-field timer read is needed for about 1.0.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
