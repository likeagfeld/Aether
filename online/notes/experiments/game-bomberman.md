# Game: Saturn Bomberman

**Question:** What was tried with this game alone?

**Verdict:** Works; six real players in step.

**Setup:** Two to six consoles.

**Read this first:** See also [jumping-playfield](jumping-playfield.md) and [real-play](real-play.md).

## Runs, newest first

### 2026-12-31: Do the discs, the new menu and the scripts for January 2 work together, also in two rooms at once?

- **Ran on:** One set of discs from feef066c (Saturn Bomberman, Winter Heat, Sega Rally Championship Plus) and the menu of the same commit. The MiSTer, one or two emulated consoles with a disc, and an emulated console started from a prepared card, pressed over its helper's remote pad
- **Result:** Bomberman for three into a battle at 60 steps a second (with the discs of 7b2f1fde); Winter Heat for three; Sega Rally for two into a race; Winter Heat (Mac, MiSTer) and Bomberman (card, second Mac player) at the same time in two rooms. 0 desyncs reported by the hosts, the host's end brings everybody back to the room each time. The remote pad reaches a running game and works a menu
- **Verdict:** works (emulator and MiSTer). Not tried: a real Saturn, the DreamPi, more than four consoles, the normal lobby
- **Raw data:** `~/sblab/jan2/evening/out`

### 2026-12-31: Do the pads of a multitap work the room screens, and does nothing change without one?

- **Ran on:** Emulator, two consoles in a room; `claude/room-multitap` at 4bb45b2c, before it the same room at 90e5d897
- **Result:** Before: six pads on a tap did nothing. After: each of the six moves the cursor, also a tap on port 2 beside a pad; of two full taps pads 5 and 6 of the second don't. Without a tap the reading is the same in every made-up answer. A play of 6,500 steps with a plain pad: 0 desyncs, back in the room after 13.7 and 8.6 s
- **Verdict:** works (emulator). Not tried: a real multitap
- **Raw data:** `~/sblab/multitap`

### 2026-12-30: Does it run between a real Saturn with the WiFi adapter and another house?

- **Ran on:** Farkus's real Saturn with the real adapter (player 1), an emulated console on our Mac with the helper of 02736e34 (host, script as player 2), over the internet through the normal lobby; the adapter's disc A3215DBE, Adaptive
- **Result:** Game 1, the adapter on a far WiFi access point: 6,545 steps, 7 to 49 steps a second, delay 30, 67 % of the time spent in waits of 50 ms or more. Game 2, on a near one, nothing else said to be changed: 11,400 steps with a whole battle, 59 to 60 steps a second outside loads, delay 11 to 14 after the first seconds. 0 desyncs in both (1,073 and 2,719 steps compared). Round trip about 100 ms in both. In game 2 at most 3 steps came only through a repeat; game 1 has no record of single datagrams. By their count 1,993 sends failed on the adapter in game 1, none in game 2
- **Verdict:** works on a real Saturn with a good WiFi signal; one game each, two players
- **Raw data:** `~/sblab/farkus`: game1-*, game2-*, `gaps.py`, `dg.py`

### 2026-12-23: Does the movie skip work for Saturn Bomberman?

- **Ran on:** 2 Beetle consoles, rig
- **Result:** Second seat's Start at 150 with bundles lost on each console and a CD delay: both leave at 165; Start at 100: both at 115; no press: both at 2,485; 10,210 runs, 1,623 checks, 0 desyncs in the three. Partner gone in the movie: A+B+C+Start resets within 30 fields; line status 0xFF: within 20. Normal two-player game: story movie left at 1,950 on both, Stage 1-1 with both playing to game over: 4,502 runs, 560 checks, 0 desyncs, 45 of 45 screens equal. Ending movie not run; skew not run.
- **Verdict:** works
- **Raw data:** branch claude/movie-skip-bomberman 71ef37d2
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7984986431)

### 2026-12-23: Third pass: is the Saturn Bomberman hook home 0x06003400-0x06004783 written in the world-clear, ending and attract loop?

- **Ran on:** Beetle, retail and built disc
- **Result:** Boss beaten (forced: health 6 to 1) plus world-clear plus world 2, ending and credits, whole attract loop (12 demo slots, 145,000 fields, run 197,600): 0 writes into the home, image unchanged, CD loads seen in each (retail 251,397 fields, built offline 236,811; totals 653,436 and 456,173). Game has no password screen. Not covered: bosses of worlds 2-5, final boss by play, stage-select, armed two-console play, real Saturn.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7982920115)

### 2026-12-22: Is Saturn Bomberman's hook home (0x06003400-0x06004783) ever written by the game?

- **Ran on:** 1 Beetle console, retail disc and built disc
- **Result:** Retail disc: no store or DMA into the home or seed words in 402,039 fields (stage clears, world-1 boss fight, Master Game floor, Battle, Series, world 4). Built disc offline: 0 writes in 0x06002EB0-0x06006000 over 219,362 fields. Armed run: 19,697 fields, only the hook writes its home. Positive controls passed twice. Not covered: world-clear, ending, two-console or modem session, hardware.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7974829060)

### 2026-12-22: Modem run 2: what do the Japanese Saturn modem settings do to line round trip and loss?

- **Ran on:** 1 real Saturn, Japanese Saturn modem to a DreamPi, Diagnostics Tool, the lab plan for that modem, session S5F4F40E
- **Result:** Line RTT median/p90/p99 ms: default 99.8/115.3/134.1 (lapm, v42bis, 0 loss); v32b 99.8/115.9/130.7; default again 99.9/117.8/133.5; ec_comp_off 75.9/89.5/104.7 but loss 1.06%, 38 lost, 2 damaged at the Saturn, 0 resent (CONNECT 57600/V32B/NONE/14400). v32 (9600) pings about 313 ms and v22b (2400) about 328 ms with spikes 640, no line row. Direct rows (CONNECT 14400/9600, no LAPM) connect but the Diagnostics Tool hangs up within 1 s and redials every time. EC off saves about 24 ms but loses packets even on a short local cable; not proposed as default. Overruns 0 and framing 0 on the Saturn.
- **Verdict:** unclear
- **Raw data:** \~/modemlab/results-20261222.tgz on Farkus's DreamPi
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7951008254)

### 2026-12-18: Saturn Bomberman session started on the session helper while Farkus's console sat unattended

- **Ran on:** 2 real Saturns, NetLink
- **Result:** Session at 18:37Z ran at 60 fps with delay 10-13 while one console sat idle on the title screen; Farkus's side said idle time should not feed the delay comparison.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7849997210)

### 2026-12-12: Does Bomberman online v0.2 (retail-like menus, host-only save write) work?

- **Ran on:** 2 Beetle consoles (emulator rig), v0.2 on main 9af37a6
- **Result:** Story and Battle played, 0 desyncs, host-only write verified; Bomberman hook area now 0 B spare; Master and Battle saves not shared yet; BIOS write time on real hardware unmeasured; SBBOMB Track 01 default 926b8eba, aether 65eda091, feed v0.2 untested on hardware
- **Verdict:** works
- **Raw data:** main 9af37a6
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7661565574)

### 2026-12-12: Do Bomberman's story and battle menus work online with host-only saves?

- **Ran on:** Emulator rig, 2P
- **Result:** Story 2P and Battle: 0 desyncs. Hook full (0 B spare). Not run on hardware.
- **Verdict:** works (emulator only)
- **Raw data:** /tmp/bombmenus
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
