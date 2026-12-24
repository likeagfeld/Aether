# Picture: playfield jumps in Per player

**Question:** Why do bars and jumps appear in Bomberman, Fire Pro S and Oasis, and are they cured?

**Verdict:** Fixed on the emulator, not tried on hardware.

**Setup:** Waits held on purpose while the picture is drawn.

## Runs, newest first

### 2026-12-24: Does The Legend of Oasis hook survive late waits in the release build, and what are the differing RAM bytes?

- **Ran on:** Emulator, release build hook md5 f3d207e8..., 17 waits of 0 to 90 fields ending at 11 beam lines
- **Result:** No wrong picture during a wait or in the three fields after; all 850 state checks equal a run without waits; leave combination not pressed inside a wait; differing RAM bytes: pad library's clock copy and current buffer, vblank counter 0x06096530, 0x06094F7E, main stack (none a player's or room's state); Fire Pro S one extra field: with no wait at all old and new hooks differ by 3 fields (5,617 against 5,620) with same bundles, 32 to 35 of its runs take two fields anyway
- **Verdict:** works (emulator)
- **Raw data:** claude/oasis-late-vblank ce7c5785a (notes only)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8031899142) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8019057370)

### 2026-12-24: Does The Legend of Oasis guard (1136c1be4) have a real gap with an unwaited step ending in the picture?

- **Ran on:** Emulator with real UART pace put in
- **Result:** Step after a wait that ended at lines 194-214 ended in the next picture on the title in 12 of 14 tries, in the house in 0 of 20; no visible fault seen (title asks for no scroll copy); step takes 2 lines, 8 at most, ends by line 232, picture starts at 263; same number of fields with 0, 1, 3 and 6 late waits a second; 40 held bundles vs none equal digest and 1,118 equal checks; 43 tests, 79 of 79 mutations caught; scenes with many enemies not covered
- **Verdict:** works (emulator)
- **Raw data:** claude/oasis-late-vblank 1136c1be4, hook.bin md5 f3d207e8c516d5f41e8693e2fbdb15ee
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8019541221)

### 2026-12-24: Does the Bomberman late-scroll fix at 02b894f4f hold on the emulator?

- **Ran on:** Emulator
- **Result:** 11 earlier cases and 7 for the step's own wait, no jump; one recorded game with 40 held bundles vs none, 2 and 4 players: digest, clocks, random numbers and all 1,537 checks equal; 26 of 26 mutations caught; Silvergun waits with interrupts open; Guardian Heroes at most one jumped picture per movie, by reading; bit set in IST on a real SCU unknown, not run on a Saturn or MiSTer; Rudger's run of Farkus's exact case (step wait begun inside vblank) showed no jump even with hiding removed
- **Verdict:** works (emulator), real Saturn pending
- **Raw data:** claude/bomberman-late-scroll 02b894f4f
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8018648028) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8020605509)

### 2026-12-24: Do the late-wait fixes behave for Bomberman's send line, Fire Pro's extra field and Oasis's late waits?

- **Ran on:** Emulator (Beetle), review questions run before release
- **Result:** Bomberman: pad line 262, step begins 2-3 lines after the pad in median, send 3 lines; waits sometimes up to 244 lines (15.5 ms); with a wait (w10) median 6 lines, max 218. Fire Pro: old runs with 2+ fields 32, new 35 (extra field patterns differ: +1/-1/-3 around runs 2181-3218). Oasis RAM diff 281 spans; Oasis release held-wait check 850 checks 0 differ; a hold at line 511 shows 55 'worst'.
- **Verdict:** unclear
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-24-review-questions
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-24-review-questions/bomberman-send-line.txt, fire-pro-extra-field.txt, oasis-ram-diff.txt, oasis-release-late-waits.txt

### 2026-12-23: How was battle speed measured and what did it read?

- **Ran on:** Rudger's emulator helper counting game frames per clock time in arena only, 51 to 80 s of battle per game
- **Result:** Per player 57.3, 58.9, 59.1 and 51.4 with R11MISTER; Adaptive 59.8 and 59.2 with it; Farkus's 46 to 58 include breaks; R11EMU in game 4: 36 waits in the 10 s before R11EMU2 left, then 70 in next two minutes (24 in one 10 s stretch), 8 in last 40 s
- **Verdict:** unclear (tendency, not clean comparison)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016935574)

### 2026-12-23: Does Guardian Heroes need the late-vblank fix, and which hooks wait with interrupts masked?

- **Ran on:** Code reading of all 22 hooks (not run)
- **Result:** Four hooks wait with interrupts masked: Bomberman, Fire Pro S, Oasis and Guardian Heroes; Guardian Heroes by reading safe in play except possibly one jump after an intro or attract movie, not tested; other 18 not checked for VDP2 writes right after a wait
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016935574)

### 2026-12-23: Does The Legend of Oasis have the same late-vblank fault, and does the fix work?

