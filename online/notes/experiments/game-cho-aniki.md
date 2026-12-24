# Game: Cho Aniki

**Question:** Does two-player co-op work online?

**Verdict:** Works after a fix; one hardware run stalled 80 s.

**Setup:** The emulator and two real Saturns.

## Runs, newest first

### 2026-12-14: Why did Cho Aniki show one sprite and stall 70 s, and does 2P now reach stage 1?

- **Ran on:** Beetle rig (emulator), 2 consoles
- **Result:** The one sprite is the single-character playable prologue (Botei alone); movie 5 after it is the press Start screen and with the movie pad readers as rts nobody could press so the game fell back to the title through movies 7/5/6, which is the 70 s stall at frame 1401; with movies stepped in lockstep and Start in movie 5, stage 1 runs with both players (Idaten and Benten); corrects Farkus's side hypothesis (second stall unexplained, pad 2 hidden by decode rule)
- **Verdict:** works
- **Raw data:** main 852bedf commit 2676249
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7711623251) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7712388002)

### 2026-12-14: Does Cho Aniki 2P work between two real Saturns?

- **Ran on:** 2 real Saturns (Rudger's Saturn host P1, Farkus's Saturn P2), beta 2 at 7c022d3, 16:52Z
- **Result:** Frame 0 GO 16:52:47; frame 426 at 16:53:07 (about 21 fps since GO); no step for 80 s (16:53:07-16:54:26); 60 fps for about 10 s then 15 fps (426 to 1401); no step for 70 s (16:54:47-16:55:57), Farkus's Saturn run stuck at 1387, lead 9.8; host ended the game at 16:55:57, reset at run 1387, reattached in 23 s; players saw only one player sprite once the stage began (2P mode picked), no input skipped the scene, A+B+C+Start did nothing; digests of bundles 0-599 and 0-1199 logged, no check-word line
- **Verdict:** doesn't
- **Raw data:** Farkus's Saturn helper log (not posted)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7708448272)

### 2026-12-13: Does Cho Aniki 2P co-op work online? (offline checks)

- **Ran on:** Emulator (Mednafen offline probe)
- **Result:** Own 2P co-op via title menu item 2, pad 2 plays Benten; 320 in all 9 states, title about 20 s after power-on; hook code 2,132/3,576 B, bss 176/4,096 B; canary 0x06003200-0x0600FC00 clean through stage 1, the boss and a continue, deepest stack write 0x0600FD00; match id 11659EE9; test_cho 27 OK, prove_fail 32/32, 559 helper tests OK; offline probe plays 2P stage 1, release disc boots to switchboard screen; release path and online patch not yet run on rig
- **Verdict:** unclear
- **Raw data:** branch cho-aniki 7ee8b6a
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7684004974)
