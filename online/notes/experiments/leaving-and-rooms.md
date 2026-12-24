# Rooms: leaving, dropping and coming back

**Question:** How long do the others wait when somebody leaves or drops, and does the leaver get back to the room?

**Verdict:** 2-3 s now instead of 8-16 s; Per player still stood still longer.

**Setup:** Two real Saturns for the first timings, then helper tests and the emulator.

## Runs, newest first

### 2026-12-23: Does leaving with no lobby disc return to the room (MiSTer or emulator helper that loads discs)?

- **Ran on:** Console (MiSTer/emulator) with c04013a7 and rebuilt Saturn Bomberman, no lobby disc
- **Result:** 11 of 11 leaves back in same room and seat about 25.6 s after the press; 9 of 9 earlier the same day, as host and as guest; before the fix screen stayed one colour until Reset; on Python 3.7 test_an_old_switchboard_still_plays fails with and without the full-path commit
- **Verdict:** works
- **Raw data:** claude/leave-no-lobby-disc 6c9cd0ceb
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8014155302)

### 2026-12-23: Does the rebuilt Bomberman disc leave reliably from a running game?

- **Ran on:** Emulator, 9 leaves as host and as guest
- **Result:** All 9 came back to the same room; a press in the first load about the first 5 s after GO does nothing, pressing again once game runs works
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8003074774)

### 2026-12-23: Third look at lobby-people: do the card-not-answering, countdown and reserved-bit changes hold?

- **Ran on:** Host tests, container builds, scripted attacks
- **Result:** Card not answering: seated out at once, Start to load 5.00 s, flag then real empty list then full list handled; AO's helper reads flag 0x02 as an empty list so the helper must go to AO first. Version 5 menu with no list seated 0.5 s before Start: 5.00 s (was 9.75 s); version 6 menu whose list has not come: 9.50 s. Helper mutants: 37 of 39 caught (two invisible/redundant); menu mutants 20 of 25 caught, 5 in onnet.c did not build. link_shutdown cut-out harness: 30 checks pass. test_a_six_helper_lobby_has_one_waiter fails 2 of 40 alone, then fixed (0 of 600). test_onnet 1509 (15 fail with 0x40 mask removed), test_sbc_room 406. ONLINE.BIN 20,140 B free then 20,096.
- **Verdict:** works
- **Raw data:** branches claude/lobby-people f76d33337, 80783427e; claude/lobby-people-discs 2264e5668
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994207241) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7995014890)

### 2026-12-23: Does the leave flag now agree with the console reset in every game, and does it fit?

- **Ran on:** Host tests and rig
- **Result:** All suites as on AO; no mutation of the common tests or five games survived. Death Tank Zwei's self-destruct in play on two consoles still running, not proven. Merged with the drive gate and movie-skip work, three hooks do not fit: Blast Chamber 32 bytes over, Guardian Heroes 16, Cho Aniki 12 (other compiler flags: Guardian Heroes 0 free, the other two 4 over).
- **Verdict:** unclear
- **Raw data:** branch claude/leave-flag-agree 904b078c
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7992826224)

### 2026-12-23: Does the lobby-people fix cure a menu that sends no list, and what does Start cost a version 5 menu?

- **Ran on:** Host tests and scripts, containers, Linux
- **Result:** Three scripts (no-list menu, empty-list menu, v5 menu that never sends one): Start OK, every pick OK (was error 23 on a2715d1ae). Press to load: every list known 5.00 s; empty list sent 5.00 s; a v5 menu with an empty card seen 0.5 s before Start 9.75 s (extra 4.75 s showing 0 and Starting in 5 s). Silent card sends an empty list, so reads 'no games'. test_a_six_helper_lobby_has_one_waiter failed once in the full run (6.0 vs 5.0); alone 2 of 40 on both 210c62015 and a2715d1ae, cause not found. 48 helper mutations caught; helper on 3.7 13 files 712 tests pass; test_panel 1094, test_sbc_room 14, test_main_hello 10, test_card 132, panel mutations 216 none missed.
- **Verdict:** unclear
- **Raw data:** branches claude/lobby-people 210c62015, claude/lobby-people-discs 89cb2b0c5
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990036350)

### 2026-12-23: Does the lobby-people helper keep version 5 bytes and handle a menu that sends no game list?

- **Ran on:** Host tests, containers, scripted evening
- **Result:** Version 5 bytes regenerate identically on base and branch (98 lines), also with the real menu caps. Worst-case ROOM for version 6 is 125 B body (limit 126). Traffic one scripted evening, 6 players, 253 polls: version 6 +6.7% bytes (8,801 to 9,391), roster re-sends 11 to 16; not measured on a line. 28 of 28 mutations caught. Bug found: a menu that sent no list (card with no online games) blocks the room: joined as seat 2, Start refused with error 23 for still 120 s; base helper unaffected. A v5 client sending an empty list sits past the seats (seat 10 of 10) and Start works. panel/tests/run.sh exits 1 on Linux (strnlen hidden by -std=c99); 208 of 209 panel mutations caught. Diagnostics Tool RAM ends 228 B under the limit (was 248).
- **Verdict:** doesn't
- **Raw data:** branches claude/lobby-people a2715d1ae, claude/lobby-people-discs cdb762255
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7984787971)

