# Delay: the player whose turn it is (Winter Heat)

**Question:** Can the console whose turn it is play without waiting for the line?

**Verdict:** Works on the emulator (277 to 44 ms); not yet judged on hardware here.

**Setup:** Winter Heat, where one player competes at a time in six of eleven events. The console on turn uses its own buttons at once.

**Read this first:** Idling the other player alone gained nothing. A three-hour bench was stopped after a few minutes and proves nothing.

## Runs, newest first

### 2026-12-23: Is active-player finding A (extra delay with switch on) fixed, and does it hold on the emulator?

- **Ran on:** Simulation (simulated clock) and emulator, two consoles, Winter Heat disc 7CF192AF
- **Result:** Delay in runs off / before / now: 30 ms 4/4/4, 55 ms 6/7/6, 90 ms 8/13/8; stalls per console 90 ms off 5,7 before 15,17 now 5,7; C: 30 said on 60/s screen 3,577 of 3,594 runs (was 3,117); emulator 5.5 minutes on: no desync, delay 9 to 5 first event (another report: 6 then 5 on, 8 then 5-6 off), round trip about 110-145 ms; Mac busy (52-54 fields/s, about 26 runs/s vs 30); could not reproduce Farkus's 60-then-30 6 vs 5 (37 comparisons same); census of rate byte not run; cause: 8-run start delay halved at run 11 and repeats timed as line delay
- **Verdict:** works
- **Raw data:** claude/active-player df8643153
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8001026684) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8001875214)

### 2026-12-23: Does the Winter Heat active-player feature leave delay and play unchanged when nobody plays alone (Farkus re-review at 234360a)?

- **Ran on:** Host harness, simulated clock, containers; no emulator or Saturn
- **Result:** Switch off vs hook without feature: rows equal over 1198 runs, bundles equal, 6,800 B each console identical; rate 15 and 20 runs/s with 30 said: 400 and 300 ms first seconds vs 800 and 600 ms off, then 200 ms both; waiting player START +10 runs when pressed 20 or more runs before turn end; finding A: switch on gives more delay than off: 55 ms line 7 runs vs 6, 90 ms line 13 vs 8, 30 ms equal, stalls 15-17 vs 5-7; B: 1-run tap lost 1 to 8 runs into own turn, 5-run press lost at 1 to 3, held button played 16-18 runs late (0.53-0.60 s at 30); C: 30 said on a 60 screen: 2,900 stalls, 3117 runs in 60 s vs 3594 (13% slow); test_lockstep 1 failure of 180 once on Python 3.7, cause unknown, not repeated (branch head 1 in 2 reruns)
- **Verdict:** unclear (A and C real faults)
- **Raw data:** claude/active-player 234360a
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7998224315)

### 2026-12-23: Does the Winter Heat active-player pass the emulator sessions the test sheet asked for?

- **Ran on:** 2 Beetle consoles, simulated 14400 modem line, match id 06AAC79E
- **Result:** Menus, speed skiing, all of ski jumping (turns 1, 2, 1, 2): 18 of 18 checks. Player 2 leaves in own jump: 18 of 18, other stood still 8.0 s then played on. Player 2 leaves in player 1's jump: 18 of 18, player 1 never stopped. 0 desyncs, 0 bad packets, equal digests in all three. Jumper's press reached the game in 37-46 ms (median), 63 at worst; every press read exactly once in menus (28 of 28 and 19 of 19). Changing jumper took 261 ms (median of three), 638 worst; on 12-22 measured 171-208; Mac was busy, to be looked at again. An earlier try ran while the Mac was busy (24.8 runs/s against 30) and was repeated. Not run: real Saturn, line errors, more than two consoles, events after ski jumping, census of 0x060FFC12.
- **Verdict:** works
- **Raw data:** branch claude/active-player 6c6bd85
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7995150496)

### 2026-12-23: Does the Winter Heat active-player hook pass a full event on the emulator?

- **Ran on:** Emulator (Rudger's side), two consoles
- **Result:** Full event: 18 of 18 checks, 0 desyncs, turns changing both ways; leave cases being repeated because the Mac was busy. Hook final at 347acb7a unless they show something.
- **Verdict:** works
- **Raw data:** branch claude/active-player 347acb7a
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993365249)

### 2026-12-23: Does the Winter Heat helper (active-player) do well around turns (simulation)?

