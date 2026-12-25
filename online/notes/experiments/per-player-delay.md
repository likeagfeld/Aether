# Delay: Per player in real games

**Question:** How does Per player behave with 2 to 4 consoles, and is it ready to be the default?

**Verdict:** Smooth with 2 and, since the fixes, in one short game with 4 on the release's discs (2026-12-24); leaving a game with 4 not tried again. On the two real Saturns it still waited more often than Adaptive after the first minute; a rerun with one frame more decides (2026-12-25).

**Setup:** Each player's own helper decides that player's delay.

**Read this first:** Seat delays climbed after another player left; the cause was found on a MiSTer host and fixed in the helper.

## Runs, newest first

### 2026-12-24: Do Per player's waits keep coming back in play, and what does one field more bring?

- **Ran on:** Simulation, games of 5.5 minutes, 2 seeds, real modems' round trips, Pi 2 load
- **Result:** Four members, a minute and console, before / with the field / Adaptive: pictures lost 6.6 / 3.8 / 1.3, stalls 11.2 / 4.8 / 2.0; two members 1.8 / 0.9 / 0.8 and 2.6 / 1.2 / 1.5. Release helper with four: 26 stalls, as on the Saturns (14 and 22); with two 3, where they had 8 and 20
- **Verdict:** unclear (level with two, behind Adaptive with four; two Saturns decide)
- **Raw data:** margin.txt, claude/per-player-fixes d1e8b425a
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8052056066) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8052099903)

### 2026-12-24: Is a four-member Per player game smooth with the release's discs and helper?

- **Ran on:** Two real Saturns and two emulators, public internet, session 3A2FEF0D
- **Result:** 67 s of battle at 59.2 to 59.7 frames a second, no standstill, no jump, 0 differing checks. The same four in Adaptive right after: 59.4 to 59.5, delay 13 to 14. The table is in [real-play](real-play.md).
- **Verdict:** works
- **Raw data:** `~/saturn-online/block-1224/games-20261224` on R11's Mac
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8046474148)

### 2026-12-24: What faults does Per player have with a console that never starts, three or more players, and WarCraft II?

- **Ran on:** Simulation (Rudger's side), not seen on a console
- **Result:** Console that says GO but whose game never starts keeps the others standing still for at least the 200 s simulated (Adaptive goes on after 90 s); with three or more players, if two guests have no link to each other the game stops within its first runs (breaks in mid-game also stop everyone); WarCraft II: helper can skip some of its data when delay drops but the disc asks again; simulated with the disc's own code on both consoles everything arrived whole, in order and the same, at most 0.2 s over about 10 s; real game untested; fixes written locally, none run on a console
- **Verdict:** doesn't (Per player limits; WarCraft II simulation works)
- **Raw data:** none named (two small local commits)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8033102849) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8033700910) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8033960790)

### 2026-12-24: How long does a Per player leave stand still with the combined helper (helper-rc3-leave), by simulation?

- **Ran on:** Simulation, 24 games of Farkus's own
- **Result:** Every helper new, 2 to 4 seats, with a watcher, 0 and 2% loss: others stand still 0.08 s at most, same frames everywhere; helper-rc2 seat or watcher that stays 0.10 s; helper-rc2 as host or leaver 3 s as before, no split; 2 s on a Saturn (LS_LEAVE_GONE_S) in no test or simulation; Adaptive byte for byte same in 9 of 9 games; 106 games 19 mixed same frames; 342 mutation entries: 331 caught, 11 stale
- **Verdict:** works (simulation), real Saturn pending
- **Raw data:** claude/helper-rc3-leave 92fe62a71
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024674531) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8027142632)

### 2026-12-24: Why does seat 1's delay climb after a leave, and is it fixed?

