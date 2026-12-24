# Desync: Blast Chamber

**Question:** Why do two consoles differ with equal input?

**Verdict:** Unclear: one cause ruled out, frame 2728 unexplained.

**Setup:** Logs of the sessions of 2026-12-18 and rig runs.

**Read this first:** The save fetch was first named as the cause and later taken back.

## Runs, newest first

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