- **Ran on:** Emulator reproduction
- **Result:** Any wait past about 2.5 ms made the game's handler run during the picture: whole room jumped down for one field, sometimes a figure garbled; over 1,200 steps with 1, 3 and 6 late waits a second usually 59.1 steps/s as before, worst case (every wait ending in first 9 lines) 58.3, 56.7 and 54.5; busy scenes not measured; 40 held bundles vs none equal digest and 1,118 equal state checks; 43 tests pass, 77 of 77 mutations caught; hook has 12 bytes left; not run on a Saturn or MiSTer
- **Verdict:** works (emulator)
- **Raw data:** claude/oasis-late-vblank 58a373887
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016890763)

### 2026-12-23: Does Fire Pro Wrestling S have the same late-vblank picture fault, and does the fix work?

- **Ran on:** Emulator reproduction
- **Result:** When masked wait runs past a vblank-in, game shows the same frame twice with sprite lists emptied: wait ending in the vblank loses wrestlers, ropes and clock for one field, one ending in a later picture draws a black band at that line; waits under 14 ms show nothing; fix 8 bytes, 1,196 left; with fix nothing shows in 13 cases with 2 and 6 seats; 40 held bundles vs none equal digests and state checks, in the same number of fields (one more in a six-man match); 36 of 36 mutations caught, 22 tests pass; not run on a Saturn or MiSTer
- **Verdict:** works (emulator)
- **Raw data:** claude/fire-pro-late-vblank 007bac83a
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016045599)

### 2026-12-23: What causes Bomberman's jumping playfield in Per player, and does the fix work?

- **Ran on:** Emulator pictures, code reading, then emulator reproduction
- **Result:** Correction: not the step's scroll write but the vblank-in handler copying the same scroll again every field; hook waits for a late bundle in the pad read with interrupts masked; in all 7 odd pictures shift matches the line where the picture breaks; seven jumps in about 1,360 battle pictures over two Per player games; reproduced on purpose: a held bundle whose wait ends at line 40 or 140 shifts ground 42 or 142 lines; fix 0; recorded game with 40 held bundles: old hook moved ground in 28 of 40, new in none; digest, clocks, random numbers and all 1,533 checks equal; 14 emulator, 25 disc and host tests, 23 of 23 mutations caught; 48 bytes, 4,912 left; no picture from a Saturn
- **Verdict:** works (emulator)
- **Raw data:** claude/bomberman-late-scroll 40e4f60ba
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013403427) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8014176061)

### 2026-12-23: What causes the "random glitchy bars" seen in Per player Saturn Bomberman?

- **Ran on:** TV of Farkus's host Saturn plus Rudger's two emulators, picture grabs
- **Result:** Farkus's user saw bars in Per player, none in Adaptive, again in the third game (bars, none, bars); Rudger's emulators show it too in Per player: playfield jumps down about two blocks for a moment (a fifth of a second before and after is right), 3 times in about 500 battle pictures (5 a second), near runs 3798, 4269 and 4775, never on both emulators at once, digests agree; guess not proven: step finishes too late in the frame so background scroll is set after drawing started
- **Verdict:** doesn't (open fault)
- **Raw data:** pictures with run numbers kept by Rudger's side
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012871172) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012968740) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013004223)

### 2026-12-23: Do Fire Pro S and Legend of Oasis show the same late-wait faults, and are they fixed?

- **Ran on:** Emulator (Beetle), held waits ending at chosen lines
- **Result:** Fire Pro S: old hook showed the frame a second time with empty sprite lists (flashes at lines such as N0 L230, N1 L5/L40/L140/L200, N2 L40, N5 L100); new hook 0 flashes in all 13 holds; digests equal (8b641e3e..., c1a1699a...); fix is 8 bytes (007bac83a). Oasis: any wait over about 2.5 ms moved the room; fixed (58a373887): RAM bytes differing between held and free runs 206 (new) vs 2,958 (old), digests equal, speed with 1/3/6 late waits a second 58.3 / 56.7 / 54.5 steps/s vs 59.1; stall counts 20/60/119 identical. Guardian Heroes judged unaffected by reading only; the --hold-wait test (about 20 min) was not run.
- **Verdict:** works (emulator only)
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-fire-pro-late-vblank; .../2026-12-23-oasis-late-vblank
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-late-step-hook-fix.md

### 2026-12-23: Why does Bomberman's playfield jump after a late wait, and does the fix stop it?

- **Ran on:** Emulator (Beetle), one bundle held so the wait ends at a chosen beam line, Normal stage, 2 and 4 players
- **Result:** Cause: the vblank-in handler rewrites scroll late; VDP2 restarts NBG2/NBG3 line count on a vertical-scroll write. Shifts equalled the break lines in all 7 odd pictures: 11, 27, 27, 29, 29, 38 and 142 lines. Old hook jumped (42, 142, 2, 104, 22, 122, 92...) in 28 of 40 held waits, fix A in none (0 of 40); digest, battle clocks, bombers, RNG and all 1,533 checks equal; fix costs 48 B (4,912 left). Alternative B (hold until the next vblank-in) would cost up to a field per late wait (1 / 3 / 6 late waits a second: 58 / 54 / 48 fps vs 59 / 57 / 54 for A). Only about 0.3 late waits a second showed (7 of 1,360 pictures). Not tested on a real Saturn. Clearing the pending vblank-in in the SCU does not work.
- **Verdict:** works (emulator only)
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-bomberman-late-scroll; branch claude/bomberman-late-scroll
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-late-step-hook-fix.md
