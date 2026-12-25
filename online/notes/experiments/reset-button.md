# Launch: the Reset button

**Question:** Does the console's Reset button still work after a direct start?

**Verdict:** Froze; fixed on the emulator. With the new helper it leads back to the room there; not tried on hardware.

**Setup:** The emulator with real BIOS images.

## Runs, newest first

### 2026-12-24: Does a Reset in a game started from an Aether room lead back to that room?

- **Ran on:** Emulator (one console, a scripted second player), the released discs, helper of claude/reset-to-room. The console's real Reset button (an NMI), not a power cycle
- **Result:** Blast Chamber back in the same room and seat 32 s after the press, Winter Heat 37 s (disc's HELLO after 13.7-13.8 s, then the way back to Aether 17.1 s); a normal leave after that: room after 10.6 s. The call stayed up, but this emulator also keeps it through a SYSRES, which the way back ends in. On a real Saturn a SYSRES loses the call, so expect a redial there
- **Verdict:** works (emulator only; the time on a real Saturn is unknown)
- **Raw data:** \~/sblab/reset-to-room; claude/reset-to-room fc20bb62
- **Source:** R11's own run

### 2026-12-24: Does the Reset fix (cell written before enter_ip) restart the console in the emulator?

- **Ran on:** Emulator (one console, US boot ROM)
- **Result:** Old program frozen / fixed restarts: Blast Chamber from disc lobby (no call), Winter Heat from disc lobby, Blast Chamber from an Aether room, Guardian Heroes from an Aether room all frozen -> restart; Winter Heat from room not run old, restarts fixed; "frozen" = processor stayed in patch and picture unchanged for 25 s; kept word 0x06000D00 before press with old program, 0x2650 with fix; normal start, leave and return from room: back 10.4 and 10.8 s after press (10.6 and 10.8 s in last launch check); Farkus rerun: old disc stays in the patch in 25 of 25 looks, new disc restarts (button's interrupt raised by hand); table words equal in US 1.00a and Japanese 1.01 dumps; European and other Japanese ROMs unchecked; at fault by Rudger's count 7 discs, 6 only if cell dirty, 9 no SYS_INIT; not run on a console
- **Verdict:** works (emulator)
- **Raw data:** claude/disc-reset 5801fa247; switchboard.bin md5 d9a3ef0ea1dd7a001d799b3e97bc2637
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8021259237) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024522269) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8022593487)

### 2026-12-24: Why does Reset freeze a game started by the disc's own front end?

- **Ran on:** Emulator (Beetle, US 1.00a ROM), rebuilt Blast Chamber disc booted alone, START in its lobby
- **Result:** Reset gave one unchanged picture for 20 s (1 picture in 1,200 fields); retail Grid Runner restarts the BIOS (control); cause: boot IP SYS_INIT then game's IP SYS_INIT again keeps the patch cell as chain word so the Reset hook calls itself (PC 0x06002E3A); control run with chain word 0x06000D54 poked back to 0x00002650 120 fields before the press: BIOS restarts, 222 distinct pictures in next 900 fields, disc back in its own lobby 30 s later; Reset pressed in a chamber during play: picture stands still not black (1 picture in 900 fields) while Farkus's user saw black on the real console; static read of discs: 6 of 22 run SYS_INIT twice (Battle Garegga, Blast Chamber, Burning Rangers, DoDonPachi, Guardian Force, Winter Heat), 1 variant (Guardian Heroes), 15 of 22 not affected by reading
- **Verdict:** doesn't (freeze on emulator, cause found)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8019776237) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8020122790) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8020487882)

### 2026-12-24: Does the disc-reset fix stop Reset freezing games started by the disc's own program?

- **Ran on:** Emulator, branch claude/disc-reset 5801fa247
- **Result:** Reset froze games started by the disc's own program (7 of 22: SYS_INIT in both IPs); with one write before enter_ip the old build freezes and the fixed build restarts; return unchanged. Not on a console.
- **Verdict:** works (emulator only)
- **Raw data:** \~/sblab/disc-reset
- **Source:** R11's private notes: aether online plan

### 2026-12-23: Does the Reset button freeze after a direct (CWX) boot, and does writing 0x060002DC fix it?

- **Ran on:** Beetle with real ROMs (V-Saturn 1.01 J and US 1.00a), l1_lbtest harness
- **Result:** AO launcher, Grid Runner: CWX boot then Reset frozen 20 s on both ROMs; JHL boot Reset restarts. BIOS boot: Reset restarts. SYS_EXECDMP after direct entry also frozen. Button live (RESD = 0 at entry; vanilla Formula Karts resets). Fix writes ROM 0x111C to 0x060002DC: Grid Runner Reset restarts; test_cwx 85 pass. Not run: console, real menu return, 14 discs with a variant SYS_INIT.
- **Verdict:** works
- **Raw data:** branch claude/reset-loop (AO d56f850e + 1 commit)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7982786270)