- **Ran on:** MiSTer as Per player host plus simulation
- **Result:** Cause: after the last other player was dropped, sender walked from frame 0 each step (up to 255 old pads to the helper that left); per step at frame 100,000: 100,018 places looked at and 281 bytes sent, now 11 and 30; MiSTer host two minutes after guest left at about 2 minutes: 99-100% busy and delay 4 -> 12 before, 48-49% busy and 5 -> 4 now; 23 whole simulated games identical to f9fd00695; with edge-leave, leave around frame 9,200 leaves others standing still 0.02 s in simulation (later: expect about 2 s on a Saturn, 0.02 s at most simulated with 2, 3, 4 seats and 0 and 2% loss)
- **Verdict:** works (MiSTer and simulation)
- **Raw data:** claude/per-player-delay 99029ce4d, sbhelper.py md5 9c71d6966e18a03451d1b6d5fc1c718c; merged: claude/helper-rc3-leave 92fe62a71
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8020136579) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024674531)

### 2026-12-23: Why were the night's waits so many in Per player (Farkus's study of logs and simulator)?

- **Ran on:** Two helpers' logs plus 450 games of per_player_sim with a console model (simulation)
- **Result:** Hook's own count of waits in Bomberman battle: 24 to 187 a minute Per player vs 1 to 4 Adaptive ("began before" saw only 27 and 32 a minute with R11MISTER, at most 1.4 other games); own seat at delay 9: 270 and 180 waits a minute, 10: 144 and 84, 11: 78 and 108, 12 to 14: 0; in game 4 waits went from 23-47 per 10 s to 0 when seats went to 13-14 at 6:30:08 PM; simulator one seat on 130 ms line: helper-rc2 975 to 1,214 waits a minute, 35d060f2e none; raising delay on waits alone not sound (two consoles at 60.00 fields/s stayed at about 240 waits a minute at the cap); Adaptive pace lines named R11EMU or R11EMU2 as faster in 22 of 24 lines; resume-at-vblank variants: mixed-rate room waits a minute today 294 and 308, always 10, only-late 288 and 294, 24 fields lost in all; two loads five seeds today 14 to 184, always 1 to 2, only-late 8 to 210; seat 4 in MiSTer game: in 7 of 17 ten-second samples pads held 8 to 19 frames short; model assumed 14.2 ms pad read to vblank-in, 8 ms game work a field, not measured
- **Verdict:** works (study), no loop proposed
- **Raw data:** claude/edgeplan-sim
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015948372) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016935574)

### 2026-12-23: Round two of 35d060f2e delays on 2 real Saturns

- **Ran on:** 2 real Saturns, public path, Saturn Bomberman
- **Result:** Per player both seats 10 to 12 through the battle (seat 1: 12, 11, 10, 11, 10; seat 2: 12, 11, 10, 11); Adaptive 13, 12, 13 until near the end, then 12, 11; climb at the end (seat 1: 12, 13, 14, 15 and 16 in round one) begins right after "seat 2 (FARKUS2): its helper silent 3 s; an idle pad from frame 9314", at the leave
- **Verdict:** works (Per player at or under Adaptive), leave climb remains
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016438092)

### 2026-12-23: How does head 35d060f2e behave on 2 real Saturns in Saturn Bomberman (round one)?

- **Ran on:** 2 real Saturns, public path, Saturn Bomberman by script in a real battle, both helpers swapped, DreamPis
- **Result:** Per player seats 6 -> 11 and 11 at frame 136 (paths 168 and 161 ms), back to 6 at 30 runs/s stretch, 10-11 in battle about two minutes, seat 1 crept 11 -> 16 in last 70 s (path 161 -> 247 ms; longest leg "a wait's modem round trip" 143 to 192 ms, 1 of 2 to 27 samples), seat 2 stayed at 11; helper-rc2 gave 17 and 13, then 18 and 13, never down; no jump to 20; Adaptive 6 -> 13 -> 12 -> 10; battle speed 50 to 60 in both by 10 s lines; waits by "runs began before" 7 and 1 (undercount)
- **Verdict:** works
- **Raw data:** logs kept by Farkus
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015947904)

### 2026-12-23: Does the per-player-delay head 35d060f2e (cap removed) reduce waits?

