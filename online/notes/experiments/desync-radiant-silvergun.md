# Desync: Radiant Silvergun

**Question:** Does a slower CD drive on one console split the game?

**Verdict:** Yes; fixed on the emulator, not tried on hardware.

**Setup:** Two emulated consoles, one with a slower drive.

## Runs, newest first

### 2026-12-24: Does Rudger's side reproduce the Radiant Silvergun split and confirm the fix?

- **Ran on:** Two emulated consoles, same hook b8995b67e, test tool models (not real helpers)
- **Result:** Old hook splits where Farkus says whichever console has the slow drive: state at step 1,106, checks from 1,120; new hook 0 differing checks; also 0 with delay raised and lowered in mid-game, separate changing delay per player as in Per player, either player gone in the middle of the drive wait, a watcher with a slow drive, random drive times on a bad line, all of Stage Select's stages; rig/twocon.py as committed drops the drive bits from the pads so the wait never ends (copy used in runs not committed)
- **Verdict:** works (emulator)
- **Raw data:** claude/fix-radiant-silvergun; rig/twocon.py
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8026051957)

### 2026-12-24: Does the Radiant Silvergun drive-check gate fix stop the desync (Farkus review)?

- **Ran on:** Two Beetle emulator consoles, rig build, fixed delay 3, each seat slow in turn
- **Result:** Without the gate 4 of 350 checks differ from run 1,120 and the held state from run 1,107; with it 5,000 runs, 1,250 checks, 0 desyncs; delay changed 16 times (3 to 7 and back, 8 around the title's gate and 7 around one in play): 5,000 runs, 1,250 checks, 0 desyncs both times; leave before the gate: the one that stays passes the title and plays on to run 1,500, 0 desyncs; Adaptive and Per player through real helpers not run; runner on the release line: 44 tests in the game's folder, common 251, 52 mutations, all green
- **Verdict:** works (emulator)
- **Raw data:** claude/fix-radiant-silvergun b8995b67e then ce006245b
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024931653) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8025994950)

### 2026-12-24: Does Radiant Silvergun desync, and does Farkus's hook fix remove it?

- **Ran on:** Farkus's side runs (type not stated)
- **Result:** Control splits at run 1,107; with the fix 5,000 runs clean; Blast Chamber 3D pad in analog mode (retail game's two pad checks before first movie) also has a fix in review
- **Verdict:** works (fix reported)
- **Raw data:** claude/fix-radiant-silvergun (named for review)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024522269) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024549870)

### 2026-12-23: Does the drive-gate bit survive a player leaving, and does a one-step Start end the game?

- **Ran on:** Helper's own code run on a Mac (LsRelay, LsFeed), host build
- **Result:** With a seat going dead the bundles go from 0001 0001 to 0001 0000 (helper fills 0x0000, not LS_PAD_ABSENT), so the DRIVE_UP bit is lost for good and the next gate never opens for the remaining player. LsFeed with a single step holding the sword plus Start sets leaving and ends the game for the host; the published disc has the same. Hook builds, test_rsg 31 (5 skipped).
- **Verdict:** doesn't
- **Raw data:** branch claude/rsg-drive-gate 49d8114e4
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7987694570)

### 2026-12-23: Does the proposed Silvergun drive-gate fix hold on a bad line?

- **Ran on:** 2 Beetle consoles, rig, delay 3, 110 ms, 30% of fields sent nothing, one drive 150 ms slower, --hold
- **Result:** 6,001 steps compared, 1,501 checks, 0 desyncs; steps equal from run 262 on. Passes of play held (runs 2,960-6,001): 2,179 each seat, of those 2 fields or longer 1,362 and 1,389. A+B+C presses 63 and 62 and Start presses 32 and 30, all in held passes, nobody left by itself. Real A+B+C+Start left within 2 fields (seat 1) and 1 field (seat 2). Holding all four for one field: 302 taps, 223 in a held pass, nobody left; for two fields both consoles left at the first tap (Start 2 fields before letting go of the sword leaves the game). 36 B free main, 76 .text2; 31 tests, 44 mutations caught.
- **Verdict:** works
- **Raw data:** branch claude/rsg-drive-gate 49d8114e4
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7987589077)

### 2026-12-23: Does Radiant Silvergun split when one console's CD drive is slower?

- **Ran on:** 2 Beetle consoles, rig, twocon.py --hold
- **Result:** On the approved build with a bad line: split at the title (run 1,104), stays split into the stage; at run 3,400 scores differ. Cause: title waits until its own CD drive stands still. Good line with one console's seeks 400 ms slower: splits at run 1,107; without the slower drive 1,301 steps equal. Older than the movie work: hook 5ce751dd5 splits at the same run. 13 places in stages wait this way, only the title forced. Published disc feed v0.10 has the same wait, taken as affected, not run on that exact build.
- **Verdict:** doesn't
- **Raw data:** branch claude/rsg-drive-gate
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7987589077)

### 2026-12-23: Do Radiant Silvergun, Virtua Fighter 2 and other games desync when consoles' drives differ or a save is staged?

- **Ran on:** Emulator rig, reading and runs
- **Result:** Silvergun title and 13 stage scenes wait for each console's own CD drive to stand still -> desync with unequal drives (fix claude/rsg-drive-gate, one must-fix left); one A+B+C+Start step ends the game and the sword is A+B+C with Start = pause. Virtua Fighter 2 save risk: with a host save staged the boot reads the save twice and the second read fails (fix claude/vf2-save 4deb90364, 5-10 min emulator test booked). Leads: Saturn Bomberman and Guardian Force wait on their own drive; others unknown.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan
