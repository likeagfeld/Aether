# Game: The Legend of Oasis

**Question:** What was tried with this game alone?

**Verdict:** Works; the "hang" of 2026-12-18 was players stopping.

**Setup:** The emulator and one real session.

## Runs, newest first

### 2026-12-22: Is the Legend of Oasis hook home (0x06002EF0-0x06002FFF, 272 bytes) free through a whole game?

- **Ran on:** 1 Beetle console, retail and built disc
- **Result:** 13 runs, 137,898 fields: after the BIOS clear nothing writes, reads or changes the bytes (file loads, 7 maps and 105 rooms, five bosses, save and load, attract movie, ending with credits); in three runs a pattern was pre-filled and stayed intact. Rooms, bosses, save screen and ending were forced by debug. Not covered: hardware, cartridge save, online session, start from Aether.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7975621319)

### 2026-12-22: Was the Legend of Oasis stop of Dec 18 a hang?

- **Ran on:** Memory of Rudger's user plus log
- **Result:** Corrects the hang reading: the user remembers the session ending because both decided to stop, and may have switched the Saturn off afterwards; nothing went wrong in play. Fits the log (stops mid-stream, no STALL, call drops 23 s later, no return). Not proof; the 12-21 Burning Rangers freeze remains the only known hang.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7961817214)

### 2026-12-18: Why did Legend of Oasis go silent at 23:51 ET on Dec 18 (session C8A75737)?

- **Ran on:** 2 real Saturns, NetLink, Legend of Oasis
- **Result:** Rudger's Saturn stopped first: at 04:51:04.6Z run 25421, 60 runs/s, 25,490 packets, 5-6 bundles in hand, 0 bad packets, 0 rx errors; two more packets up to run 25423, then nothing (1 B/s up, no STALL, stall count stays 32). Release stalled at frame 25435; Rudger's call hung up at 04:51:27.8Z with no BYE, never came back (room left 04:55:27.9Z). Farkus's Saturn then waited at run 25435. Not known whether it was a hang or someone switched it off; looks like the 12-21 Burning Rangers hang (main program stops, no STALL, clean line). A+B+C+Start cannot work inside a wait (interrupts masked; Guardian Heroes same).
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7959991104) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7960078573)

### 2026-12-13: Does the second player (clone) spawn online in Legend of Oasis?

- **Ran on:** Emulator (Mednafen loopback), then 1 real Saturn (Rudger's Saturn) vs Mac emulator
- **Result:** Spawn rule needed 0x06088B11 which is 0 in all 292 offline states (228 with the clone present) so it could never fire; second term 0x060917D5 stays 2 after any removal; new rule (committed field frame, P1 in play, HP > 0, slot empty): clone spawns at first field frame after NEW GAME, follows door and teleport room change, back within 2 s after forced removal, back after NEW GAME following Game Over; hook 4,036/4,088 B, test_oasis 40/40; on real hardware (main 71559a1 lacked the fix commits 4a13aae and 0342ac5) no clone spawned, pad 2 inert, in sync past the intro; not measured: save to CONTINUE, a cutscene, a boss
- **Verdict:** unclear
- **Raw data:** branch oasis-step-fix2 0342ac5
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7686597606) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7687585705) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7689125760)

### 2026-12-13: Why do both consoles stop in Legend of Oasis at run 483 and then run 990?

- **Ran on:** Static analysis plus single-console Mednafen states; then Rudger's Mac Beetle rig, 2 consoles
- **Result:** Run 483: every text page waits in a loop at 0x06006E54-0x06006EB2 that never touches the frame flag so no step happens (stops at any text page); census of every backward branch up to 1 KB (about 2,700 loops) found five that can hang, all made trapa #0x30 spins; Farkus's side could not reproduce run 483 (no rig); on Rudger's rig after that fix both consoles stop together at run 990 (about 180 s in, still intro), equal digests, no desync; cause: the Start status menu loop (TH2.LOW 0x002E243A-0x002E2766) never sets the frame flag; single-console loopback froze run counter at 1628 from about 66 s to 234 s, after fix reached run 11,790 in 230 s; census of 105 pad-exit loops, only this menu hangs
- **Verdict:** works
- **Raw data:** branches oasis-step-fix e578db9, oasis-step-fix2 9d486cf, merged main 57c5787
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7684533711) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7685123346) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7686089734)

### 2026-12-13: Does the built Legend of Oasis disc work offline and on the rig?

- **Ran on:** Emulator (Mednafen offline probe); later 2-console rig on Rudger's side
- **Result:** Built hook 4,012 of 4,088 B, match id E4225CD8, test_oasis 35/35, prove_fail 50/50; offline probe reaches title, NEW GAME, opening dialogue and house, Z then L+X spawns the clone; on Rudger's rig (release 022907f) lockstep runs through the intro then both consoles stop at run 483 on the And now text (a loop reading the pad through a call), so the disc is held back unbuilt; untested: cutscenes, bosses, save/CONTINUE, chapters 2-4, ending
- **Verdict:** doesn't
- **Raw data:** branch legend-of-oasis cb523ea
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7682514035) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7683481544)

### 2026-12-13: Is The Legend of Oasis hidden 2P co-op usable online? (findings)

- **Ran on:** Emulator (Mednafen) and static analysis
- **Result:** Clock 320 in all 62 states; controllable about 55 s after power-on; music sequenced (no CDDA in play), attract movie streams the drive so ends at a different moment per console; nothing in the 10 program files points into the stub or guard and nothing writes 0x0600026C, a pattern planted there survived title, new game, co-op and menus; one pad reader in VBL-OUT (0x06004BCA), once per finished frame in the field and every VBL in menus; one RNG with fixed seed 0x12345678 (284 call sites), 51 readers of the VBL counter (audit continues)
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7680772156)