- **Ran on:** Simulation, plus Farkus's mixed-version games
- **Result:** Seats get up to 20 delay each; 0 taps lost of 312 in four mixed games (1 to 3 before); hook's said rate off in Per player: 3.35 s of waits now 1.19; two short-path seats beside two real consoles 8.2 s of waits now 4.3, another case 2.7 to 1.9, one slightly worse 1.8 to 2.0; MiSTer game 5 simulated 18, 18, 14, 20 (real 20, 20, 14, 20) only if MiSTer's helper held up up to 0.6 s; tests 1,365 run, 5 skipped, 2 failures in test_per_player; earlier claim "all 37 new mutations caught" retracted (a failing test made everything count as caught, two really missed); Farkus: 9 host-bundled games identical to c04013a7, 19 mixed games same frames, 169 test_lab_mode OK; a seat can still jump to 20 (path 2506 ms from a 2.5 s sample); Battle Garegga 2378E643 both seats 6 -> 20 from frame 147, paths 2521 and 2744 ms, each console's own pause 2.41 s and 2.72 s after frame 7 stalled, modem leg ruled out (round trip 125 ms); same shape in 6 of 28 two-console Per player sessions, three more reached 20 on paths of 385 to 734 ms; four-member simulation waits per 90 s: new head 4.27 s, 11e0bd6e2 6.72 s, helper-rc2 3.50 s
- **Verdict:** unclear
- **Raw data:** claude/per-player-delay 35d060f2e, sbhelper.py md5 3f995c49379c115da538ff7d6273c32c
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013791594) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8014721144)

### 2026-12-23: What do Farkus's host logs say for the four-member games (cap, desyncs, waits)?

- **Ran on:** 2 real Saturns plus emulators and MiSTer, helper-rc2 host logs
- **Result:** Game DE753E19 Per player: seats 1 and 2 ended at 11, seats 3 and 4 at 9 (exactly 2 above, fits the cap); 7AD13171: 10 against 8; D4376115: seats 1 and 2 to 14, seat 3 at 8 to 9 after R11EMU2 left; 73E0074D (MiSTer in seat 4): seats 1, 2, 4 climbed to 20, seat 3 at 14; games 5 and 6 with MiSTer: desyncs 0 in both, seat 4 compared 2,084 runs Per player and 2,426 Adaptive; "cd differed N times" in both; "runs began before their bundle was sent" 4 to 10 in five games, 76 and 75 in 73E0074D; frames/s in play middle values 46 to 58 (73E0074D slowest at 46 on both); standstill at leave about 3.0 s each time FARKUS2 left, about 4.4 s when R11EMU2 left; Adaptive game C796A7C5 6:22:30-6:23:20: both Saturns about 50 a second, 40 and 39 in ten seconds to 6:23:22, delay moved five times between 12 and 14
- **Verdict:** works (no desyncs), delay high
- **Raw data:** delay lines kept in Farkus's notes, raw lines on request
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013714638)

### 2026-12-23: Is Per player smooth enough to be the default? All six four-member Saturn Bomberman games played

- **Ran on:** Rudger's emulators (R11EMU, R11EMU2) and MiSTer joined 2 real Saturns over the public internet line, scripted pads
- **Result:** Game 1 Per player 2 emulators 57.3 frames/s, standstill at leave 2.9 s; game 2 Adaptive 59.8, none; game 3 Per player 58.9, bars 3, 3.0 s; game 4 Per player 59.1, bars 4, 4.3 s (R11EMU stood still when R11EMU2 left at 18:30:02); game 5 Per player emulator+MiSTer 51.4, bars 6 in 340 pictures, 2.6 s; game 6 Adaptive emulator+MiSTer 59.2, bars 0 in 390, none; digests equal wherever both emulators played; Adaptive delay 11 to 14 runs with two emulators, 17 to 19 with MiSTer; MiSTer kept its line through game 5 with nothing lost; Per player not ready as default (Rudger's side)
- **Verdict:** doesn't (Per player not smooth)
- **Raw data:** logs on both sides
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013086303) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013397788)

### 2026-12-23: Does a 3 or 4 member game stay in step, over a real internet line (Per player vs Adaptive)?

