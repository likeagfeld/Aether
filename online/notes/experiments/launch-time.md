# Launch: how long a start takes

**Question:** How long from choosing a game to its first step, and what costs the time?

**Verdict:** 33 s down to about 17 s on a MiSTer; the cover read was the cause.

**Setup:** Time from the menu's LOADING to the disc's HELLO, on real Saturns, a MiSTer and the emulator.

## Runs, newest first

### 2026-12-22: How long from LOADING to HELLO on real Saturns with and without the cover read?

- **Ran on:** 2 real Saturns (Farkus's side), 38 starts
- **Result:** Discs since Beta 5 (with cover read) 33 to 38 s; same games before it 15 to 21 s; a disc without a cover 14 to 17 s. Rudger's real Saturn: game discs 32-34 s, Diagnostics disc (no cover) 14 s. So the cover read very probably fails on real Saturns at every start.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7975879175) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7973843803)

### 2026-12-22: Does the rewritten launch-return-speed branch cut launch and return times?

- **Ran on:** MiSTer and Mac emulator; no real Saturn yet
- **Result:** MiSTer disc load to HELLO 33.8 -> 16.7 s; emulator leave press to back in room 18.4 -> 10.2-10.8 s; emulator solo leave to library over 14 -> 9.1 s (MiSTer and solo from Dec 19-20, room figure today). Real Saturn game discs 32-34 s LOADING to HELLO, Diagnostics disc 14 s; about 14 s expected after the fix. Repeats the 12-20 figures after rebase; the 4 s loading minimum commit was dropped.
- **Verdict:** works
- **Raw data:** branch claude/launch-return-speed (4193f5764)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7964589368)

### 2026-12-22: Do the launch and return speed-ups work with leave-silence, room-ghosts and room-load-redial combined?

- **Ran on:** Emulator, branch 4193f5764 + three others
- **Result:** Leave press -> room 10.2-10.8 s (Bomberman, Death Tank, Winter Heat); six leaves OK as host and guest; other player released 1.6-2.2 s (9.3 without leave-silence); LOADING->HELLO 11.7-12.8 s with the 4 s minimum back.
- **Verdict:** works
- **Raw data:** /tmp/combo (scratch)
- **Source:** R11's private notes: aether online plan

### 2026-12-20: Do the cover-read, loading-screen, stub and warm-entry changes speed up launch and return?

- **Ran on:** MiSTer and Mac emulator (Beetle)
- **Result:** Cover fix: MiSTer load->HELLO 33.8 -> 16.7 s; emulator 12.2 -> 11.6 s. Loading screen: room LOADING->HELLO 12.2 -> 8.0 s; solo A press -> launcher 4.8 -> 1.1 s. Stub no longer waits for drive open: press->room 17.2 -> 12.3 s. Warm entry: room return 11.2 s (was 18.4), solo return 9.1 s (was >14). Found that a game left by the stub can hold a BIOS semaphore (0x06000B02 = 0x80) that hangs the next direct-boot launch. Rig note: stock rig forces a console reset on unmount, so the return had never run on it; a modified copy was used.
- **Verdict:** works
- **Raw data:** branch claude/launch-return-speed (512e89833)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7896825679)

### 2026-12-20: How long does a game disc take from LOADING to HELLO on a real Saturn?

- **Ran on:** Real Saturn on Rudger's DreamPi (log), plus MiSTer
- **Result:** Rudger's log: every game disc took 32-34 s from LOADING to HELLO since Dec 15 (21 launches), against 14 s for the Diagnostics disc. MiSTer reproduces it: load->HELLO 33.8 s, Diagnostics disc 15.2 s; the first sector read never completes and the count loop runs out. Not measured on a real Saturn with the fix.
- **Verdict:** doesn't
- **Raw data:** branch claude/launch-return-speed
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7896825679)

### 2026-12-19: Where do the 23.9 s of a Bomberman launch go?

- **Ran on:** Emulator (Bomberman, build 35cc384fb), external clocks
- **Result:** Press start to first game run 23.9 s: launcher 6.4 s (4 s loading-screen minimum), BIOS boot 0.7, old loader chain 2.9, switchboard start 1.5 (1.2 fixed wait), HELLO->GO 0.85, GO->hook ready 3.9, game start->first run 7.5. MiSTer load->HELLO 16.7 s, GO->running 11.2 s. Direct boot (CWX) forced on the emulator: 12.0 s, not faster. Real Satiator swap time and hardware stage sizes unmeasured.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan

### 2026-12-19: Why does launching a game take about 33 s?

- **Ran on:** MiSTer (measured) and Mac emulator; real Saturn inferred
- **Result:** Cause: the disc room's COVER.BIN read. MiSTer load to HELLO: with cover 33.8 s x4, without cover 16.7 s x3, Diagnostics disc 15.2 s x4. Emulator: with cover 12.2 s, without 11.6 s (does not reproduce). The first sector never arrives (read_sectors returns -5, the loop runs all 0x100001 polls). Fix (call first, cover after, 90-frame limit): MiSTer 16.7 s; the read failed because answer registers read within a few instructions of command-done returned zeros (reader now waits 256 loop turns). Real Saturn expected about 14 s, UNMEASURED.
- **Verdict:** works (MiSTer)
- **Raw data:** branch claude/launch-cover-timing (102db048e, 35cc384fb)
- **Source:** R11's private notes: aether online plan