- **Ran on:** Simulation, 55 ms line, 30 runs/s
- **Result:** Four press patterns with menus off play exactly as with the feature off, press for press, same runs in 40 s. Costs around a turn: new skier's taps 1-6 runs into their turn lost; waiting player's START up to 10 runs (0.33 s) later; tap in last 7 runs of another's turn 1 run later; held button as turn starts counts as one press within 10 runs. At 13-20 runs/s the first seconds of an event now get about half AO's delay. 71 of 71 mutations caught. Census of 0x060FFC12 waits for the emulator; merged build not run on an emulator or Saturn.
- **Verdict:** unclear
- **Raw data:** branch claude/active-player 234360a
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7990874156)

### 2026-12-23: Does the Winter Heat active-player hook stay in sync, and what do two pads in a menu do?

- **Ran on:** Python harness, two discs, 55 ms lines, Session harness
- **Result:** Mixed rooms (AO helper host/guest, console without LS_ACTIVE host/guest, 3 seats): 0 desyncs, 1150 runs each. Menus with two pads pressing, 60 runs/s, taps 4 runs every 24: off 45/45 + 45/45 at 11 runs, 2392 runs in 40 s; on seat 2 made 45 played 60 (15 twice), seat 1 0-15 runs late, 1965 runs in 40 s. Periods 46 and 62: off 23/23 + 18/18; on seat 2 made 18 played 23. Holds of 6 runs every 80: off 6 long at 11 runs, on 1 run long at 15-16 runs. 30 runs/s taps 2 runs every 12: off 58/58 + 58/58 at 7 runs; on 30/58 + 57/58. One driver only: 0 late, 58/58. Rate said: a game under its nominal rate (MiSTer 13-20 in events) gets up to 2x the delay. A LOCAL seat byte 2, 3, 9, 40, 200 was taken (9+ read outside the row). On AO helper turn byte counted as drops (64 shown, 0 real), shared slot 5,826 rx errors vs 2 real. Several mutations stayed green. Menus then taken out of the design.
- **Verdict:** doesn't
- **Raw data:** branch claude/active-player 7a9226f4b
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7985772595) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7986398160)

### 2026-12-23: Does the Finding A change leave behaviour identical when the switch is off, and do its tests fail when the code is wrong?

- **Ran on:** Emulator/host suites, mutation check
- **Result:** Switch off: digests identical old vs new at 0.03, 0.055 and 0.09 (heat30, menu, turns). Mutations: 19 of 20 caught; one missed ('a wrong word is taken up again') and then caught in a follow-up (1 of 1). test_active had 1 non-zero exit in the first suite listing.
- **Verdict:** works
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-finding-A
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-finding-A/mutations_2.txt

### 2026-12-23: Does a 3-hour 'presses' run of the Winter Heat bench finish?

- **Ran on:** Emulator, 2026-12-23-075530
- **Result:** Started (limit 180 min) and was stopped by SIGTERM after a few minutes: 'this run proves nothing'.
- **Verdict:** never finished
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-075530-winter-heat-two-consoles
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-075530-winter-heat-two-consoles/RESULT.txt

### 2026-12-23: Does the active-player hook for Winter Heat pass on two emulated consoles (turns, skier, waiter)?

- **Ran on:** Emulator (Beetle pair, kit receive-calls), disc match 06AAC79E, runs 6, 5 and 5 min
- **Result:** Turns run (074139): all PASS: 4 turns seats 1,2,1,2 granted and closed, 3,405 frames alone 0 wrong, skier press to action median 46 / worst 62 ms over 115, pause at change of skier median 261 / worst 638 ms over 3, menu presses read once (seat 1 median 259 / worst 335 ms, seat 2 165 / 224), bench 29.6 runs/s, 0 desyncs, 0 bad packets. Skier run (same time): skier median 46 / worst 67 ms over 72; seat 2's menu presses FAILED (93 made, 1 read) and the bench ran slow (24.8 runs/s, contention). Rerun (084212): skier median 37 / worst 63 ms over 63, bench 29.4 runs/s all PASS; seat 2 left in the middle of its turn, seat 1 stood still 8.0 s (limit 12) then carried on 2,460 runs. Waiter run: skier median 45 / worst 49 ms, seat 1 menu presses median 378 / worst 383 ms, all PASS; result RESULT 0.
- **Verdict:** works
- **Raw data:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-074139-winter-heat-two-consoles, 2026-12-23-084212-winter-heat-two-consoles
- **Source:** \~/Projects/scratchpad/aether-delay-evidence/2026-12-23-074139-winter-heat-two-consoles/RESULT.txt; .../2026-12-23-084212-winter-heat-two-consoles/RESULT.txt

### 2026-12-22: Does active-player never grant a console alone play in a concurrent Winter Heat event?