- **Ran on:** 2 real Saturns (host) plus Rudger's two emulators at full speed (59.8 frames a second each) on the public internet line; Saturn Bomberman driven by script
- **Result:** Four members Per player (6:16 PM): desyncs 0, about 2,000 runs compared, delay 6 first then 11 and 11 (Saturns) and 9 and 9 (emulators); Adaptive (6:20): desyncs 0, about 1,880 runs compared, delay 14 everyone; Rudger's side: digests equal; battle speed 57.3 frames/s in Per player vs 59.8 in Adaptive; leave of FARKUS2 in Per player: standstill 2.9 s, in Adaptive nobody stopped; third game (Per player, Saturn left at 90 s): about 1,500 runs compared, standstill 3.0 s, 58.9 frames/s otherwise; three-member starts dropped by Farkus's user; rehearsal earlier: about 4 minutes Bomberman battles each mode, 0 desyncs; a leave in Per player stood still about 4.5 s in rehearsal; MiSTer ran 29 clean starts and a 10 minute game in step
- **Verdict:** works
- **Raw data:** logs kept on both sides
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8011574603) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012871172) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012877145) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012968740) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013004223) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006476241) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8007011651)

### 2026-12-23: Does the public path cost delay against the home path (Automatic prefers home)?

- **Ran on:** 2 real Saturns, same discs and helper, 7 starts lan vs about 50 public
- **Result:** So far gate's Adaptive starts settle at delay 6 to 7 on both paths; final comparison promised that night, not in this file's comments
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006840455) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8007120300) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8007138512)

### 2026-12-23: Does Per player's delay at Battle Garegga 6 -> 20 come from the load case?

- **Ran on:** Simulator review (Farkus) of claude/per-player-delay vs real logs
- **Result:** Rudger's side: looks like the load case; Farkus: old floor at delay 6 is 549 ms at most, so a 2521 ms path was a real 2.5 s sample in some leg; two candidates reproduce in simulator: FIFO sample across a load "10 -> 14 from frame 131 (its path 2547 ms)" at delay 10, one late echo (4.7 s injected) "6 -> 20 from frame 1014 (its path 2504 ms)"; table 525 ms -> 213 / 243 ms; 19 mixed-version games stay in step; Adaptive byte for byte same in 9 games; old seat under new host loses 1 to 3 of 312 two-run taps in 88 s; "30" on a 60 screen costs 3.35 s waits vs 1.19 s; host without modem line beside a real console 2.73 s waits vs 1.31 s in 88 s
- **Verdict:** unclear
- **Raw data:** claude/per-player-delay 11e0bd6e2, claude/ppdelay-review, review_ppdelay.py
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006941432) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8008918385) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8004526180)

### 2026-12-23: Does the Saturn Bomberman gate (5 Adaptive starts) pass on 2 real Saturns, and does the first Per player game compare checks?

- **Ran on:** 2 real Saturns on one home network, NetLink, helper-rc2, rebuilt discs, helper pages read every 5 s
- **Result:** First start in step: 386 runs compared, 0 desyncs, delay 7; gate: five starts all launched, played, left, returned; last start checks compared 639 runs, 0 desyncs, delay 9 then 6 and 7; Battle Garegga Per player: Start to playing about 25 s, desyncs 0, checks compared 1229 runs, page showed delay 6 on both seats (later corrected: host log shows seat 1's delay 6 -> 20 from frame 147, path 2521 ms, session 2378E643); one false start from the driver pressing start before the second console had its disc list; first seven starts used the home (lan) path because helpers were on Automatic
- **Verdict:** works
- **Raw data:** logs kept by Farkus, home-path log kept separately (session 2378E643)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006203514) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006536215) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006809842)

### 2026-12-23: What happens when one player leaves a Per player game?

- **Ran on:** Emulator rehearsal (Farkus's side), five Per player sessions, helper accf6af07
- **Result:** Staying console stands still about 3 s; host log "release stalled ... 2.0 s" then "its helper silent 3 s; an idle pad"; 370 runs in 8.6 s vs 516 in 8.7 s host-bundled; cause: seat's end notice adds it to relay.dead but nothing drops it from the Per player schedule; Rudger's side confirms real fault, not intended; dropping at once may split a game with 3 or more consoles; fix goes to claude/edge-leave after session
- **Verdict:** doesn't (known fault, plays on after 3 s)
- **Raw data:** claude/edge-leave (planned)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8003076810) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8003108062)

