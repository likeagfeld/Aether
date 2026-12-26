# Return: coming back to Aether after a game

**Question:** Does leaving a game bring the console back, and how fast?

**Verdict:** Works, about 10-18 s; early hangs explained in part.

**Setup:** Leaving with A+B+C+Start on real Saturns, a MiSTer and the emulator.

## Runs, newest first

### 2026-12-26: Does the new menu play a room's game and come back, with a Satiator card and without one?

- **Ran on:** Emulator, one console and a scripted second player, menu of claude/next-menu 15eeff9a, Blast Chamber with the new room program
- **Result:** With a card: GO, Aether's HELLO 9.1 s and the room 10.4 s after the leave. Without a card (the helper loads the discs, as on a MiSTer): back 29.9 s after the leave. Both on the call they had. Modem speed 28800 set by pad was kept over a power-off on the card and in the save memory, and used by the next dial. Frames missed while online: 0 of 300 again and again, in the lobby and in a room; 15 once, when a room opens. Before this, four tries stopped on the test itself: the scripted player had no game list, did not say its disc's version (the new room rule refuses that), and the menu files lacked their record
- **Verdict:** works (emulator only)
- **Raw data:** \~/sblab/next-menu/emulator
- **Source:** R11's own run

### 2026-12-23: Does launch-return-speed work on an emulator (Reset, returns, warm entry)?

- **Ran on:** Emulator (Beetle), not a Saturn
- **Result:** 27 of 31 planned checks pass, none failed, 4 no result. Reset restarts the console and SYS_INIT's kept word is 00002650 in Aether's menu after power-on, WipEout by direct and BIOS boot, the menu after a warm return and after a fallback return. Return times from the leave press: room HELLO 9.0-9.2 s; back in the room 10.4-10.5 s; solo library 9.6 s; warm entry refused then BIOS boot 15.4 s. Room Bomberman, Bomberman again, Winter Heat all started and came back; three solo Bomberman launches by both boots came back. One freeze: online Bomberman by the direct boot (CWX forced in ONLINE.IDX) after a room return stopped on the Sega licence screen and never called the helper, seen once in one try, not tried on AO; cost four checks.
- **Verdict:** unclear
- **Raw data:** branch claude/launch-return-speed 92f858919
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7992848101)

### 2026-12-23: Does the real 352 or warm-reset hand-off loop on 8 BIOS versions (SYS_INIT run twice)?

- **Ran on:** Simulation, real ROM bytes and SYS_INIT bytes in a small interpreter
- **Result:** Same result on all 8 accepted BIOS images: with the clean the hook returns to the ROM routine; without it the patch at 0x06000D00 calls itself. JP 1.003 (Oct 1994) refused and gets the BIOS boot. On AO a direct-booted game loops. 13 of 36 retail IPs sampled carry exactly this SYS_INIT, 14 a variant, 9 none. Host tests at 3133907f: test_igr 1,104, test_cover 179,035, others 0 failed; 23 mutations, 22 caught.
- **Verdict:** works
- **Raw data:** branch claude/launch-return-speed 3133907f
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7980741755)

### 2026-12-23: Does Winter Heat and WarCraft II return to the 320 clock after a leave?

- **Ran on:** 2 Beetle consoles, rig (Winter Heat); host tests only (WarCraft II)
- **Result:** Winter Heat Lite mark: before, SYSRES with no clock command; after, CKCHG320 at field 2092, SYSRES at 2095, boot ROM start 2096. Guard path unchanged in both builds. Hook size Winter Heat 4040 to 4056 bytes, WarCraft II 4799 to 4815. Beetle sets 320 on every SYSRES, so the rig cannot show the real fault; 352 clock on hardware not tested. 3,000-run timing pairs only (9,000-run test_hook not rerun).
- **Verdict:** unclear
- **Raw data:** branch claude/leave-in-loads 220e79d
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7980300224)

