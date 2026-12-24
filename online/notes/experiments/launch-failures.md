# Launch: starts that end in the BIOS CD player

**Question:** Why do some discs drop to the CD player after GO?

**Verdict:** Found: the CD answer was read too early; new read works.

**Setup:** The disc's own start code on a MiSTer and on real Saturns.

**Read this first:** The relay disc of Virtual-On failed about 60% of starts on the MiSTer and waiting did **not** cure it.

## Runs, newest first

### 2026-12-23: Which wait after CMOK cures the failing launch read (discs W, O, W8 vs K)?

- **Ran on:** MiSTer, hosting, scripted second player, no Aether, 3-5 starts per disc
- **Result:** W (256 turns): 5 of 5 started, launch line at 0.24 s, LOADING to HELLO 16.9 s. K run right after W: 3 of 3 failed (8 of 8 over both sets). O (wait_bits out of line, no wait added): 3 of 3 started. W8 (8 turns): 3 of 3 started. Instruction counts between CMOK and answer: K 5, O 8, W8 60, W 770; so 8 enough, 5 not. Cause confirmed: old launch read looks too soon after CMOK. Keep 256. Launch line cell=00200000 normal without Aether guard. One machine, scripted second player.
- **Verdict:** works
- **Raw data:** claude/x1-test-discs (bomberman-7-W, -8-W8, -9-O)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7982449984) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7981186482) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7981261588)

### 2026-12-23: Does the test disc D (cover clean-up) start and read the cover on the rig?

- **Ran on:** 2 Beetle consoles
- **Result:** Met in the lobby, started and played 80 s; cover read whole in 49 frames (disc C: 50); no clean-up step failed; 600-run digest equal on both. Patch applies with two BPS readers. No MiSTer or Saturn had run D yet.
- **Verdict:** works
- **Raw data:** claude/x1-test-discs, bomberman-6-D.bps, source claude/x1-test-builds-d
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7979120458)

### 2026-12-23: Which test disc cures the Saturn Bomberman launch failure (cover read vs launch read)?

- **Ran on:** MiSTer, hosting, scripted second player, no Aether, 5 starts per disc
- **Result:** Control published v0.16: 4 of 5 started, LOADING to HELLO 33.6 s. Disc 0: 10 starts 10 failures, about 34 s. K (no cover read, old launch read): failed 5 of 5, 17.0 s. 1 and N: started 5 of 5, 34.0 s, longest sector wait 29-30 fields, cover read failed every time (CR 0000 0000 0000 0000, HIRQ 0FC5). X and D: started 5 of 5, 17.0 s, longest sector wait 8 fields. In all 20 good starts no FAILED TRY, early zeros 0. Cover is not the cause (K fails without it); the new launch read cures it. Late answers not ruled out since the counter samples after wait_bits returns. C not run.
- **Verdict:** works
- **Raw data:** branch claude/x1-test-discs, online/testdiscs
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7980185306)

### 2026-12-23: Why does the new boot-chain launch fail, and which read fix works?

- **Ran on:** MiSTer (ours) with Farkus's test discs
- **Result:** Old launch read (discs 0 and K) failed 15 of 15; new read (1, N, X, D) started 20 of 20. Cover read is not the cause but fails every time and costs 17 s (34 -> 17 s). Cause confirmed: the old read samples the CD answer too soon after CMOK (5 instructions; 8 are enough): disc W (256-turn wait only) 5/5, O 3/3, W8 3/3, K 0/8. Published v0.16 drops to the CD player in about 2 of 15 starts. Not explained: Virtual-On and v0.16's occasional drop.
- **Verdict:** works (cause found)
- **Raw data:** branch claude/x1-test-discs
- **Source:** R11's private notes: aether online plan

### 2026-12-22: Does the failing Saturn Bomberman launch build (4cb70148) fail on a MiSTer?

- **Ran on:** MiSTer, scripted second player, no Aether guard
- **Result:** Failed after GO in 10 of 10 starts: disc loads, both sides say GO, 0 packets, ends in the BIOS CD player. Which step gave up not known (no CR1-CR4 or HIRQ). No known-good control run yet; an older own-boot Bomberman started 10 of 10 on the same machine earlier that day.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7977081119)

### 2026-12-22: Can a CD block that answers late explain the launch failure?

- **Ran on:** Simulation, real binaries in an SH-2 interpreter against a small CD block model
- **Result:** Answer read as zeros for a few instructions after CMOK: cover read stands up to 14 instructions and fails from 16; launch read in the failing build the same, 14 and 16; the disc's loader that works on hardware stands up to 26 and fails from 27. One delay of 16 to 26 instructions would give all three. Model only, unconfirmed.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7975879175)

### 2026-12-22: Where does the X1 own-boot launch fail on Farkus's two real Saturns?

- **Ran on:** 2 real Saturns with a Satiator, own boot files
- **Result:** Stops at launch.c's read of the game's IP: the first CD read after GO, about 5 s after the disc's HELLO. Own boot files never send 0401; before each stage's first play they send an abort (0x7500) and a full selector reset (0x48FC). The old launcher has 0401 (read from disassembly, not traced) and discs with it start on the same Saturns. Cause still open; raw CR1-CR4 and HIRQ logging added for the next run. On two Beetle consoles every stage reads "paused, data flag on" before its first command.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7970924129)

### 2026-12-22: Does waiting after CMOK before reading the CD answer fix Virtual-On's relay-disc failure on the MiSTer?