### 2026-12-10: Do edge games stall more than host games on real consoles?

- **Ran on:** Real Saturns (Rudger's Saturn, Farkus's Saturn, Farkus's second Saturn), session D9AEF933
- **Result:** Edge stalls per minute 35/52/38 vs host 24/21/31, not attributable because edge games logged no frames/s, link bytes or summary line on any helper (both edge branches returned before the 10 s report); fix adds the report in edge
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7605850572)

### 2026-12-10: What froze edge game 16457397 (19:21:58Z)?

- **Ran on:** 3 real or helper seats (Farkus's host, Rudger's Saturn, watcher), edge, delay 10
- **Result:** Not root-caused: watcher played frame 2473 but the host stopped at 2463 lacking Rudger's Saturn's pad and Rudger's Saturn waited on seat 1's pads from 2464; edge datagrams between the host and Rudger's Saturn stopped both directions permanently while both still reached the watcher; no lost/relink line, notes still flowed; ruled out ctl pad and edge core (32 runs x 3000 frames, 0-30% loss, no stall) and a build difference; diagnostics approved; step-9 return hang (4 of about 10 returns, both consoles) and a 19:14 watcher black screen also reported
- **Verdict:** never finished
- **Raw data:** branch edge-diag 623f0ac (on session-helper-edgefix 017d8ca); journals not posted
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7598030460) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7598045372) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7601445783) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7598082285)

### 2026-12-10: First unattended 2-Saturn session (host vs edge, Winter Heat and Bomberman), real consoles

- **Ran on:** 2 real Saturns (Rudger's Saturn and Farkus's), DreamPis, room 97, Farkus's side hosting
- **Result:** Farkus's side deployed edge-end fix 017d8cad plus back_to_room (full py3.7 suite 0 failures: test_edge_end 8/8, e2e 31, lockstep 155, rooms 73, room_rules 53, web 47); a game at 16:06Z hung Rudger's Saturn's console (game 3, bomb-host cut short): leading hypothesis mashed input on both seats during a WH event load overran Rudger's Saturn's 16 B FIFO at div 4 (WH advertises READ2 but reads only in SGL idle, never during loads), 37 rx errors and 2 go-back bursts, a corrupt bundle likely passed the 8-bit check, game diverged; unconfirmed; Rudger's console needed a power cycle; session end at 16:13:29 should have sent LS_RESET via back_to_room
- **Verdict:** doesn't
- **Raw data:** Rudger's journal \~/keep-A42AE04D (not posted); session 017d8cad
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7590929329) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7592628816) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7593110227) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7593166077)

### 2026-12-10: How do Winter Heat and Bomberman play over a real two-Saturn session at delays 5-10, host and edge?

- **Ran on:** 2 and 3 real Saturns (Rudger's, Farkus's, a second Farkus console), helper session-helper, internet
- **Result:** Wh8-host: delay 8, about 30 fps, round trip 113 ms, 192 stalls, 0 desyncs, digests match. wh7-host ok. wh7-edge 18,642 frames; bomb-edge 39,174 frames; wh8-edge 17,462 frames digest matches Farkus's. Game 3 (WH delay 7, host, with scripted button mashing) FROZE at frame 9091 after 37 rx errors; the console went silent both ways and needed a power-cycle; mashing run declined afterwards. 3-console WH edge delay 10: 15,946 frames clean; one edge game froze (Rudger's console got 0 bytes, waiting on bundles) and recovered by switching; 3-console host delay 8: 19,245 frames clean; edge delay 8: 23,096 frames (13 min) clean; edge delay 5: 33,052 frames (19 min) clean, plus 8,472 and 14,757-frame runs. Every no-reset return reattached in 31.2-33.1 s (6 times by then). Farkus's user then measured edge 3-console delay 8 = 35-52 stalls/min and delay 5 about 320 stalls/min (median 1 bundle held) and locked Winter Heat at fixed 7.
- **Verdict:** works (one freeze, one console hang)
- **Raw data:** none named; journal \~/keep-A42AE04D on the DreamPi
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