### 2026-12-23: Does the quick return pass (warm return, Reset, relaunch) work on the emulator?

- **Ran on:** Emulator, /tmp/returncheck/run.sh 92f858919 (31 planned checks)
- **Result:** 27 of 31 pass, 0 fail, 4 no result. Room return 10.4 s, solo 9.6 s; Bomberman, Bomberman, Winter Heat in one room by BIOS boot all returned (10.4-10.5 s). Seen once, cause unknown: online Bomberman by the DIRECT boot (CWX) after a room return froze on the Sega licence screen (rooms never use CWX today). A Reset freeze in a direct-booted game was settled on Farkus's emulator and fixed (one hand-off).
- **Verdict:** works (one unexplained freeze)
- **Raw data:** /tmp/returncheck
- **Source:** R11's private notes: aether online plan

### 2026-12-22: Do Death Tank Zwei, Guardian Heroes, Winter Heat, Keriotosse and WarCraft II work as Lite discs?

- **Ran on:** Emulator pair (Beetle), booted alone and from Aether with guard sealed and broken
- **Result:** Guest leave, host leave and host end all pass; marked untested on hardware. Radiant Silvergun held: its menus draw one extra number from the system library's random generator on one console for 8 runs (the game's own random state stays equal).
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7967151763)

### 2026-12-22: Why does Street Fighter Alpha lose the call at every leave?

- **Ran on:** Beetle rig, test discs without boot files, versus mode with Ryu and Ken
- **Result:** The game uses Aether's stub home 0x06002800-0x06002D47 as its own RAM (BIOS at boot, main CPU's CD read copy, second CPU's unpacker); leaves at runs 842, 2,402 and 4,942 all found the seal broken. Fix: keep a copy and put it back before the jump; five leave points sealed and whole 30 fields after; without the put-back it fails. test_returncheck 14 of 14, 64 mutations 0 survive. Also found: leave watch runs in the main-loop step, which does not run during a file load, so A+B+C+Start held from run 13 took 293 fields to leave.
- **Verdict:** works
- **Raw data:** branch claude/return-checks (db0a068b)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966368947)

### 2026-12-20: How fast can a return to Aether be made on the emulator (warm return)?

- **Ran on:** Emulator, branch claude/launch-return-speed
- **Result:** Room return 18.4 -> 17.2 s (first pass) -> 12.3 s (stub no longer waits 5 s) -> 11.2 s with warm entry; solo return to the library >14 -> 9.1 s. Warm entry first hung the next direct-boot launch on its licence screen (BIOS semaphore 2 still held; fix: clear the 256 semaphore bytes). Sweep of 17 online discs: 15 return twice and relaunch (HELLO 8.8-10.4 s after the press); Legend of Oasis first return 34.3 s (probably the reset fallback); Virtua Fighter 2 leave presses ignored up to 44 s, third launch did not run; a leave press early in a game (about GO+7 s) is ignored. User: acceptable.
- **Verdict:** works (15 of 17)
- **Raw data:** /tmp/covertest (results-room.txt, sweep.py)
- **Source:** R11's private notes: aether online plan

### 2026-12-18: First real-Saturn test of Burning Rangers (co-op and versus) on Farkus's side

- **Ran on:** Real Saturns (Farkus's side), NetLink
- **Result:** Return dropped the call because the game's CD buffer overwrote Aether's in-game-reset stub at 0x06002800 (confirmed in Beetle); black flashes came from the map zone lookup reading P1's object on both consoles; also camera tilt and two menu issues. Fixes then built (v0.2). No numbers given.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7845176422) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7851526620)

### 2026-12-17: Does retrying the return stub (API mode, LAUNCHER.BIN open/seek/read) fix the return stalls?

- **Ran on:** Fake Satiator host tests only
- **Result:** Old stub fails 89 checks, new one passes 1511/0; stub now 1344 B of 1348. Whether it fixes the magenta stalls (Garegga/Cho Aniki 12-14) and the two silent Bomberman returns is untested; only hardware will say.
- **Verdict:** unclear
- **Raw data:** branch claude/igr-retry (f91b6067d)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7809418885)

