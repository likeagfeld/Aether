# Game: which games could be added

**Question:** Which other games run online on the bench?

**Verdict:** Most do; Batsugun never got past its first screen.

**Setup:** The two-console emulator bench, offline probes first.

## Runs, newest first

### 2026-12-26: Can every level of Three Dirty Dwarves be chosen from the start?

- **Ran on:** Emulator, one console, the retail disc with only this change, no save; the unchanged disc as the control
- **Result:** The options list goes to level 15 on normal and 7 on easy; on the unchanged disc it stays at level 1. START GAME begins at level 1 as before. No session was run: the levels themselves ran in step on three consoles with an earlier build
- **Verdict:** works (emulator, one console)
- **Raw data:** `~/sblab/unlocks/tdd`: w-new.png, w-stock.png; `claude/unlocks` 274e67f8, next match id 9E1A2E02

### 2026-12-13: Does Batsugun run on the rig?

- **Ran on:** Beetle rig (emulator), 2 consoles
- **Result:** After it arms, both consoles sit in the VDP1 end-of-draw wait (0x06021548); cause not found; held back unbuilt
- **Verdict:** doesn't
- **Raw data:** main 022907f
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7683481544)

### 2026-12-13: Which new games work online on the 2-console rig in release 022907f?

- **Ran on:** Beetle rig (emulator), 2 consoles
- **Result:** Battle Garegga, DoDonPachi, Guardian Force, Fire Pro Wrestling S, Three Dirty Dwarves, Radiant Silvergun, Fighting Vipers built with 0 desyncs; fixes: four shooters jumped through the IP's own jmp literal to the game entry instead of LOADER, Guardian Force's boot overwrites the IP tail to 0x06003307 so its hook moved to 0x06003310, save buffer and SAVE_MAX now 0x3000+36; Virtua Fighter 2 in the release but desyncs at the first K.O. (one console shows the K.O., the other LOADING...PLEASE WAIT); match ids 3DD 9CC23CB8, Fire Pro 427EBFAF, Oasis E4225CD8
- **Verdict:** unclear
- **Raw data:** main 022907f, helper md5 5952be3b6e5caa00e1654e712013f653
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7683481544)

### 2026-12-13: Does Three Dirty Dwarves on the retail disc boot, play and keep the guard intact?

- **Ran on:** Emulator (Mednafen, offline), PC tests
- **Result:** Match id 5DCA2C16, two builds same md5; boot, title, START GAME, map, STAGE1 gameplay, CONTINUE back to title, idle video all in 320 mode; heap with 16 KB carve: STAGE1 3,584 B free vs 1,432 B on the unmodified retail disc, title about 565 KB free; static check: the 18 code images only read 0x0600026C (29 times), stub area and guard cells unchanged in every state after boot; tests 31 start (7 failures, 12 errors) to 42/42 green, prove_fail 81/81; not run: a session, rig, MiSTer, hardware, TOSEC image
- **Verdict:** unclear
- **Raw data:** branch tdd-retail de1b3f6
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7680216976)

### 2026-12-13: Does the built Fire Pro S disc boot and hold at the title?

- **Ran on:** Emulator (Mednafen, offline), no session
- **Result:** VCDIFF decoder gives CRC32 99059042 on the Redump Track 1 in 1.8 s; hook code 3,076 of 4,536 B, variables 560 of 2,792 B; host tests 8, prove_fail 28/28, test_mkfps 12; intros cannot be skipped (title black), attract demo off; boots to title, holds PRESS START over 150 s, Start opens English Mode Select; match id FBFD2242; open: frames around loads on a two-console rig, delay at room default 6
- **Verdict:** unclear
- **Raw data:** branch fire-pro-s de9df8c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7679518141)

### 2026-12-13: Can Fire Pro Wrestling S with the English translation run 6 players online? (facts and hook-home canary)

- **Ran on:** Emulator (Mednafen only, offline)
- **Result:** Redump Track 1 md5 737e83c0 (CRC32 18b025ae); Real Names (Unlocked) translation applied gives CRC32 99059042 and boots to an English match; clock 320 in all 19 captured states; canary: 0 bytes changed in the IP tail 0x06002E40-0x06003FF7 and the match monitor 0x06016398-0x06016E7F over two runs (run 1 menus and edit, run 2 full 6-pad Battle Royal to Time-Up Draw then A+B+C+Start); FPS.STR return values ignored at 46 of 46 call sites; hook runs within about 6 s
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7676693825) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7678018907)

### 2026-12-13: Can Three Dirty Dwarves be built on the retail disc (read-only facts)?

- **Ran on:** PC read-only comparison, Mednafen
- **Result:** The user's val12 changes exactly 45 words, all 46 sites' original words match vanilla Redump, other 271 files identical; all 80,823 sectors rebuild from their 2,048-byte data to the same md5 (TOSEC not run); clock 320 at logos, title and video, stages, CONTINUE and ending not reached; inferred bug in today's SBTDD3 (not measured): val12's loader overwrites Aether's return code so every return falls back to SYSRES; second Redump pressing (Lost and Found Volume 2) dropped as an idea
- **Verdict:** unclear
- **Raw data:** none named (their tdd_retail/PLAN.md not shared)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7676557435) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7676792727)

### 2026-12-13: Do the first batch of new game patches (Silvergun, Batsugun, DoDonPachi, Garegga, Fighting Vipers, Guardian Force, VF2) boot and stay in sync on the rig?

- **Ran on:** Emulator rig
- **Result:** Stack A (online-saves, hook-compact, tank-saves) bench-verified: WH, Megamix, GH, Bomberman, Death Tank, Die Hard pass, GH 2-console 0 desync; Stack B bench-verified (disc ids, booting signal, lobby deltas: idle lobby 31 B/read, line load 15% -> 4% at 7 peers). Silvergun: 0 desync over 85k frames into Stage 2, full disc boots through switchboard. At landing: Silvergun and Fighting Vipers boot; VF2 no payload (save too large); Batsugun, Garegga, Guardian Force, DoDonPachi stuck at the BIOS licence screen.
- **Verdict:** works (4 of 8 boot)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
