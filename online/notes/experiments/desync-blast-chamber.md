# Desync: Blast Chamber

**Question:** Why do two consoles differ with equal input?

**Verdict:** A likely cause is shown on the emulator, and the release's discs no longer have it. Not proven for the evening of 2026-12-18.

**Setup:** Logs of the sessions of 2026-12-18 and rig runs.

**Read this first:** Between the opening and the title the game looks at the console's own backup memory and asks a question if it is full or unusable. If a console starts without the shared save, it looks at its *own* memory: one shows the question, the other the title, with the same buttons. Until 2026-12-20 (`9852c329a`) the disc's start program left the shared save out whenever fetching it failed. **Not explained:** why the 12-18 checks differed by 7 at frame 4, whether a fetch failed that evening, and why the fourth session was clean.

## Runs, newest first

### 2026-12-24: Does the current version stay in step through whole matches on unequal consoles?

- **Ran on:** Emulator, two consoles, rig build of `claude/release-0.3b7` 369c47ca8, scripted buttons; an empty shared save on both, a full or unformatted backup memory on one
- **Result:** 0 differing checks in all 15 runs to step 6,000 (12 runs) or 9,500 (3 runs). Varied: drive 300 to 800 ms slower on either side, 30 to 40% of messages held back, other processor timing, one console late at the title, a 110 ms line. In six runs both memories were compared every 250 steps, 183 pairs: from step 750 on they were equal except for up to 14 bytes the opening movie left behind (gone after the next movie) and the area 0x060C0000-0x060DFFFF, taken to be drawing lists by its address. In one of the runs that area was equal too. So no sign that the second processor changes the game.
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/blast-split-2026-12-24` on R11's Mac (`summary.txt`, pictures, scripts; the memory copies are deleted)
- **Source:** this log

### 2026-12-24: Can the December 18 version split with equal buttons?

- **Ran on:** Emulator, two consoles, rig build of `646bdc2bc` (disc v0.1) and of the release
- **Result:** Yes, if a console has no shared save and the two backup memories differ. One stood at "Games may not be saved under these conditions. Do you still wish to start the game?" while the other was at the title and then in a match; 971 of 1,125 checks differed, the first at step 556. With unformatted memory and A pressed, that console stopped taking steps. The release's hook splits the same way when the shared save is left out (first at step 632), so the cure is in the start program, which now always leaves one. With an empty shared save on both, nothing differed, whatever was in the memories. **Without effect on the checks:** one console late, unequal skipping of the openings, a slower drive, a poor line: 0 differing checks in 15 runs of 1,400 to 6,000 steps. The difference of 7 at frame 4 was not reproduced in 24 combinations of memory and buttons.
- **Verdict:** a likely cause; not proven for 12-18
- **Raw data:** as above; `look1.png` and `look3.png` show both screens
- **Source:** this log

### 2026-12-23: Do the 12-18 helper logs show a failed save fetch that explains the Blast Chamber desync from frame 4? (log reading; Rudger's side later corrects)

- **Ran on:** Helper logs of 12-18 (real Saturns)
- **Result:** SAVE_PUT for the host's save was none at all five Blast Chamber starts (four as host) in the other player's log and on Farkus's side; no 'the host's save is here' line exists for any Blast Chamber session (the only one in Farkus's log is another game on 12-16, 1,904 bytes). Rudger's side then corrected: with SAVE_PUT none the empty save IS shared and every console answers alike, so the none lines count against the cause; the cause needs a failed fetch on one console, which the logs do not show either way. Rig run (v0.1 with one console late to the title, addresses recorded at arming, runs 1-8 and through a match) not yet done. Hook-code reading only: the menu frame count does not explain the 7; a second-CPU suspect (11 functions) is unproven, and a one-console rig A/B stayed equal through 5,400 runs including a match.
- **Verdict:** unclear
- **Raw data:** helper logs of the 12-18 sessions; no file named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994204822) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994365167) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993911666) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993991788)

### 2026-12-23: Does Blast Chamber's split (frame 4 sessions, frame 2728) have a save-block cause?

- **Ran on:** Emulator rig and 12-18 logs
- **Result:** Blast Chamber v0.1 split on 12-18: one candidate (launcher skipped the shared save block) counted against by the logs: SAVE_PUT 'none' at all five starts. Frame-2728 split still open (suspect: the match uses both CPUs). Farkus's side to run the rig.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan

### 2026-12-18: Did the Blast Chamber 12-18 divergence show on screen, and why did one console go silent? (confirms and corrects the 12-23 note)

- **Ran on:** 2 real Saturns, 12-18 sessions
- **Result:** Other player reset only at the end, after the two consoles were visibly out of sync, so the differing checks were a real divergence on screen and that player's three line falls (17 to 27 s after last byte) were resets that followed. Farkus's console went silent twice with its line up (runs 4065 of 4074, 857 of 876): Farkus's console reached the title while the other was still booting and Farkus's user then left with A+B+C+Start, so the silence was a leave that neither helper logged. Being reproduced with one console late to the title.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993540597) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993599994) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993652890) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993701014)

### 2026-12-18: Did Blast Chamber v0.1 really desync on 12-18 between a PC helper and a DreamPi (equal inputs)?

- **Ran on:** 2 real Saturns, public internet, one PC helper and one DreamPi (helper logs of the 12-18 evening, read 12-23)
- **Result:** Check values differed with equal inputs; only the host's helper said so. Session 25D8F10F: desyncs 239, first at frame 2728 (values 29 and 53), match at 20 runs/s. CB256DA7: desyncs 642, first at frame 4 (14 and 9). 4850C2AF: desyncs 210, first at frame 4 (56 and 63). 35275E25 hosted on Farkus's side: 0 in 7,763 frames, whole match included. Every bundle digest equal (23 of 23 windows, 229 of 229 across all games), 0 go-backs, 0 drops, 0 rx errors, 0 bad packets. In 25D8F10F 4 checks differ after 2728, then at least 50 agree, then all differ from a frame between 3046 and 3246; stalls did not move from 1997 to 3440. At frame 4 values differ by 7 both times, which a menu frame count of 3 vs 4 would give; unconfirmed. Which part differed not known. Same log: Megamix return lost the call (no byte for 45.5 s after the reset) vs 22.6 s on the other console; Burning Rangers v0.2 0 desyncs in 10,334 frames; Saturn Bomberman 2 consoles 22.5 min, one Saturn went silent at run 76606 then no byte for 22 s (reset or freeze unknown); seat holds 2 min six times, 240 s eight times.
- **Verdict:** doesn't
- **Raw data:** helper logs of the 12-18 sessions (session ids above); no file named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993540597)
