# Play: evenings on real Saturns

**Question:** What happened when people really played?

**Verdict:** Works; six Saturns across the country, 16 minutes in step.

**Setup:** Real Saturns over the public internet.

**Read this first:** The six-Saturn game is dated 2026-12-16 in one place and 12-17 in another.

## Runs, newest first

### 2026-12-24: Do the release's discs play a four-member Saturn Bomberman smoothly over the internet?

- **Ran on:** Two real Saturns (Farkus's, pads untouched), two emulators and, in game 3, R11's MiSTer; final discs, helper 5e66d6a8, public internet, 15:44 to 16:10 Eastern
- **Result:** Three games, all four seats taken, no difference between the consoles in any. "Battle" is the time in play.

| | Session | Mode | Members | Battle | Frames a second | Delay in play | Differing checks |
|---|---|---|---|---|---|---|---|
| 1 | 3A2FEF0D | Per player | 2 Saturns, 2 emulators | 67 s | 59.2-59.7 | each its own | 0 (Farkus's log) |
| 2 | 4923326F | Adaptive | the same | 61 s | 59.4-59.5 | 13-14 | 0 (Farkus's log) |
| 3 | BD398165 | Adaptive | 2 Saturns, 1 emulator, MiSTer | 172 s | 59.7 | 17-19 | 0 of 4,292 |

  No standstill in any battle and no jumping background in about 2,000 battle pictures from the emulators. **Not explained:** game 3's higher delay. Nobody played with a pad on the Saturns; the presses came from scripts, and game 3 waited at the character screen until a press for player 4 came.
- **Verdict:** works; Per player ran with four members for the first time without standstills or jumps, for one minute
- **Raw data:** `~/saturn-online/block-1224/games-20261224` and `~/sblab/gamestart-cd/today/logs/game3` on R11's Mac
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8046474148)

### 2026-12-23: Do Saturn Bomberman and Winter Heat press tables drive a game into real play with nobody at the pads?

- **Ran on:** Emulator pair (Farkus's side) and 2 Saturns
- **Result:** Winter Heat reaches first event at run 909/910 (both sides hosting); Death Tank Zwei stuck on its name screen, rewritten; old Saturn Bomberman table pressed Start before title on rebuilt disc; no run-numbered press function found for 9 games; Farkus loses holds of 2 to 4 runs about one time in ten; Rudger's side: holds of 5 frames in menus, 2 to 4 too short; driver uses screenshots every 1.2 s; real play in Rudger's runs: Bomberman 10 minutes five battles, Winter Heat, Keriotosse level select into a match
- **Verdict:** unclear
- **Raw data:** claude/active-player online/rig (whsession.py, whpresses.py, whturns.py)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8009377738) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8009457937)

### 2026-12-23: How did the real-Saturn day (22 games, both modes) and the six-player games go?

- **Ran on:** 2 real Saturns + 2 emulators (+ the user's MiSTer), internet path, about 50 starts, 18:15-18:45 four-player games
- **Result:** All 22 games launched, in step, left and came back. Six Bomberman games played to the end with emulator and MiSTer in the game. Adaptive smooth (59-60 fps, no bars, delay 11-19). Per player: 51-59 fps, playfield jumps ('bars', a late scroll write after a wait), 3-4 s standstill per leave. Per player NOT the default until fixes are in. An earlier six-Saturn game (Dec 16, ADBCD405) mostly ran at 57-60 in 74 of 95 windows; the bad moments waited for seat 5 (a Lite disc on a Fenrir), and the host (Pi 3 at 600 MHz) was strained.
- **Verdict:** works (Per player jumps)
- **Raw data:** \~/saturn-online/internet-block/evening-20261223
- **Source:** R11's private notes: aether online plan

### 2026-12-17: Did six real Saturns play Bomberman across the country in step?

- **Ran on:** 6 real Saturns, NetLink, Adaptive (stated as a correction on 12-23)
- **Result:** About 50 frames a second, no desync, no jumping picture
- **Verdict:** works
- **Raw data:** logs of 17 December mentioned, not located
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013729590)
- **Second record of this run:** Played 16 min, about 50 fps, no desync, no jumping picture (also 3DD 3P smooth, Winter Heat and Keriotosse OK). DreamPi returns 7 of 9 worked (2 Bomberman failures: no byte after reset). Silvergun start failed because the Lite disc does not send MY_GAMES. (R11's private notes: aether online plan)

### 2026-12-16: What does the host log of the six-Saturn game (ADBCD405) show?

- **Ran on:** 6 real Saturns, host a Raspberry Pi 3 Model B capped at 600 MHz of 1,200 with low-power warning
- **Result:** Status-line lateness against 10 s: 2 seats 101 lines median +6 ms, 95% +33, most +44, over 50 ms 0%; 3 seats 35 lines +6/+15/+16 0%; 4 seats 105 lines +9/+23/+31 0%; 6 seats 94 lines +22/+64/+111, 16% over 50 ms; 74 of 95 windows ran at 57-60 frames/s, 21 under 55 (11 of them with no console waiting); frames 20,000-20,500: 45.9 frames/s no waits, then 42.3 frames/s waits by seat 37/2/26/61/0/63, last pad in seat 5's 373 times seat 1's 42, delay 15 -> 16 at frame 20,254; whole game last pad in by seat 2,595 / 2 / 40,690 / 0 / 9,509 / 0, waits by seat 101 / 73 / 141 / 213 / 39 / 186, seat 2 left at frame 28,746; late pads 877,674 not a measure of lateness (about 17 a frame repeats); desyncs 0, resends 0, delay 14-17; cause of slowness not proven, no CPU logged
- **Verdict:** unclear
- **Raw data:** host log of session ADBCD405
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8017472866)

### 2026-12-16: How did the six-Saturn Saturn Bomberman game (session ADBCD405) look from Farkus's guest logs?

- **Ran on:** 6 real Saturns, NetLink, Rudger's helper hosting, Farkus's guests FARKUS (seat 2) and KRVG (seat 3); logs of 16-17 Dec (Farkus gives Dec 16 23:37-23:54 ET, Rudger's side earlier said 17 December)
- **Result:** Guest status lines on time: FARKUS 52 intervals median +4 ms max +145 ms, KRVG 95 intervals max +25 ms; mean 57 frames/s from 6th window (60 in 36 of 48 windows FARKUS, 72 of 91 KRVG), pairs of windows at 47-50; share of windows under 55 frames/s: 2 seats 13 of 118 (FARKUS host) and 1 of 16 (Rudger hosts), 4 seats 11 of 68 and 5 of 28, 6 seats 10 of 47 and 17 of 90; delay 8-13 (2 seats), 10-15 (4), 14-17 (6); console waits per 1,000 frames 0.32-0.35 (2), 0.25-0.36 (4), 0.52 FARKUS / 1.04 KRVG (6); slowest windows frames 20,000-20,500 at 39 and 42 frames/s, KRVG console counted 26 waits; no CPU figures logged then; cannot clear the host
- **Verdict:** unclear
- **Raw data:** Farkus's DreamPi and KRVG logs (1,717 + 984 and 936 + 1,254 lines searched)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8017369753)

### 2026-12-16: Can a game start when one seated player's Lite disc lacks that game?

- **Ran on:** Real Saturns, NetLink, public internet
- **Result:** Silvergun start at 04:56Z failed: the seated player's Lite disc has only Bomberman, so that console never sent HELLO and the start ended at frame 1320. Cause: has_game() returns True when a peer's game list is unknown.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7796515407)

### 2026-12-16: Can a Lite disc (one game) on a Fenrir keep pace in a 6-player game?

- **Ran on:** Real Saturns incl. one Saturn on a Fenrir running Lite Bomberman, NetLink, public internet
- **Result:** The Fenrir player ran Lite Bomberman in the 6-player game and kept pace the whole time.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7796515407)