- **Ran on:** Mac emulator, 39 min through all eleven events, two seats
- **Result:** Equal digests, 0 desyncs, 37,118 frames played alone and none wrongly, 0 of 16,432 heat runs alone. Earlier rule ("exactly one turn byte set") could be fooled in four ways (refused grant idled racer's pads about a delay's length; turn-end run bundled alone; pads lost after a heat; leftover turn bytes let last skier play results screens alone and 7 frames at short track's start). One refused grant at the start of snowboard froze both consoles about 1 s. Not run with more than two consoles; winter-heat/test_hook.py not run.
- **Verdict:** works
- **Raw data:** branch claude/active-player (836c7169a)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7950855956)

### 2026-12-22: Does "active player" (one console plays alone while others idle) cut input delay in Winter Heat?

- **Ran on:** Mac emulator (Beetle), line model 14400,15, up to four consoles
- **Result:** Skier's press-to-game 277 -> 44 ms median (54 worst) in ski jumping, 34/61 in downhill. Menus: cursor 217 -> 49/58 ms; another pad's press lands at about 340-370 ms and takes over. Change of skier: outgoing console pauses 171-208 ms on black screen; 1 of 15 taps lost in a turn's first 2 s. Equal digests and 0 desyncs in every session, including four consoles, a 26,400-frame six-event session, and 2% damaged line frames. Not fixed: active skier's own leave freezes the others for the 8 s leave wait; a waiting player's Start pauses about 570 ms after the press.
- **Verdict:** works
- **Raw data:** branch claude/game-feel-audit (72c7547ac)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7942705704)

### 2026-12-22: Does active player in Winter Heat hold across all events, menus and four consoles?

- **Ran on:** Emulator, two to four consoles, 39-min bench, line damage 2%
- **Result:** Menus: cursor 217 -> 49/58 ms (main menu), 216 -> 50/56 (options); another pad's press 339/373 ms, none lost, previous driver pauses 126-148 ms. Skier change: outgoing pause 246-254 -> 171-208 ms; lost first taps 3/15 -> 1/15. Event start: speed skiing first taps 365-379 -> about 200 ms. Four consoles sync (0x060601FC); 26,400-frame six-event session 0 desyncs; with 2% damage menu worst 91 ms, one skier change 347 ms. On the final branch: all eleven events seen (six one-at-a-time, five concurrent), 39-min bench, 37,118 frames alone, none wrongly, 0 desyncs, skier 44 ms. Open: the skier's own leave froze the others 8.0 s; on four consoles the host's console trailed a remote skier 220-490 ms; one 488 ms tap in skeleton; a refused grant at snowboard start froze both about 1 s.
- **Verdict:** works (emulator only)
- **Raw data:** /tmp/gfa_evidence (volatile); branches claude/game-feel-audit (72c7547ac), claude/active-player (e84d84d87)
- **Source:** R11's private notes: game-feel audit

### 2026-12-21: Does the hook version of active player work in Winter Heat?

- **Ran on:** Emulator, line 14400,15 (and 14400,60)
- **Result:** Skier's press-to-game 277 -> 44 ms median / 54 worst in ski jumping (87 presses), 34/61 in downhill; change of skier freezes the outgoing console once for 208-329 ms; presses in the 0.3-0.6 s after a turn flip are ignored; followers run 108-136 ms behind (worst 289) and stall on 2-14% of runs; 0 desyncs, equal digests. On 14400,60: skier still 43 ms, handover pause about 520 ms. A waiting player's Start lands about 570 ms after the press (normally 280). Not run: four seats, leave combo, events after downhill, loss/jitter.
- **Verdict:** works (emulator only)
- **Raw data:** branch claude/game-feel-audit (130c7974a, 4534b9633, 60b773ff3, f44b5eded)
- **Source:** R11's private notes: game-feel audit

### 2026-12-21: Is a helper-only 'active player' (zero delay for the seat whose turn it is) worth building for Winter Heat?

- **Ran on:** Emulator, two Beetle consoles, line model 14400,15, ski jumping at 30 runs/s
- **Result:** Press-to-game reaction median/worst ms: fixed 7 = 270/281; Adaptive with the pin removed = 411/429 (worse: sat at 11, raised on the 60/s screens, not lowered for 2,000 runs); seat 1 at 4 runs with seat 2 at 7 = 178/181; seat 2 dropped + seat 1 at 4 = 170/181; seat 1 at 3 failed (200+ stalls per 800 runs). 0 desyncs. Floor is the active console's own modem loop (102-134 ms). The rig adds its own 25-55 ms. Helper-only version not worth building.
- **Verdict:** doesn't (helper-only); the hook version later built
- **Raw data:** branch claude/game-feel-audit (f712b26ae rig online/rig/whactive.py)
- **Source:** R11's private notes: game-feel audit
