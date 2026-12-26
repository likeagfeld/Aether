# Game: Burning Rangers

**Question:** What was tried with this game alone?

**Verdict:** Works; the freeze of 2026-12-21 never reproduced.

**Setup:** Two real Saturns and the emulator.

## Runs, newest first

### 2026-12-26: Is everything open without a save, and does it stay in step?

- **Ran on:** Emulator, two consoles compared step by step, no save on either. No modem line model
- **Result:** MODE SELECT with all five rows, all missions in the menu, the mailbox empty. Mission 2 from the menu, 3,700 steps, and the sub-game, 2,300: no difference
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/unlocks/br`: summary.txt; `claude/unlocks` 44f887f8, next match id C0392131

### 2026-12-23: Does Burning Rangers pool layout (1,022 entries) keep two consoles in step?

- **Ran on:** Two-console mission with separate views (Farkus's side, host-side; not on a Saturn)
- **Result:** Every held step equal, 0 desyncs in 604 checks; pool's own code does write where Mission 1 was thought clean (seat 0 in 15 runs, seat 1 in 12)
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7998814774)

### 2026-12-23: Does the Burning Rangers boot intro play in step with either player's Start skipping it, and does a lost bundle in a movie work?

- **Ran on:** 2 Beetle consoles, rig
- **Result:** Second seat's Start at run 300: both leave at 333; then title, menus, Mission 1: 2,401 runs, 598 checks, 0 desyncs. With --hold and one CD 150 ms slower: 2,016 steps compared (about 1,450 in Mission 1), memory equal except the skipped intro's leftovers (two low-RAM ranges masked). Nobody presses: both leave at 2,689, 4,840 runs, 1,207 checks, 0 desyncs. Partner gone in intro: leaves 2 fields after press. Lost bundle in a movie (two bundles lost on each console at runs 150 and 300, one CD 150 ms slower): each hold over in 40-41 fields, both leave at 530, 221 checks, 0 desyncs; G.mfield does not stand still.
- **Verdict:** works
- **Raw data:** branch claude/movie-skip-ports (5ce751dd)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7984986431)

### 2026-12-23: Can the Burning Rangers freeze report live at the lower pool cap (0x060CFA80)?

- **Ran on:** Beetle, Mission 1 walking as player 1
- **Result:** No: the lower cap drops polygons. Plain walking wanted 725 entries in one frame: 15 refused there, 40 over 7 runs. The published cap 0x060CFBE8 holds exactly 725 with no margin; no refusal in three v0.5 runs. Corrects the earlier "highest pool entry" figures: a refused entry does not move the pool, so they hid this. Report cost on against compiled out, Mission 1 with fires and both rangers, 3 timings, 2,148 runs each: -1, 0 and 0 fields; vblank call median 33 cycles, max 99. Legend of Oasis UART bound (76 B) and movie STALL (about 72 B) fit if its hook starts at 0x06002EF0 (zero in retail IP, nothing wrote there in 2,300 runs).
- **Verdict:** doesn't
- **Raw data:** branch claude/br-vblank-leave
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973444135) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973565866)

### 2026-12-22: Does the Burning Rangers freeze reproduce, and what does the vblank leave and freeze report cost?

- **Ran on:** Beetle, v0.4, P1's console, Mission 1's first door console, about 10,000 runs
- **Result:** The Dec 21 freeze did not reproduce. Leading hypothesis, unproven: UART reads 0xFF and lsnet.h's unbounded read loop never ends (forcing it gives every symptom). Ruled out: hang in ls_wait, parser looping on bad bytes, pool overwrite, last delay change. Cost, Mission 1, main CPU cycles from VBlank-In's call to return: 35 mean (64 max) per field against 72 for the leave alone; fields for runs 1000-1798: 2,796 against 2,797 before. Calling the report every field dropped (287 cycles, 10 more fields). Legend of Oasis and Guardian Heroes leave while the partner is gone in 5 fields (old hooks never left). Report takes BR's hook from 520 B free to 100 B. Not measured: real Saturn, other ports.
- **Verdict:** unclear
- **Raw data:** branch claude/br-vblank-leave (9b123a02)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7966724712)

### 2026-12-22: Burning Rangers v0.5 session over the internet path between Farkus's two Saturns

- **Ran on:** 2 real Saturns, public internet, Burning Rangers v0.5 (the "before" for delay-as-time)
- **Result:** About 13 min, 19 digest checks equal up to frame 11,400, no freeze, delay mostly 4 (start 6 -> 8 for 1.5 min, one 4 -> 8 spike, a minute at 3). Host A+B+C+Start: both stopped at frame 12913; one Saturn reattached in 5.8 s, the other in 34.5 s (its card runs the Dec 18 menu build; not checked as cause).
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7951836572)

### 2026-12-22: Does Burning Rangers v0.5's own online save and release layout hold in a seat pair?

- **Ran on:** Beetle rig, two consoles
- **Result:** Own save: game's save at Mission 1's results rewrote the host's BRANGERS_ON only; host's retail B_RANGERS__ unchanged and the seat's backup RAM byte for byte as before. Release-layout seat pair (Mission 1, save, MODE SELECT, VS MODE, arena, test hit, A+B+C+Start; 3,652 runs): 0 of 3,535 runs differ; polygon pool 321,524 / 335,398 entries tried, 0 dropped; highest end 0x060CE080, 7 KB under the cap. Hardware not checked.
- **Verdict:** works
- **Raw data:** branch claude/br-v05 (merged to AO as v0.5, match id 91E8401E)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7948327415)

### 2026-12-22: Does Burning Rangers v0.5 hold up (polygon pool, Mission 4 desync, door, boot intro)?

- **Ran on:** Beetle two-console rig, emulator only
- **Result:** Polygon pool cap 0x060CFFE8 -> 0x060CFBE8: 0 drops in 3,191,755 adds over 13,724 runs (Missions 1-4, Versus, LIMIT 90 % fires); highest end 0x060CF838, 944 B under the cap; 357/357 shots identical. Mission 4 round-13 desync root-caused: debris emitters emit "8 + a leftover register" pieces; at run 8,578 seat 0 emitted 34/36, seat 1 12/8; fixed by starting each emitter at 127; Missions 1-4 seat pair 9,464 of 9,464 compared runs equal. Boot intro auto-skipped: title at field 1,775 instead of 6,952. Hardware test planned, not done.
- **Verdict:** works
- **Raw data:** branch claude/br-v05 (b3d33a8)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7937894244)

### 2026-12-21: Why did the Burning Rangers v0.4 session freeze on Farkus's home LAN?

- **Ran on:** 2 real Saturns on Farkus's two DreamPis, linked over the LAN, session 7A3AE9D7, v0.4 (D3F6BC28)
- **Result:** Bundles from the host stopped at frame 5642 (host's last run 5637, frame 5637 + delay 4 + 1). Helper link never lost for 8.5 min (a 15 s silence check worked on two other peers). Host log: run 5479 at 124 ms round trip, 0 bad packets, 0 rx errors, 0 naks; run 5637, 8938 packets, 80483 B up; then 0 B/s both ways, same 8938 packets, no STALL, no error, no carrier line. The other Saturn kept sending about 1.4 packets/s (13 B/s). Host screen: music kept playing, A+B+C+Start did nothing, P1 stood next to a door's activation switch. Read as a hung game, not a dead line, but unproven; cause open for v0.5. Confounds: a DreamPi log read over SSH 5 s before, another rig helper linked in the same lobby. The user saw LAN-only freezes once each in Winter Heat (earlier, no log) and this one, never through the internet; one 13-min clean internet session is not proof.
- **Verdict:** unclear
- **Raw data:** Farkus's DreamPi logs /var/log/daemon.log (session 7A3AE9D7)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7952516293) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7953222866) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7953894918)

### 2026-12-18: Can Burning Rangers v0.2/v0.3 fixes be confirmed to stop the restart desync?

- **Ran on:** Emulator only
- **Result:** V0.3: near clamp on map transforms, touch damage fixed, restart desync cause found (stream camera timed cuts by each console's CD stream position and drew 2 RNG numbers per cut). Seat pairs differ 0 of 4,214 (game over + restart) and 0 of 4,785 runs.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7858689685)