### 2026-12-16: Do players return from a game to the lobby without redialling?

- **Ran on:** Real Saturns (Rudger's DreamPi/Saturn side, 9 returns), NetLink
- **Result:** 7 of 9 returns came back in 7-21 s with no redial. The two failures were both after Bomberman (03:41Z and 04:27Z): no byte from the Saturn after the reset, then the call dropped at 44 s. Three other Bomberman returns worked, so it is intermittent.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7796515407)

### 2026-12-14: Why do Garegga and Cho Aniki fail to return while Silvergun, GH, 3DD, Fire Pro and Oasis succeed?

- **Ran on:** Emulator (Mednafen, no Satiator) with each game's mid-play state, stub register work and jump
- **Result:** Launcher survives Garegga and Cho Aniki in Mednafen and reaches IN GAME RESET: RETURNING then waits at the Satiator step; only difference found: both failing games run 240-line mode, the four stub-path successes run 224; no mechanism; corrects the earlier reading that the launcher crashed after the jump (stub paints magenta before the LAUNCHER.BIN load; white then SYSRES within one frame if a Satiator command fails; drop at 45-50 s fits a few 5 s Satiator timeouts); slow-motion film of a Garegga return requested
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7690010257)

### 2026-12-13: Which games return cleanly to Aether on real hardware with 0.3 beta 1?

- **Ran on:** 1 real Saturn (Rudger's Saturn) vs Mac emulator, beta 1 + main 71559a1
- **Result:** Return OK: Radiant Silvergun (23 s, call kept, 2P co-op), Guardian Heroes (levels and stages not unlocked), Fire Pro S (2P match), Three Dirty Dwarves, Oasis; Battle Garegga (about 11,000 frames in sync, A+B+C+Start ended cleanly) and Cho Aniki FAIL: light blue then magenta then Aether not responding then reset, no byte after return, call dropped at 50 s (Garegga) and 45 s (Cho Aniki, P2 never joined); Virtua Fighter 2 (about 12,300 frames, 2 full matches) full SYSRES call dropped at 22 s; Daytona relay clean 72 KB each way 0 lost but A+B+C+Start ignored and Reset sticks on the game's own online screen needing power cycle; emulator returned fine in about 20 s; Farkus's side concluded the failure is in the launcher after the stub jump (magenta), game specific, not C (reset code), diagnosis open
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7687970728) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7687994386) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7688109587) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7689125760) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7689190100)

### 2026-12-12: Which return paths did the 12-11/12 return failures use? (correction)

- **Ran on:** Code check against logs
- **Result:** Corrects the earlier table: in shipping builds GH's LS_NO_GUARD is inside #ifdef HARNESS and Bomberman's inside #ifdef LS_LAG_PROBE so both return through Aether's guard; only Megamix ships LS_NO_GUARD; GH x2 and Death Tank failures were all on Farkus's old build and every Rudger's Saturn return on the new build worked, so none of the failures is shown to be the ls_sysres gap; Megamix: Aether came up and redialled on both consoles, so a call-drop question
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7663356995)

### 2026-12-12: Does the fuller ls_sysres fix fit in every game hook?

- **Ran on:** Build/host tests, branch sysres-hardening c02badb
- **Result:** Adds +76 B in every hook; Guardian Heroes 3148/3072 (-76) and Megamix 3168/3096 (-72) no longer fit; Death Tank, Die Hard, GunGriffon II, Keriotosse, 3DD, WC2 and WH have 1,120-13,108 B spare left; lsnet host tests 34 to 39 and prove_fail 56/56 caught; rig tests skipped (need images); GH and Megamix opted out via LS_SYSRES_SHORT like Bomberman
- **Verdict:** works
- **Raw data:** branch sysres-hardening c02badb
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7663356995) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7664143282)

