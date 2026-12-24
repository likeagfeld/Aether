# Delay: a fixed delay for Winter Heat

**Question:** Which fixed delay does Winter Heat need between two real Saturns?

**Verdict:** Settled: no fixed delay any more, it follows the room.

**Setup:** Real play at fixed delays 6, 7, 8 and 10.

**Read this first:** The fixed 10 was a guard after a desync whose cause was never found (see [winter-heat-desync](winter-heat-desync.md)).

## Runs, newest first

### 2026-12-10: Is Winter Heat at fixed delay 7 or 8 running at full speed on two real lines?

- **Ran on:** 2 real Saturns, DreamPis
- **Result:** Delay 8 host and edge about 30 f/s; delay 6 and 7 at 27-36 f/s; Rudger's side first called this half speed then corrected: WH's own notes say frames/s counts runs and 30 is full speed (WH steps on slSynch at 30 Hz); the 60 f/s sweep was withdrawn; no stall timing says what a player sees; an old MiSTer WH session also stopped at run 16618 on a black screen after rx errors rose to 75, same signature as Rudger's Saturn's game 3
- **Verdict:** works
- **Raw data:** patches/winter-heat/NOTES.md:134 and :158
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7594454005) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7594495135)

### 2026-12-10: Smoke test from Farkus's side: how did the same run look there?

- **Ran on:** 2 real Saturns, same smoke test 152B75B7, Farkus's seat 2
- **Result:** Keep-line on launch reattached 26.1 s after LOADING; 0 go-backs, 0 bad packets, 0 drops, 0 rx errors; stalls 14.6 per 100 frames vs 8.2 at delay 6 on Rudger's side; Farkus's helper reported round trip 196-213 ms and loop 229-264 ms vs Rudger's side 117-121 in-game; digests 0-599 97d55e5d20616ca6, 0-1199 5c36bfa19740e533, 0-1799 ace03036f01927c1, 0-2399 c9278e1654fb7d37, 0-2999 7c400c3bcab607a3, 0-3599 86dacb8813bed75d, 0-4199 1cf239e535ac4816, 0-4799 f5e82e5627cf0d18, 0-5399 933d92ce29a60588; two sides disagree on RTT/stalls
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586809948)

### 2026-12-10: Smoke test: Saturn vs Saturn Winter Heat at fixed delay 6 in room 97 (Rudger's side numbers)

- **Ran on:** 2 real Saturns (Rudger's hosting, Farkus's seat 2), NetLink, public internet, DreamPis
- **Result:** 5,751 frames, 0 desyncs; steady 27 frames/s; in-game round trip 87-95 ms; about 3,500 stalls; Rudger's side concludes delay 6 is too low for two real modem legs (loop needs about 8); ended by host switch to LINK TEST; warning: companion end on a running lockstep game leaves both consoles waiting forever (power cycle needed)
- **Verdict:** works
- **Raw data:** digests every 600 bundles posted by Farkus's side (match 152B75B7)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586777184) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586809948)

### 2026-12-10: First Saturn-vs-Saturn Winter Heat at fixed delay 6: how smooth is it?

- **Ran on:** 2 real Saturns (Rudger's and Farkus's), helper hosting
- **Result:** 27 frames/s, in-game round trip about 87-95 ms, about 3,560 stalls by frame 5240, 0 desyncs; delay 6 too low for two modem legs, simulation said about 8. Proposed WH fixed delay 8.
- **Verdict:** works (too low)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-10: Why was Winter Heat laggy and stuttering on Saturn vs Mac emulator? Is delay 6 better than the pinned 10?

- **Ran on:** 1 real Saturn vs Mac emulator, fast-serial card
- **Result:** The lag came from a game-specific fixed delay of 10 (a guard against the earlier 7DCCCA07 split). At delay 6: frames/s 13-44 at times, about 245 stalls in 90 s, in-game round trip 96-113 ms (same as at 10). User: 'seemed better', 'best I've done ski jump', later 'better, still not perfect'. Delay 6 is about the floor for Saturn vs emulator (one-way about 100 ms).
- **Verdict:** works (better, not perfect)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: Is Winter Heat fixed delay 10 or 6 better in a real game?

- **Ran on:** 1 real Saturn + DreamPi vs Mac Beetle, room 97
- **Result:** Fixed delay 10 was the lag Rudger felt; delay 6 (helper copies only): stalls per 100 frames 10 vs 6 = 1.9 vs 8.2, in-game RTT 105/122 ms vs 117/121 ms, 0 desyncs either; Rudger: best ski jump so far, better still not perfect, no visible stutter
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7577984557)