### 2026-12-23: Does the lobby-people helper keep the old protocol byte for byte for older clients?

- **Ran on:** Replay of one recorded evening, host tests
- **Result:** For a version 5 menu and Lite disc, WELCOME, STATE, ROOMS and ROOM are byte for byte what the base helper sends at 16 moments of one recorded evening (everyone has every game). NO GAME mark can differ for a player who sends no list. Helper: 52 files run on the Mac, only test_sbtest and one test in test_dreampi_testkit fail, same as base. Menu test_onnet 1373, test_onui 706, test_onhint 31, test_hang1 216.
- **Verdict:** works
- **Raw data:** branches claude/lobby-people a2715d1ae, claude/lobby-people-discs cdb762255
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7979686200)

### 2026-12-22: Do the menu-room-fixes stop a player being pulled back into a room they left?

- **Ran on:** Host tests (simulation)
- **Result:** Six cases pass (four plus two with New room): player stays in lobby, not asked Rejoin, LEAVE gets through. Dead line: 546 frames from Leave to redial, same as AO. Rejoin with ROOM answer lost: at most 181 frames from LOAD standing to load for five request kinds; old code gives 541 (Ask to join) and 721 (invite). test_onnet 961, test_onui 690, test_hang1 88; with old onglue.c 85 test_onnet checks fail.
- **Verdict:** works
- **Raw data:** branch claude/menu-room-fixes 900ba514f
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7974992820)

### 2026-12-22: Does the menu-room-fixes branch cost redial time or freeze the menu?

- **Ran on:** Host model of the menu
- **Result:** From pressing Leave to the redial on a dead line: 546 frames on AO, 666 on the branch (9.1 s and 11.1 s); 546 again after sending the extra LEAVE only while POLLs are answered. Rejoining the same room within 10 s with ROOM answer lost: LOAD dropped until 631 frames; with the fix 181 (normal case 76 frames after the LOAD). A card that never answers again: the cache read on every quiet frame, each waiting about 28 s on hardware (per satiator.h), so the menu could freeze repeatedly. Kept-call return 13 frames and 2 frames sent, same on AO, branch and merge.
- **Verdict:** unclear
- **Raw data:** branch claude/menu-room-fixes (a69aa7f65)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7971475849)

### 2026-12-22: Does the menu-room-fixes menu behave in nine lost-LEAVE and lost-ROOM scenarios?

- **Ran on:** Real menu code against sbhelper cdf79ef (host tests, no emulator or hardware)
- **Result:** 9 scenarios, 9 pass (AO d56f850: 1 of 9). E.g. LEAVE lost x4 and the room changes: AO shows the room again, branch never shows or loads it; every LEAVE lost (148 of them): never shown, never loaded in 13,000 frames; JOIN again with ROOM answer lost: loaded 28 frames after the LOAD. Ordinary connect: 0 frames added. test_onnet 768, test_onui 690, 19 mutations caught.
- **Verdict:** works
- **Raw data:** branch claude/menu-room-fixes
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7970724506)

### 2026-12-22: Does the menu fix for a lost room answer and a lost LEAVE work against the real helper?

- **Ran on:** Real menu code (onglue.c, sbc.c, onui.c) against the helper, emulator
- **Result:** ROOM answer lost, load stands: AO menu 41 LOADs and no load in 3,600 frames; branch 1 LOAD, 1 ROOM_Q, loaded 14 frames later. Redial while the room loads: AO shows "Rejoin?" and load began under it; branch shows no question, room screen, loaded. Redial with room idle: "Rejoin?" in both. Ordinary connect adds 0 frames (1 HELLO, 1 ROOMS_Q, 1 ROOM_Q, 0 ROOM_DO in 1,220 frames). Not on hardware.
- **Verdict:** works
- **Raw data:** branch claude/menu-room-fixes (4 commits on AO d56f850)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7970724506)

### 2026-12-22: Does the leave-silence merge with three other branches behave as designed?

- **Ran on:** Host tests on the merge of 4 branches, Mac
- **Result:** Waiting packet every 0.5 / 1.9 / 2.2 / 3.0 s: RESET after 7.8 / 10.0 / 9.2 / 9.3 s (the last two never came before); Farkus's side measured 8.0 / 8.0 / 8.0 / 9.0 on its harness (0.1 s steps). Console never heard again, no keep-line: line closed about 8.5 s after the press; with keep-line 60 about 62 s; seat out of the room after 242 s; a MiSTer that pressed and went silent: lobby disc loaded after 8.1 s (10.2 s for a host without a keepalive), no RESET. Found: a 6 s alarm not disarmed made test_links fail 4 of 4 full runs with SystemExit: 0 on the merge; one line fixes it.
- **Verdict:** works
- **Raw data:** branch claude/leave-silence (d93f63e01)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966251144) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966763158)

