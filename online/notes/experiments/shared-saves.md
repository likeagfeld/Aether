# Games: the host's save shared with the room

**Question:** Does sending the save work, and how long does it take?

**Verdict:** Works; large saves are slow (Virtua Fighter 2 about 50-70 s to GO). Packed saves work on the emulator, not timed on hardware.

**Setup:** Real Saturns for the times, emulator and helper tests for the rest.

## Runs, newest first

### 2026-12-24: Does the first new room program send the save packed, and never start a game without it?

- **Ran on:** Two emulators, made-up saves, updated Blast Chamber and Virtua Fighter 2 discs; first claude/shared-save alone, then merged in claude/room-screens
- **Result:** Virtua Fighter 2 11,468 B travels as 3,838 B, Blast Chamber 948 B as 278 and 307 B; an unchanged save is not sent up again. Save requests left unanswered on purpose: once, the guest asked again and started 3.3 s later; three times on the guest, it went back to the room and the host played on; three times on the host, the start was cancelled for both; one lost piece in the middle, the start took 7 s instead of 3-4. Both consoles' own save files unchanged after all 10 starts. These times are not a real modem's
- **Verdict:** works (emulator only; packing on a real Saturn not timed)
- **Raw data:** \~/sblab/shared-save/results; claude/shared-save 66cb31a3
- **Source:** R11's own run

### 2026-12-23: How long does Start to GO take per game on 2 real Saturns, with shared saves?

- **Ran on:** 2 real Saturns, NetLink, public path, up = host HELLO to save up, down = guest's save-here to GO
- **Result:** Virtua Fighter 2 11,468 B: GO 68.7 / 69.1 s, up 24.2 s (473 B/s), down 20.6 s (557 B/s), asked at 60 s yes (at 68.7 s, 2 ms after FARKUS went in); Battle Garegga 5,364 B: GO 41.7-41.8 / 42.4-42.7 s, up 11.8 s (453), down 10.9-11.2 s (480-490); Death Tank Zwei 3,236 B: 35.6 / 35.1 s, up 7.5 s (433), down 6.5 s (497); Fighting Vipers 3,124 B: 36.7 / 36.6 s, up 7.6 s (410), down 6.5 s (481); Winter Heat 2,284 B: 29.9-33.6 / 32.9-33.9 s, up 5.5-5.6 s (410-417), down 4.3-4.5 s (504-528), 7.4 s when guest sent its own save first; same five with host no save: GO 22.8-25.1 s, guest 44.3 (VF2) and 29.1 (Winter Heat) where it sent its own save up; slowest 410 B/s; slow Bomberman start at 2:57 PM (40 s) was first Saturn's call dropping 2 s before start
- **Verdict:** works (slow)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015479674)

### 2026-12-23: Does the save-wait fix stop the room asking about a loaded player after a long shared-save transfer?

- **Ran on:** Emulator, 1 console and a scripted second player, Virtua Fighter 2
- **Result:** VF2 from load to game 71 s; second player in after 45 s and not asked about; save line at 60 s; before the fix the player was asked at 60 s; 7 test files pass, 20 of 20 breaks caught; wait itself no shorter; waits sized at 400 B/s: 117 s for VF2
- **Verdict:** works
- **Raw data:** claude/save-wait 865a6bdc9
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013413554)

### 2026-12-23: How long does the shared save take before GO in games with saves?

- **Ran on:** Emulator logs (line modelled on the modem)
- **Result:** Save sent and read back at about 450 bytes a second each way: Virtua Fighter 2 11,468 B 51 s; Battle Garegga 5,364 B 24 s; Death Tank Zwei 3,236 B 15 s; Fighting Vipers 3,124 B 14 s; Winter Heat 2,284 B 11 s; not measured on real Saturns; 450 B/s is about a third of what the line carries (Farkus)
- **Verdict:** works but slow
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7999994474) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8000300545)

### 2026-12-23: Does the Radiant Silvergun / Battle Garegga boot read device 1 after a good Read, and does the narrowed save stop still let a host save?

- **Ran on:** Host tests on built hooks plus retail boot code read (no emulator, no Saturn)
- **Result:** Silvergun boot (0x06043C6A) tries device 0 then 1 but stops at first good Read; Garegga reads device 1 only if device 0 failed and a cartridge reported a save; run on built hooks with a good save: one Read, device 0, host still saves; so f9481da would not have lost host saves but a later Read of device 1 would have; narrowed in e00f5f7: data goes only after a good Read, host writes end only on second Read of the save itself; sequence test (good Read, then device 1, then save) fails on f9481da for these 2 games and passes now; free bytes 100 Silvergun, 224 Garegga
- **Verdict:** works
- **Raw data:** claude/guest-saves e00f5f7
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996881604) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996978769)

### 2026-12-23: Does the guest-saves hook branch keep a guest's own save safe across all 22 hooks?

- **Ran on:** Host tests in toolchain container, no emulator, no Saturn (Farkus's side review)
- **Result:** 22 of 22 hook builds ok on f9481da and 2f2f48c; 60 hook-save tests pass; reverting only the hook line fails the guest test in 11 of 11 games; Rudger's 24 mutations all caught, Farkus's own 36 key-line mutations: tests catch 29, 7 survive; 11 unlisted hooks byte-identical (11 of 11); 121 added cases: guest saves after a drop leaves own file unchanged 11 of 11 on new hook, replaced 11 of 11 on old hook; old hook Delete after a drop also deleted real file; switchboard save tests did not compile on Linux so bupraw mutations all read as caught, with -D_POSIX_C_SOURCE=200809L all 15 pass and 8 caught, 1 Farkus mutation survives; found Fighting Vipers still replaced guest file at merge with leave-in-loads; Silvergun/Garegga stop too broad (host writes nothing after good Read then Read of device 1)
- **Verdict:** works, with 3 changes asked
- **Raw data:** branch claude/guest-saves f9481da, claude/leave-in-loads
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996055365)