### 2026-12-16: Do 2, 4 and 6 player games work on real Saturns over the public internet, and how large is the input delay?

- **Ran on:** Real Saturns (Rudger's DreamPi/Saturn plus other players), NetLink, public internet
- **Result:** Saturn Bomberman 2P, 4P and 6P; the 6P game ran about 16 min. Input delay 14-17 frames; one player's console asked for the most every time (16-17 against 10-13 from the others). Bomberman dipped to about 50 fps for a few seconds every minute or two. Three Dirty Dwarves 3P about 6 min, steady 60 fps, no call drop. Winter Heat 2P about 13 min. Keriotosse 3P. Felt slower at 6P but very playable.
- **Verdict:** works
- **Raw data:** none named (asked for that player's helper log 04:37-04:54Z)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7796515407)

### 2026-12-14: Does Aether Online Lite (Saturn Bomberman disc without Aether) work between two consoles?

- **Ran on:** Beetle rig (emulator), 2 consoles booted straight from the disc, no Aether
- **Result:** Both reached the lobby and the room, create/join/start all worked; after a leave the console reset and Beetle's BIOS showed its CD player (likely the rig's tray handling), Start Application booted the disc, it called back and the player was back in seat P2; the emulated modem dropped across the reset so this proves the redial path not the same-call reconnect; full return ran on the build before 4d17fbf's menu-row change, v0.11 only run to its lobby; v0.10 superseded because it stopped on orange at a leave; left for hardware: burned CD-R on a chipped console, same-call reconnect through a real DreamPi, TV room screen, disc swap, TOSEC md5
- **Verdict:** unclear
- **Raw data:** branch aether-lite 0d96c50, feed SBBOMB v0.11 target Track 01 6d9178422f2df52b936d660c77492724
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7723153221)

### 2026-12-14: Do the released discs work on two real Saturns (first release test)?

- **Ran on:** 2 real Saturns, Aether beta 1 and beta 2
- **Result:** OK: Silvergun 2P co-op incl. return, Guardian Heroes versus in sync with characters unlocked, Fire Pro S about 4,800 frames, Oasis in sync past the intro, Megamix unlocks, Keriotosse, Radiant Silvergun round. Bugs: Garegga and Cho Aniki returns fail (magenta, 'Aether not responding'); Oasis no clone spawned (P2 pad inert); Daytona relay A+B+C+Start ignored; VF2 full SYSRES return; GH levels not unlocked, GH reset when a session started without P2; 3DD launch dropped the call (no byte after LOADING, redial about 1 min) then played, return worked; Cho Aniki: 80 s unskippable movie stall, 70 s second stall, one player sprite; VF2: 20 s START window eaten by an 11 KB save transfer.
- **Verdict:** works (with defects)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan

### 2026-12-11: Do Bomberman, Winter Heat, Die Hard and Guardian Heroes start and return on two real Saturns (human test)?

- **Ran on:** 2 real Saturns (Rudger's, Farkus's), host Farkus, room 97, helper d742485
- **Result:** Bomberman played, return clean. Winter Heat B49EAA0D (stop 13380, delay 7) played, return reattached in 18 s but the Aether screen SHOOK; Die Hard 29913841 same shake. Guardian Heroes 23089C27: Rudger's hook sent no run for 30 s after GO, host black. The shake reproduced offline with retail Megamix and Dead or Alive + A+B+C+Start (pure Aether return bug): root cause a leftover 28 MHz / 352 clock; fix SYS_CHGSYSCK(0). GH no-show was the host's 90 s first-run rule (intro 126 s+).
- **Verdict:** works (with defects)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
