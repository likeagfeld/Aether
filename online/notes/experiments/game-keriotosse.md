# Game: Keriotosse

**Question:** Does it work from the retail disc, and why were its level pictures garbled?

**Verdict:** Works; pictures fixed on the emulator, not yet seen on hardware.

**Setup:** PC comparison, emulator, one user's report.

**Read this first:** A level that stays garbled without coming from level 9 was never reproduced.

## Runs, newest first

### 2026-12-23: Is the Keriotosse level-picture fix good?

- **Ran on:** Emulator, online build
- **Result:** Level select stops right: without fix 50 of 67 (level 9 wrong 17 of 17 times), half-loaded pictures seen 100; with fix 67 of 67, 0; slow drive 35 of 35, 0; two consoles then match 35 of 35 both, 0; two consoles with slow drive on one 35 of 35 both, 0; game-state checks never differed: 1,668 and 1,360 compared; all 153 patched addresses match retail; 57 tests pass, 97 deliberate breaks caught; mkonline disc left on one press, back in room after 10.5 s (scripted second player, stayed in opening movie); mixing old and new disc not tested
- **Verdict:** works
- **Raw data:** claude/ker-stage-integration 3465a89ce; Track 01 md5 fb20fbf12688f779e8cd5c335b00b4cc
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8000798763) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8003034724)

### 2026-12-23: Why are Keriotosse level-select pictures garbled?

- **Ran on:** Emulator (slow drive); real Saturn report from Farkus's user
- **Result:** Farkus's user saw garbled level pictures on a real Saturn too (levels not remembered); Rudger's emulator runs showed only level 9 garbled; on an emulator with a slow drive level 9's noise stays about two seconds after moving off it so the next level looks garbled too
- **Verdict:** unclear (cause found for emulator only)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996173534) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996189707) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996881604)

### 2026-12-23: Does the Keriotosse intro skip work, and does it run at retail pace?

- **Ran on:** 2 Beetle consoles, rig
- **Result:** Second seat's Start: both leave at 315 (2,104 runs, 521 checks); first seat's Start then a whole match: 3,042 runs, 756 checks, 11 of 11 screens equal after intro; nobody presses: both leave at 5,058 (8,394 runs, 2,094 checks); 0 desyncs in all. Found and fixed: with nobody pressing, the console whose intro ended first failed the check until the other's ended. Intro runs at retail pace: 10,390 fields vs retail 10,404. Not run: Saturn, more than two consoles, endings.
- **Verdict:** works
- **Raw data:** branch claude/movie-skip-keriotosse d7690b98
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7984986431)

### 2026-12-16: Are the level pictures in Keriotosse's VS level selector garbled on a real Saturn?

- **Ran on:** 1 real Saturn (Rudger's user saw it about a week before 12-23)
- **Result:** Garbled pictures on more than one level, and they stayed garbled after moving away and back. Known: level 9 (GAME9) has no picture in STAGE.SPR so it reads past the last one and shows noise (cosmetic). Why other levels were garbled too is open; being reproduced on an emulator on a disc from that week and on x1, no result yet.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7995662628)

### 2026-12-13: Does Keriotosse 4P built on the retail Redump image work, and does its boot write hit the guard cells?

- **Ran on:** Emulator (Mednafen, offline only), JP BIOS 1.01 and US BIOS 1.00
- **Result:** Built match id C1D6678E (hook 9,640 / 22,416 B, IP-tail boot 288 B); test_k4p 42/42, prove_fail 53/53, test_igr_ranges + test_lsnet 35/35; Mednafen: title, VS select with all 21 characters, stage select, a 4-fighter GAME2 match and GAME9; the retail AIP writes 22 longs through the pointer at 0x06000260 which is 0x06000D00 on both BIOSes (measured), a full-word diff of 0x06000000-0x06000FFF before and after shows no change at the guard cells; not tested online, on rig, MiSTer or hardware, nor with the guard installed in a real launch
- **Verdict:** unclear
- **Raw data:** branch keriotosse-retail 0edb92b
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7671218546) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7674205409) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7672279205)

### 2026-12-12: Can Keriotosse run on the vanilla Redump image instead of the earlier K10a build?

- **Ran on:** PC read-only comparison, Mednafen phases
- **Result:** Redump Keriotosse (Japan) T-30306G Track 01 md5 dbad4a2f0025e096b9b1033c0fe44d8e; K10a vs retail: 66 of 67 files byte-identical at the same LBAs, kernel differs only in the 3 pool words already repointed (0x060040A4, 0x060042E0, 0x060042FC); all 145 orig-verified RAM patches find their original bytes on retail; cdda table matches the retail cue 100/100; clock 320 in every captured Mednafen phase, no 352 trap; build plan agreed, not yet built
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7662407361)

### 2026-12-10: Does the Keriotosse hook build and does its probe build differ?

- **Ran on:** PC build
- **Result:** At 13622bb Keriotosse could not make its disc (ls_vbl.h ISR put at 0x060F6000 where mkker4 required K10a's ISR); PROBE=1 gives a byte-identical hook.bin (393b9618), so no lag-probe code in it; fixed on main by mkker4 checking _hook_start
- **Verdict:** works
- **Raw data:** branch main 2c536ec
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7607899058) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7609459361)
