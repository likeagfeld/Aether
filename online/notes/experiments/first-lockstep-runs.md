# Sync: the first games in step

**Question:** Do consoles, emulators and a MiSTer play one game in step?

**Verdict:** Works.

**Setup:** The first sessions through the real lobby.

## Runs, newest first

### 2026-12-17: Does the connection test and paint test give the same picture on all consoles?

- **Ran on:** 2 consoles in Beetle emulator, Lite boot, line model 28800 bps / 40 ms
- **Result:** All four speeds ok (158-180 ms). Paint test: same picture, verdict yes, about 0.5 s stalled. A deliberately desynced console gave verdict no, marked DIFFERENT. A bug found: leaving the test sent the switchboard straight back in (fixed).
- **Verdict:** works
- **Raw data:** branch claude/lobby-diagnostics (7461cc8, d82b7ac)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7813655597)

### 2026-12-17: Do the emulator, MiSTer and a real Saturn show identical pictures in the Diagnostics paint test?

- **Ran on:** Real Saturn + Mac emulator + MiSTer, test mode room 97
- **Result:** Run 1 (normal): identical, delay 13, stalls Saturn 7 / Mac 16 / MiSTer 13. Run 2 (Mac line model off, MiSTer pace 694): identical, delay 11, stalls Saturn 4 / Mac 75 / MiSTer 39, so the defaults (line 14400,15; pace 1200) are better; Mac round trip 140 normal vs 614-683 with the line model off. Fixed edge settled in about 2 s. Earlier MiSTer vs Mac paint test: identical picture, checksum 0x800AFF75, delay 15, 30.7 s vs 30 s ideal; MiSTer Saturn-modem round trip 16-22 ms (emulated modem).
- **Verdict:** works
- **Raw data:** \~/sbemu (screens /tmp/diag-shots)
- **Source:** R11's private notes: aether online plan

### 2026-12-08: What did S5 show on the real Saturn at fixed and adaptive delay?

- **Ran on:** 1 real Saturn via DreamPi vs Farkus's Beetle, session S92161FE
- **Result:** 0 desyncs in every run; fixed 12 had 5,466 net stalls, fixed 15 had 0, adaptive settled at 19 with 51 stalls; late inputs almost all on the internet leg (modem legs 4-8 per run); every run peaked at 16 B/field at 10 seats. B's missed fields 3-520 per attempt (adaptive 10: 5/4, fixed 12: 520/3, fixed 15: 158/200, adaptive 4: 9/187) vs A's 0-1. 4 seats fixed 12 attempt 0: B waited 2.0 s at run 5355 and played seat 0 virtual because every copy of A's run 5355 was lost on the internet and nothing repaired it
- **Verdict:** works
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7520032662) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7520404461) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7520460810) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7520879722) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521406943) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521619207) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7522246314)

### 2026-12-03: Is lockstep worse than the game's own relay netcode for Die Hard?

- **Ran on:** Mac Beetle + MiSTer, LAN
- **Result:** Lockstep 0 desyncs in 10,296 runs, relay no visible divergence; smoothness equal (about 30 steps/s). Feel: latency about 2 x delay + 1-2 frames; lockstep delay 4 gives 9-10 frames (better than relay 13-14), delay 7 or more gives 15-16+ (worse). Adaptive delay climbed after deaths, loads and stalls and stayed high about 1 min; a 0.3 s stall caused 2 freezes and delay 4->10.
- **Verdict:** works
- **Raw data:** /tmp/ab-dh
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-03: Do 4 consoles (1 real Saturn, 2 emulators, the MiSTer) start Bomberman together?

- **Ran on:** 1 real Saturn + 2 emulators + MiSTer, internet
- **Result:** All 4 stuck at frame 0: the MiSTer's Saturn fell to the BIOS CD player after its disc said GO (0 hook packets). One unbooted seat freezes everyone. Not reproduced in 6 later MiSTer starts (2-seat, cold cache, 4-seat with bots, Die Hard, Winter Heat).
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-03: Does a real Saturn play Bomberman with an emulator over the real lobby?

- **Ran on:** Farkus's real Saturn (via DreamPi) + Rudger's emulator, internet
- **Result:** About 6 min, frame 20541, round trip 90 ms, 0 bad packets, 59.5 fps, 0 desyncs on Farkus's helper; host leave brought both back to Aether in 18 s. Earlier attempts the same day hung: Farkus's Aether froze after our Ready press, and a start stuck at 'Starting in 1' (a countdown/LOAD deadlock, fixed in Farkus's Aether).
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-03: Do two emulators (Rudger's and Farkus's) play Bomberman, Die Hard and Winter Heat in lockstep through the real lobby?

- **Ran on:** 2 emulators (Beetle with modelled NetLink), real helper, room -1, internet
- **Result:** Bomberman: 60 frames/s, frame 7660 at 2.5 min, round trip 83-93 ms, delay 10, 0 bad packets, 1 go-back, digests 0-20999 equal on both; host leave stopped at frame 57567 (about 16 min) and both were back in Aether in 35 s. Winter Heat reached its title screen in lockstep. Die Hard first try FAILED (helper picked the relay path from a title mismatch and a double HELLO killed the pair); second try after the fix played 9,702 frames, round trip about 110 ms, 15 go-backs, 1,665 Saturn stalls, 0 bad packets (23-45 frames/s on the first run).
- **Verdict:** works (Die Hard needed a fix)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-02: Does Megamix run in lockstep from Aether on a real Saturn?

- **Ran on:** 1 real Saturn + emulator, public lobby
- **Result:** Megamix lockstep D8A70D4D ran: 60 fps, input delay 10, round trip 126 ms, 0 go-backs, reached character select.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-01: Does the first Aether Online build dial, join the lobby and let two machines meet?

- **Ran on:** 1 real Saturn (NetLink via DreamPi) and an emulator
- **Result:** Aether dialled 199469, CONNECT 14400, said HELLO 'AETHER', sent 5 games, reached lobby room -1. Rudger created a public Fighters Megamix room and the emulator (v261202 discs) joined.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