### 2026-12-22: Does a lost room answer fix for room-load-redial break the lost-LEAVE case?

- **Ran on:** Host helper tests plus real menu code (emulator)
- **Result:** Closes the gap (menu loads on the 5th POLL: LOAD, LOAD, LOAD, STATE, ROOM, LOAD) but a player who pressed Leave and whose LEAVE was lost on all 3 tries is put back in the room and loaded (in_room 1). Counts rooms 103, leave 51, switch 10, 8 of 8 mutations caught. Decision: keep the helper as is and fix both in the menu.
- **Verdict:** doesn't
- **Raw data:** local commit b78062c on cdf79ef (not pushed)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965993304) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966109749)

### 2026-12-22: Do launch-return-speed, leave-silence, room-ghosts and room-load-redial work together for leaving?

- **Ran on:** Mac emulator, one emulated console and a scripted player
- **Result:** Seconds from the A+B+C+Start press (leaver back / other player released): Bomberman host 10.3, 10.3 / 1.6, 1.7; Bomberman guest not logged (Aether called in at 9.0) / 1.6, 1.7, plays on; Death Tank Zwei host 10.7 / 2.2; Death Tank Zwei guest 10.8 / 2.2, plays on. Same room and seat after all six, no second reset. Bomberman already ended after 1.5 s of silence so it does not exercise leave-silence; Death Tank Zwei took 9.3 s to end without it. Not tested: two full consoles, a real Satiator, room-load-redial's own case.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7965725433)

### 2026-12-22: Does a Saturn that just redialled load the room's game?

- **Ran on:** Real menu code against the real helper (emulator, no Saturn or DreamPi); earlier real failures: Saturn Bomberman Dec 18 22:38 ET and Link Test Dec 10 07:57 ET
- **Result:** AO helper: 41 LOAD answers to POLL in 60 s, the room never asked for, never loads. Branch helper: STATE then LOAD, menu takes the LOAD after 71 frames. Game loads on 2nd POLL (about 1.5 s) for a just-booted menu. Still open: if a call's first ROOM answer is lost, the menu can stay stuck (reviewer reproduced: never loads in 60 s; loads after 5 POLLs with a one-in-three STATE).
- **Verdict:** works
- **Raw data:** branch claude/room-load-redial (cdf79ef25)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7963703788) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7963961107)

### 2026-12-22: How much faster does ending a game after A+B+C+Start get with the 2 s silence rule?

- **Ran on:** Simulated-internet host tests; one hardware observation on 2 real Saturns
- **Result:** Sim: others released 2.05 s after a host's press (16.1 s before); after a guest's press they play again at 2.8 s (8.8 s before). Hardware before the fix (d56f850e, Burning Rangers, host pressed): host's own Saturn back 23.4 s after the press, the other 52.3 s; about 16 s of each is the wait. Not run on a Saturn or emulator with the new branch. Reviewer scratch test: a console sending a waiting packet every 0.5 s gets RESET 7.8 s after first heard again; every 1.9 s 10.0 s; every 2.2 s or 3.0 s none in 58 s (hold restarts forever, to be fixed). With shutdown slowed to 3 s a second SIGTERM exited after 2 s, before "links closed".
- **Verdict:** works
- **Raw data:** branch claude/leave-silence (070aeb64f)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7962057207) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7962410952)

### 2026-12-22: How long after A+B+C+Start does the other player wait for the leave to end?

- **Ran on:** 2 real Saturns, Burning Rangers, two sessions (92FC9ED5 and the morning session)
- **Result:** Host pressed A+B+C+Start and its Saturn went silent at once, but the helper waited LS_LEAVE_HOLD_S (8 s) then LS_STOP_S (8 s): 15:20:38.3 pressed (run 8814), 15:20:46.4 "ends the game for everyone", 15:20:54.4 "did not reach frame 8820 in 8 s"; morning 12:56:56.5, 12:57:04.5, 12:57:12.5. Up to 16 s longer than needed.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7956558993)

### 2026-12-22: How long until a room drops a player who left, hung up or whose call dropped?

- **Ran on:** Host room tests, two helpers, AO 36f0979e
- **Result:** Time until the host's member list drops B: leave() with RQ_LEAVE arriving 1 s; leave() with RQ_LEAVE lost never (still listed after 400 s while B has no room); Saturn away after a BYE 121 s (GONE_LEAVE_S); call dropped with no BYE 241 s (LOAD_HOLD_S); Saturn away while loading 241 s. Permanent ghost is a bug (RQ_LEAVE sent 3 times with no ack; the safety net does not repeat on the same room version).
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7955031448)

### 2026-12-10: Why does a ctl load in the first 10 s after a redial say ok but load nothing?

- **Ran on:** 1 real Saturn, Aether card-next2 0deb2e3 (code read plus observation)
- **Result:** Lost-call path hangs up and redials without clearing the room handle, first room read shows no longer in the room and opens a 10 s window where a LOAD outside a room is dropped silently while ctl load answers ok at once; workaround wait at least 10 s after remote_pad yes and confirm LOADING
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7585898643)