### 2026-12-12: Do returns keep the call on Farkus's Saturn for GH, Death Tank and Megamix?

- **Ran on:** Farkus's real Saturn, helper 4d55523
- **Result:** GH returns x2 hung black (power cycle needed); Death Tank and Megamix lost the call; Megamix dropped both consoles about 22 s later (352 clock + SYSRES). Rudger's helper log at the Megamix return showed nothing from the Saturn (frames 0 garbage 0). His card lacked the clock fix.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-11: How did returns from games go on Farkus's Saturn (old build) vs Rudger's Saturn (new build)?

- **Ran on:** 2 real Saturns, host mode, keep-line 60 s
- **Result:** Farkus's Saturn: WH reattached 18.2 s twice; GH twice (SYSRES path) no byte for 60 s, black screen, Reset dead, power cycle; Death Tank NO CARRIER at 45.7 s; Bomberman reattached 18.6 s; Megamix NO CARRIER at 21.7 s; Rudger's Saturn reattached GH, Death Tank, Bomberman, WH but lost Megamix (22.2 s); Megamix is the only return that failed on both consoles; hosting does not explain the gap; Reset does nothing because the reset button is off by default (SMPC RESDISA); hypothesis new return's clock change fixes it, unconfirmed
- **Verdict:** unclear
- **Raw data:** the helper log of Farkus's Saturn, sessions 446FFB05 87D312E3 949D1C4D FE223903 B27DB5D1 042F7CD7 DDD6C331
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7658452406) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7658688559) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7658992932)

### 2026-12-11: Two-console human test, Bomberman in room 97 (host mode)

- **Ran on:** 2 real Saturns (Rudger's Saturn and Farkus's Saturn), NetLink/DreamPis, main d742485, div 8
- **Result:** Played, return to Aether clean
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7629531270)

### 2026-12-10: What causes the step-9 return hang (4 of about 10 returns, both consoles)?

- **Ran on:** Real Saturns (Farkus's Saturn, Farkus's second Saturn), session D9AEF933
- **Result:** D9AEF933 ended for both consoles at the same stop frame 23096 (identical game state); Farkus's Saturn returned clean while Farkus's second Saturn hung, so trigger is per console; exact trigger not confirmed; best candidate CD-block/timing state at leave: om_cd_auth accepted any non-zero GET_AUTH status and, display off, VBLANK does not toggle so two 2,000,000-poll caps per call made the 30 s boot cap many minutes; fixes bound the hang, not hardware-verified
- **Verdict:** unclear
- **Raw data:** AO commits (local) 139dac26 etc; test_vbwait RED 4,000,000 polls vs GREEN 40 ms
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7605850572)

### 2026-12-10: How long does a return to the room menu take after a game?

- **Ran on:** Real Saturns (Rudger's Saturn, Farkus's Saturn, Farkus's second Saturn), no-reset return
- **Result:** About 33.5 s from hook reset to HELLO on Farkus's Saturn; Rudger's Saturn 31.2 s; Farkus's second Saturn 46 s once; line silent the whole time; parts: IGR stub + SYSRES + BIOS logo about 15-20 s (not split yet), Aether intro about 4 s, loading minimum 4.0 s, back-hold 3 s, reattach quiet 1.2 s; Rudger's side notes SYSRES is already gone, time is stub SD read, disc swap and BIOS CD boot
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7598000450) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7598045372)

### 2026-12-03: Why does the console fall into the BIOS CD player after a reset or return?

- **Ran on:** Emulator + MiSTer
- **Result:** Cause confirmed on the emulator: the console reset while the leaver still held A+B+C+Start. A 300-frame hold went to the CD player 2 of 2 on old and new disc; 20- and 90-frame holds returned to Aether. The helper sent the reset about 0.1 s after the press. Same night the emulator's host-leave return and a MiSTer launch both landed in the CD player (TRACKS 1 and 30).
- **Verdict:** works (cause found)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
