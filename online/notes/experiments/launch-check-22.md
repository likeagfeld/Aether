# Launch: all 22 games start, run and return

**Question:** Does every finished disc start from a room, stay in step, and come back?

**Verdict:** Works: 22 of 22 on the emulator, 62 of 67 starts on hardware.

**Setup:** A script starts each disc from a room with a second player and leaves again. No full match is played.

## Runs, newest first

### 2026-12-25: Do the six discs of batch 1 start from a room and come back?

- **Ran on:** Emulator, one console and a scripted second player, room program of the 0.3 beta 7 discs, helper of `claude/disc-batch-1` 5d2ff7c0; discs from `~/sblab/disc-batch-1/out/discs`, Track 01 as in its table.md, no silent music track
- **Result:** 6 of 6 at the first try: Saturn Bomberman, DoDonPachi, Fighters Megamix, Fighting Vipers, Guardian Heroes, Virtua Fighter 2. Each sent its own checksums and new match id, ran 24 s (628 to 997 steps), left with A+B+C+Start and was back in the room 10.4 to 11.2 s later. DoDonPachi took two presses. No play beyond titles and openings
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/launch-check-batch1`: results.jsonl, report.txt

### 2026-12-24: Do all 22 final discs (integration-2 059c118ed) match and pass the launch check?

- **Ran on:** Build on both sides; emulator, one console and a scripted second player, no full match
- **Result:** 22 of 22 Track 01 md5s equal Farkus's list, switchboard.bin md5 2db5e5605efe32dd2658e37b1b7da673; launch check 22 of 22: started from room, sent stamp checksums, ran, left, back in room 10.4 to 11.4 s after press, WarCraft II 18.4 s
- **Verdict:** works
- **Raw data:** claude/integration-2 059c118ed
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8026982458) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8028482753) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8029976265)

### 2026-12-23: Do all 22 discs pass the launch check with the page-flash room program put in by mkdisc.py --room?

- **Ran on:** Emulator, 22 discs
- **Result:** All 22 passed; page changes filmed on Bomberman clean; Farkus's review: 22 of 22 finished discs take the room program, 98,228 bytes left on disc (four: 98,248), .bss +20 bytes; heaviest of 33 pages writes 361 of 1,021 commands a list holds; lists.sh 357 checks, draw.sh 855, prove_lists.py 22 of 22, panel prove_fail 233 of 233 on a Linux runner; frame change tests up to 223 lines late, 0 torn, never placed inside the V-blank; old and new room programs in one game not run; no hardware picture on either side
- **Verdict:** works
- **Raw data:** claude/page-flash fb3681877 (later ccf643dc9), claude/review-page-flash
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015603898) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015947904)

### 2026-12-23: How did the 67 starts of the night on 2 real Saturns turn out?

- **Ran on:** 2 real Saturns, NetLink, public path (60) and home path (7), rebuilt discs, helper-rc2
- **Result:** 67 starts became sessions: 62 pass, 3 fail, 2 inputs-equal; 58 idle (intro, title, demo, no pads), 9 play (Winter Heat by script 3 times, six four-member Bomberman games); every one of the 22 games launched, ran, left and came back; Per player vs Adaptive in step 26 of 29 and 36 of 38; delay in play first/most/last: Per player 9 / 13.5 / 11.5 (20 with the MiSTer), Adaptive 6 / 22 / 9; runs begun before their bundle: middle 8, most 76 Per player, middle 3.5, most 5 Adaptive; standstill at leave in 26 of 29 Per player starts (about 3.0 s, 4.4 s once), none of 38 Adaptive; home path vs public path settled delay 6 to 7 both; one console's Reset gave a black screen once while a game ran off the line after its session ended
- **Verdict:** works (62 of 67)
- **Raw data:** logs kept by Farkus
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013827294) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013976499)

### 2026-12-23: Does the loop of all 22 games in both modes run on 2 real Saturns over the public internet path?

- **Ran on:** 2 real Saturns, NetLink, public path (after restart 2:57 PM Eastern), helper-rc2; only intros and title screens, no presses
- **Result:** 16th of 50 starts at 4:05 PM all launched, in step at idle, back in the room, no Per player desync; end: first console 27 starts plus second console 23 starts, every one launched, ran in step at idle, left and returned; one Farkus-side fault: a console sat on "reconnect controller" in Blast Chamber (3D pad in analog mode), host ended the game, console could not be reset by its hook, driver wasted five starts; first seven home-path starts vs about fifty public path; gate Adaptive starts settle at delay 6 to 7 on both paths
- **Verdict:** works (intros only)
- **Raw data:** table follows from Farkus; home-path starts kept as their own log
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006809842) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8007120300) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8008403939) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012185295)

### 2026-12-23: Does helper-rc2 pass a second emulator rehearsal on the rebuilt discs, and how many checks are compared?

- **Ran on:** Emulator, room starts, mode set on every start (Farkus's side)
- **Result:** 10 of 10 pass (Saturn Bomberman 4, Winter Heat switch on 2, Burning Rangers Adaptive 2 and Per player 2: desyncs 0; checks compared 538 runs and 554 runs, 3 s at the leave in both); host ended line shows 184 compared of about 1,000 runs on Bomberman and 538 of about 2,500 on Burning Rangers; Rudger's side: a check goes with every 4th run so 25% is the most, own Per player run 2,121 of 8,488; 60 test files, 1,989 tests, 13 skipped, 0 failures
- **Verdict:** works
- **Raw data:** claude/helper-rc2 c04013a7
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8004514384) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8004546507)

### 2026-12-23: Do host-bundled and Per player sessions work on the rebuilt discs (Farkus's emulator rehearsal)?

- **Ran on:** Emulator, one pair, room starts, helper accf6af07
- **Result:** Five host-bundled sessions passed (Saturn Bomberman twice, Winter Heat switch on, Burning Rangers each side hosting): 0 differing checks, leave taken, both back in room; all five Per player sessions: non-host helper logged "call closed (hung up)" and no end line though both consoles back in room and digests equal; later found to be Farkus's log reader's fault (end line has no delay in Per player); after one Per player start the room stayed in Per player; 12-18 two of five Per player games on Saturns ended with re-attach
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8003034724) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8003076810)

### 2026-12-23: Does Burning Rangers pass the launch check with a longer game?

- **Ran on:** Emulator, repeat of the previous Burning Rangers run
- **Result:** 5,331 shared steps over about 80 s, back in room 11.0 s after press; about 30 s from GO to first shared step; repeats Burning Rangers run (30 and 38 steps)
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8000199927)

### 2026-12-23: Do all 22 discs start from a room, send ids, run two consoles and return after A+B+C+Start?

- **Ran on:** Emulator, normal BIOS boot from a room, two consoles, second scripted, discs cd9e13b35
- **Result:** 21 pass first run: back in room 10.4 to 12.1 s after press; WarCraft II 18.3 s (press on loading screen, helper waited 8 s limit); Burning Rangers not finished (10.4 and 11.6 s, only 30 and 38 shared steps vs 60 asked, first shared step about 24 s after GO); Street Fighter Alpha return works 11.6 s (failed twice on d5e8fdcfa); Guardian Heroes first boot with moved file works: 876 steps, back 10.5 s; slow Start-to-GO: Virtua Fighter 2 69 s, Battle Garegga 42 s, Death Tank Zwei 33 s, Fighting Vipers 32 s, others 18 to 29 s; nobody played a round
- **Verdict:** works for 21, Burning Rangers not finished
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7999959060)

### 2026-12-23: Do four more games launch, play two consoles and return on d5e8fdcfa layout (trial of the launch script)?

- **Ran on:** Emulator, from a room, two consoles
- **Result:** Burning Rangers and Fighting Vipers back in room after 10.5 s; WarCraft II back 18.6 s after press (press on a loading screen, helper waited its 8 s limit first); Street Fighter Alpha return failed twice (known: game overwrites Aether return stub, fixed by 08e99420c, in claude/integration but not in d5e8fdcfa)
- **Verdict:** works for 3, doesn't for Street Fighter Alpha
- **Raw data:** 08e99420c fix; claude/integration
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7997381032)

### 2026-12-23: Does the new lobby program (version line) put into a Bomberman disc with the tool start, play and return?

- **Ran on:** Emulator, Bomberman disc with --room, started from a room, second console
- **Result:** First screen shows version line "Game A8CE4B Lobby 261223"; played with second console; back in room 10.3 s after the leave
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7997381032)

### 2026-12-23: Do all 22 rebuilt games launch, run in step, leave and return?

- **Ran on:** Emulator, scripted second player, discs from claude/integration cd9e13b35 (LOBBY_VERSION 261223)
- **Result:** Launch check 22 of 22; no real match played. Later release set (integration-2 059c118ed, LOBBY_VERSION 261225): built here, 22 of 22 md5 equal, launch check 22/22, the six new hooks 0 desyncs on two emulators with real helpers in both modes.
- **Verdict:** works
- **Raw data:** \~/sblab/launch-check-22-2026-12-23; \~/sblab/launch-check-22-release; \~/sblab/review-hooks-2026-12-24/results
- **Source:** R11's private notes: aether online plan

### 2026-12-20: Do 17 lockstep discs survive launch, leave, leave again, third launch?

- **Ran on:** Mac emulator (Beetle)
- **Result:** 15 of 17 fine. Legend of Oasis: first return 34 s, second failed. Virtua Fighter 2: leave presses ignored for a long time; third launch did not run.
- **Verdict:** unclear
- **Raw data:** branch claude/launch-return-speed
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7896825679)