### 2026-12-23: Do the guest-saves hook changes stop a guest losing their own save after a dropped call?

- **Ran on:** Small SH-2 interpreter with a fake backup RAM running the real built hooks
- **Result:** Guest, host, solo and warm reset with a leftover block: every guest case fails on the old hook, passes on the new; 24 mutations caught. Drop simulated by clearing the hook's seats, not by a lost carrier. After merging, Blast Chamber has 4 bytes left and Megamix 12. Host file switchboard can't read was shared as no save and replaced by a fresh one; fixed (switchboard.bin +144 bytes); lost-copy case still open (guest has the save, host does not). Not run on an emulator or Saturn.
- **Verdict:** works
- **Raw data:** branch claude/guest-saves f9481da (on claude/x1-boot-chain 2f2f48c)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7991436956)

### 2026-12-23: Is the Virtua Fighter 2 save fix correct (replay of the boot's calls)?

- **Ran on:** Interpreter running the game's boot code, the hook and the BIOS save library
- **Result:** Old hook: the second read fails, the game deletes the file, loads defaults and writes them over the host's real file. New hook: host's backup RAM byte-identical. 14 tests replay the boot's calls (12 fail on the old code), 56 mutations caught, 640 bytes free. Also fixed: after a dropped call the guest's next save put the host's data over the guest's own online file. Not run on an emulator or a Saturn. Feed disc is aether_ready false so players were never offered it.
- **Verdict:** works
- **Raw data:** branch claude/vf2-save 4deb903
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990632703)

### 2026-12-23: Does Virtua Fighter 2 with a staged host save lose its save on the AO build?

- **Ran on:** Beetle rig, scratch kit
- **Result:** With a host save staged the game shows 'The Virtua Fighter 2 game data could not be read correctly. New data will be created.' and waits for Start. The boot reads the save twice (0x06004522, 0x0600460C); the hook drops the data after the first good read and the second answers 5 (result word 0x0609F888: 0 at field 1045, 5 at 1050). After it the game deletes, creates, writes; the write itself was not observed. Same on AO d56f850e. Later R11 confirmed by reading and replay.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990016222) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990136626)

### 2026-12-23: How long does a backup RAM write take and can a leave land inside it?

- **Ran on:** Beetle rig, internal backup RAM (no cartridge)
- **Result:** Virtua Fighter 2 file 11,432 bytes: 12,672 stores, 2 rig fields (12,569 + 103). Fighting Vipers 3,088 bytes: 3,456 and 3,460 stores, 1 field each. Cotton Boomerang 1,624 bytes: 1,856 stores, 1 field. Interrupt masking not provable (static only). Proof on Virtua Fighter 2 (--bup-slow 600:80, --press 600:8:300): write asked at field 1810, A+B+C+Start from 1819, call over by 1869, guard entered at 1870, file equals the 11,432-byte image; with the hold removed the guard is entered at 1831 inside the call with 0 stores. A write forced at a random step in Fighting Vipers and Cotton Boomerang does not return (PC 0x06000956, cause unconfirmed), so only VF2 shown. Real console write time and cartridge not measured.
- **Verdict:** works
- **Raw data:** branch claude/leave-in-loads 67c4464
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990016222)

### 2026-12-14: Does Rudger's Saturn's helper log confirm the Virtua Fighter 2 start-window cause?

- **Ran on:** 2 real Saturns, Rudger's Saturn side of the 18:45Z and 18:48Z runs
- **Result:** Start 2: session opens 18:45:36, 18:45:56 our Saturn did not take the START in 20 s, 18:45:59 SAVE_PUT 11,468 B arrived 3 s after the window closed (Rudger's Saturn still uploading its save); Start 3: 18:48:45 seat and host's save here (11468 bytes), 18:49:05 host cancelled the start, GO 0 refused: no such start pending, Rudger's Saturn's Saturn sat in the switchboard with no way out, needed a power cycle, call closed 18:52; repeats Farkus's side finding from the other console
- **Verdict:** works
- **Raw data:** Rudger's Saturn helper log (not posted); branch start-window 51c2112
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7710389380) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7711215085)

### 2026-12-14: Why does Virtua Fighter 2 start fail or drop a seat when the shared save is large?

- **Ran on:** 2 real Saturns (Rudger's Saturn, Farkus's Saturn), 18:45Z and 18:48Z
- **Result:** Start 3 (18:48): HELLO 18:48:20.99, SAVE_PUT 11468 B took 24 s (to 18:48:45.06), session opened then, Saturn downloads save in 100-byte SAVE pieces one round trip each, 18:49:05.07 ended did not take the START in 20 s, GO 0 refused 0.2 s late; Start 2 (18:45): Farkus's Saturn had no save, GO came 0.4 s later and lockstep ran, Rudger's Saturn dropped at 18:45:56.56 exactly 20.0 s after the session opened (18:45:36.53), so Farkus's Saturn played alone 70 s which looked like a desync; cause: LS_PENDING_S 20 s counts from t0 before the save download; applies to every game with a shared save; Rudger's Saturn log to confirm requested
- **Verdict:** works
- **Raw data:** the helper log of Farkus's Saturn (not posted)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7710311158)