- **Ran on:** MiSTer, Virtual-On relay disc on its original loader
- **Result:** Corrects the earlier "answer read too early" lead: with a 256-turn wait between CMOK and the answer, 21 of 23 starts failed; without it, 8 of 11. With the wait the stuck command's answer is no longer zeros (0000 4101 0100 00A6) and the one good start got the same answer; EFLS still never comes, so the zeros were a symptom. New clue before the loader's first command (initialise with reset 0401): 14 failures had CR1 status 00, FAD 166, drive busy with no data flag; 1 good start had data flag 80 on, FAD 167, drive already delivering data. Hypothesis from one good start: the reset lands while the drive is starting a read of sector 16.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966109749) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7968647870)

### 2026-12-22: Why does Virtual-On's relay disc with its original loader drop to the BIOS CD player after GO on a MiSTer?

- **Ran on:** MiSTer
- **Result:** About 60% of starts fail. Loader instrumented: in 11 starts, all 8 failures stopped at the same step: Change Directory (root) sees CMOK, the answer read is all zeros (CR1 and CR2 both 0000) taken as success, then EFLS never comes and it times out. None of the 8 was a WAIT, reject or CMOK timeout. Whether the early read causes it or is a symptom, and whether a real Saturn does this, unknown. Test with only a wait after CMOK was started.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966109749)

### 2026-12-22: Does the X1 own-boot chain start games on real Saturns?

- **Ran on:** 2 real Saturns (one Japanese, Satiator FW163), launched from an Aether room, guard present and sealed; kit from 4cec516
- **Result:** No game starts: Saturn Bomberman twice, Burning Rangers once, with the released helper and the branch helper, same result. LOADING to HELLO 33-36 s, HELLO ver 5 with the right disc id on both, seats given, both say GO; then 0 packets and 26.0-26.4 s after GO the host's Saturn says HELLO as the Aether menu again (licence screen, normal return colours; game screens never appear). The return to the room works every time. The emulator pair passes it. Candidate cause: two CD read fixes (cdread.c waits in display fields, resends a WAIT answer, retries a failed read up to 3 times) missing from this branch; not tested.
- **Verdict:** doesn't
- **Raw data:** branch claude/x1-boot-chain (4cb701483)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965491766) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965649802)

### 2026-12-22: Does the x1 boot-chain build start games on real Saturns?

- **Ran on:** 2 real Saturns (Farkus's), kit 4cec516
- **Result:** Starts no game (back to Aether 26 s after GO). Likely cause: missing CD-read fixes 9836098a4 + 60d42fc69 (own-boot Bomberman 51e0d6c6 with them ran on a real Saturn on 12-18).
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan

### 2026-12-18: Does own-boot Saturn Bomberman launch from Aether with the guard sealed on a real Saturn?

- **Ran on:** 1 real Saturn (Farkus's second Saturn), session 9BA861C3, disc 51e0d6c6 built at d19ab30de
- **Result:** Ran at 60 fps. That build contains the two CD read fixes (9836098a4, 60d42fc69) which claude/x1-boot-chain lacks.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965725433)

### 2026-12-17: Do own-boot discs launch on a MiSTer?

- **Ran on:** MiSTer (no guard) and Mac emulator
- **Result:** Own-boot discs reached the room and said GO, then every launch failed: Garegga 3 of 3, Bomberman 2 of 2, 0 lockstep frames; they landed in the BIOS CD player. Mac emulator launched the same discs. With the first CD read fix the MiSTer launched and played (2 runs, 0 desyncs). Drive behaviour never confirmed. Also: a CD command's answer registers read as zeros when read within a few instructions of CMOK on the MiSTer; waiting 8 loop turns fixed it, 256 used.
- **Verdict:** works
- **Raw data:** branch claude/remake-friday (2f18f493; fixes 9836098a4, 60d42fc69)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965649802)
- **Second record of this run:** Own-boot discs boot to the lobby and room but after GO the launch fell to the BIOS CD player (MiSTer 5 of 5). Guess: fixed spin timeouts in cdread.c. Fix in b4f836a21 (frame-timed waits, busy resend, retries): all Beetle proofs pass; MiSTer launch after 4.5 min works (2 runs, 0 desyncs). (R11's private notes: aether online plan)

### 2026-12-13: Why did the Three Dirty Dwarves launch drop the call on real hardware?

- **Ran on:** 1 real Saturn (Rudger's Saturn), main 71559a1 disc
- **Result:** LOADING at 05:30:44, no byte from the Saturn after that (no reattach HELLO, no IGR-diag line), DreamPi logged NO CARRIER at 05:31:18 (34.7 s later), redial at 05:32 connected and played fine; every other game's launch kept the call that night; suspected IP-tail loader / RAM clear before the switchboard (Keriotosse has same pattern, not yet run on hardware)
- **Verdict:** doesn't
- **Raw data:** Rudger's Saturn helper log (not posted)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7689125760) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7689596788)

### 2026-12-10: Why could Farkus's Saturn not load the SBLINK test disc?

- **Ran on:** 1 real Saturn (Farkus's), card swap
- **Result:** Root cause: card /aether/LIBRARY.IDX had no SBLINK entry; after adding only that entry it loaded; the menu had rewritten LIBRARY.IDX that day and still left SBLINK out (being root-caused separately); corrects the earlier lead
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7589941347) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587307801)

### 2026-12-10: Can Farkus's Saturn load the div-4 SBLINK test disc (4C4E4B54)?

- **Ran on:** 1 real Saturn (Farkus's), card swap pending
- **Result:** Failed: 13:04:21 LOADING 4C4E4B54 the Saturn cannot load it, and at 12:56:59 not in our online folder; suspected card LIBRARY.IDX has no SBLINK entry; not yet confirmed
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587149335) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587307801)
