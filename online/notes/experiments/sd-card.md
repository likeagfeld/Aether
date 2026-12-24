# Tools: the SD card and the menu

**Question:** What happens when the card is slow, silent or loses power?

**Verdict:** Works with the newer menu; one hang unexplained.

**Setup:** Real card, fake card, models.

## Runs, newest first

### 2026-12-24: Does the menu with the drive table (menu-drives) behave the same with the fake Satiator, and run without one?

- **Ran on:** Emulator with fake Satiator (not a real Saturn)
- **Result:** 140 of 142 menu tests pass (test_lgpace and test_pgscost fail the same way without it); 3 offline starts and 3 room games all came back; menu without a Satiator runs in emulator: online in 23 s, two different games in a row from the same room; cost 305 bytes in the menu
- **Verdict:** works (emulator)
- **Raw data:** claude/menu-drives 272d0242d
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8020413910) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015619547)

### 2026-12-23: Does the menu stop asking a silent SD card (one rule for all Online card reads)?

- **Ran on:** Host tests (model), no emulator or Saturn
- **Result:** Five rooms with other games listed one after another on a silent card gave 5 timeouts before, now 1. Found: titles blanked by an unanswered read stayed blank after the card answered; fixed. test_onnet 961, test_onui 702, test_hang1 341, test_ongeom 30, test_uifont 2956, test_stall 1536; 57 mutations all caught. Merge of the branches: 11 host tests pass, ONLINE.BIN 61,804 B with 21,572 B free of 90,112. Cost of the rule: a card that fails once leaves a player-asked read (LOAD, Host online, Change game) refused until something else asks. Card read paths for TERMS.TXT and ONLINE.INI read only, not tested.
- **Verdict:** unclear
- **Raw data:** branches claude/menu-room-fixes e1cf25a, claude/menu-merge 6106c5e
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7989750200) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990016013)

### 2026-12-22: Does the Beta 6 menu hang entering the lobby?

- **Ran on:** 1 real Saturn, Beta 6 menu
- **Result:** HANG screen three times in a row (three card timeouts, last command a path upload, then CARD BUSY and HANG again), gone after a reboot. Same pattern seen once on Dec 3. Cause unknown; no work started.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965491766)

### 2026-12-22: Does saving a whole card scan survive a power cut?

- **Ran on:** Linux container, fake card of 480 games, host test (test_libupd 6,888 checks)
- **Result:** Power cut at each of 29 steps of the whole scan's save: 26 kept the old index, 2 had the new one, 1 had only a complete .NEW; none bad, each recovered at the next start-up. Whole scan saved so next start-up is quick; added game, removed disc set and replaced 480 games all handled. Limit: if a titled game can never be read on the console the card is scanned whole at every start-up. C# tests only partly run (libSkiaSharp missing). Start-up timing on a Saturn not done.
- **Verdict:** works
- **Raw data:** branch claude/cm-fixes (78895100b)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7962747979)

### 2026-12-17: How much does skipping the library rescan on return to the room save?

- **Ran on:** Fake Satiator in the Mac Beetle rig, 2-folder fixture card
- **Result:** 18 card path commands instead of 29 and 0 folders checked instead of 2 (real cards would save more). The loading-screen saving (up to 216 V-blanks, minimum 270 to 54) comes from constants and was not measured. Not run in an emulator or on hardware.
- **Verdict:** works
- **Raw data:** branch claude/return-no-rescan (5a6e8dd8e)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7807596974)

### 2026-12-13: Does a full card of discs fit in the ONLINE.MAN size cap?

- **Ran on:** PC / lab mode on real-Saturn link-test disc
- **Result:** With 25 discs the manifest was 4,120 B (Farkus's side) or 4,811 B (Rudger's side, disagreeing numbers) against the 4,096 B cap the disc reads; 16 discs made 2,779 B; ONLINE.MAN was not written on Rudger's Saturn's card, lab mode status 13, ONLINE.IDX written so rooms and launching fine; cap raised to 8,192 B on Aether side
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7685682512) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7686288000) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7686502380) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7686287662)

### 2026-12-07: What does the user notice in the first real-Saturn menu build of Aether's new controls, name entry and lobby?

- **Ran on:** 1 real Saturn, card build 20261207T152736Z
- **Result:** Controls bind: a ringing sound loops while waiting for a press (fixed later: one effect instead of 60 a second). Name grid much better but C=cancel odd, and typing/deleting briefly shows garbled characters. Lobby much cleaner but clicking your own name opens a popup hiding the lobby; room options should be inline rows. Also the 'DreamPi or PC didn't answer' spinner after a power cycle (DreamPi modem training took 22-24 s on 3 of 17 answers, longer than Aether's 30 s dial limit).
- **Verdict:** works (with defects)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
