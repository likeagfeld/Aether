# Games: room for our code in each disc

**Question:** How many bytes are left in each game's patch?

**Verdict:** Tight in Blast Chamber, Cho Aniki, Guardian Heroes, Megamix, Oasis.

**Setup:** Trial builds, never run.

## Runs, newest first

### 2026-12-23: Which tight hooks fit after leave-flag-agree and how many bytes are free?

- **Ran on:** Scratch merge, built not run
- **Result:** Cho Aniki 12 over, fixed by a 32-bit pressed value: 92 free (about 104 bytes saved). Guardian Heroes 336 bytes freed by moving next_bundle to .text2 (440 free in RAM; limited by BUP_CHK.BIN's last sector); tail 336 free, .text2 104 free. Blast Chamber 20 over, fixed to 0 free in Farkus's merge (about 16 free in Rudger's), rig build still 4 over. Three Dirty Dwarves lost A+B+C+Start leave because its watch tested the wrong buttons (its own pad format 0x00F0 vs 0x0F00). Guardian Heroes file-move: 9 host tests pass, Track 01 has 148 usable sectors after its last file, move needs 4; boot with the file moved not tested.
- **Verdict:** works
- **Raw data:** branches claude/leave-flag-agree be08a1063, claude/gh-file-move 3a56101e0
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993068948) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993161349) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993712989)

### 2026-12-22: How many bytes are left in each game's hook with the movie call (C), record (R) and bounded loops (U) options?

- **Ran on:** Build and link only, no run
- **Result:** Bytes free per game and option set, main block / .text2: Blast Chamber C+U -16/24, C+R+U -64/24; Burning Rangers (this branch) all options 156/424; Guardian Heroes C+R+U -48/704; Legend of Oasis none 8/240, C+R+U -128/156; Cho Aniki none 84, C+R+U -112 (no .text2); Saturn Bomberman old layout C+R+U -141/44, on claude/x1-boot-chain 6,064/464. U costs 68-80 B. Moved layouts linked for size only.
- **Verdict:** works
- **Raw data:** table in the comment, branch claude/sync-fixes
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973704099)
