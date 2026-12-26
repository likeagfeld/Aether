# Modem: serial speed between Saturn and modem

**Question:** Does a faster serial port between the Saturn and its modem shorten the round trip?

**Verdict:** Works on a NetLink (84 ms instead of 95-121); unusable on the Japanese Saturn modem.

**Setup:** The Saturn's UART divisor sets the speed: 8 = 14400, 4 = 28800, 3 = 38400, 2 = 57600. The disc and the program that dialled must use the same one. Round trip measured by the helper with the link test disc.

**Read this first:** This is not the line speed (see [modem-line-speed](modem-line-speed.md)). **The sources disagree on the gain:** the link test of 2026-12-09 gave 84 ms against 95-121; the Diagnostics Tool on 2026-12-17 (10 s each) gave 104-107 against 115, and play showed no visible gain. **Never done on hardware:** the steps H1-H7 of 2026-12-11, and 57600 with compression off.

## Runs, newest first

### 2026-12-25: Can a console at 28800 and one at 14400 play in one room with the same discs?

- **Ran on:** Emulator, two consoles from Aether, claude/link-speed; one modem answers ATI0 as a SEGA NetLink, the other as the MiSTer's daemon
- **Result:** Dialled at 28800 and 14400 by themselves. Blast Chamber and Saturn Bomberman started, were played for 45 s and left; both consoles back in the room 20-21 s after the press on the same call, every program at its call's speed on the first try. A third game was not reached: the test script pressed the leave combination in Aether itself and hung up. No round trip was judged: this emulator has no real modem
- **Verdict:** works (emulator only)
- **Raw data:** \~/sblab/link-speed/emulator; claude/link-speed 5105e45d
- **Source:** R11's own run

### 2026-12-17: Does the Diagnostics Tool run on two consoles at four serial speeds and show a result table?

- **Ran on:** 2 consoles in Beetle emulator
- **Result:** Full flow ran through the room page. Both consoles redialled at all four speeds (Fastest/Faster/Fast/Standard, divisors 2/3/4/8) and kept their seats, every speed valid, table shown on both TVs. Earlier real result quoted: divisors 2 and 3 worked on the 12-10 SBLINKF.
- **Verdict:** works
- **Raw data:** branch claude/lobby-diagnostics (170d469, 036a9ba)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7811097598)

### 2026-12-17: What does the Diagnostics serial profile do to the real NetLink round trip?

- **Ran on:** 1 real Saturn, NetLink, DreamPi (V.32bis 14400, modem INVENTEC MP1.00), 10 s each
- **Result:** Fastest 105 / Faster 107 / Fast 104 / Standard 115 ms. In real play, Fastest serial gave no visible gain over Standard (adaptive delay 7-11 either way).
- **Verdict:** works (small gain)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan

### 2026-12-11: Does Aether really dial at divisor 4 on a NetLink, and does the per-console divisor logic work?

- **Ran on:** Mac Beetle rig (emulator), not hardware
- **Result:** Found existing bug: Aether never dialled at 4, saturn_io_session_begin(0) re-inits the UART at 8 so AT/ATZ went out at 28800 but the init line and ATD at 14400; fixed and pinned by test_dial_divisor; per-console divisor proven only on the Mac rig; hardware A/B steps H1-H7 (the Japanese Saturn modem at 8, stale dte=4, NetLink 4 vs 8, Satiator check time, MiSTer, hang-up with INI deleted) still to do
- **Verdict:** never finished
- **Raw data:** branches claude/per-console-divisor fef1c68 then c1e17ba, Aether claude/per-console-dte a07acacc
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7614286272) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7621029448)

### 2026-12-10: Clean A/B of div 4 vs div 8 on Farkus's line with same SBLINK defaults

- **Ran on:** 1 real Saturn (Farkus's), Japanese Saturn modem, CONNECT 14400, solo LINK TEST
- **Result:** Div 4 (14:47Z): round trip plateau 16.9 s, about 241 B/s up; div 8 (igr-room 28001c4d rebuilt at div 8 + SBLINK div 8, 15:03Z): median 101 ms, p90 105-118, about 973 B/s both ways, 0 lost, 0 not sent; launch keep-line reattached in 16.8 s at div 8
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7590399442)
- **Second record of this run:** Divisor 4 was WORSE: 196-213 ms vs 97-114 ms at divisor 8 on the first test; Farkus's solo link test at divisor 4 was UNUSABLE: round trip climbed to a 16.9 s plateau, about 60 B/s down, 607 lost, CTS never low (no flow control); divisor 8 gave 103-113 ms. So the divisor must be per modem. Rudger's in-room link test at divisor 4 gave about 110 ms median. (R11's private notes: aether online plan log to 20261214 (archive))

### 2026-12-10: Is serial div 4 usable on Farkus's Japanese Saturn modem (14400) (solo LINK TEST)?

- **Ran on:** 1 real Saturn (Farkus's), Japanese Saturn modem, DreamPi, Aether 0deb2e36 + SBLINK 8c1c4c5f div 4
- **Result:** Helper round trip climbs from 3.2 s to a 16.9 s plateau; only 58-65 B/s reaches the Saturn (not sent line full about 12/s); Saturn side down about 60 B/s, lost 607, overruns 0, framing 0, CTS low 0, fields/s 17.5; div 8 on the same line 103-113 ms; so div 4 unusable on this modem; corrects the earlier 196-213 ms in-game guess
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7589941347)

### 2026-12-10: Does div 4 help Rudger's NetLink on a V.32bis 14,400 line (re-check after Farkus's side asked)?

- **Ran on:** 1 real Saturn (Rudger's), NetLink, DreamPi, SBLINKF
- **Result:** SBLINKF serial 28800 (div 4) with +MS=10 (CONNECT 14400): median 84 ms, p90 86-90, 36 samples; same SBLINKF at div 8 with V.32bis about 95-102 ms, p90 about 118 (both about 03:4xZ, same stream settings); the earlier relayed in-room SBLINK figure of about 110 ms used different stream settings so it was not an A/B; gain comes from serial rate not V.34
- **Verdict:** works
- **Raw data:** smoke_journal2.log mentioned only
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587590910)

### 2026-12-10: Does the serial divisor 4 vs 8 change in-game round trip on a Japanese Saturn modem (14400)?

- **Ran on:** 1 real Saturn (Farkus's), Japanese Saturn modem, DreamPi
- **Result:** Div 4 in-game rtt 196-213 ms (smoke test, WH, delay 6, Rudger's helper hosting) vs div 8 link test median 103-113 ms and in-game rtt 97-114 (lab disc, delay 4); Farkus's side then corrected: the two were NOT measured with the same settings and there is no div-4 link test on their line, so the divisor effect is a hypothesis; Rudger's side NetLink data 84 ms at div 4 vs 100-121 at div 8
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587000649) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587149335) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7587204468)

### 2026-12-10: Does a faster modem leg (div 4, RTT 84 ms) help edge and host in the sim?

- **Ran on:** Simulation, base moved -18.8 ms each way
- **Result:** At 1440 B/s window 1.0: 10 players edge 12/13/15 vs host x2 16-17/17-18/18, 6 players edge 12/13/15 vs 16-18/17-18/17-19, about 2 frames off both; at 2880 B/s 10 players edge 12/13/16-17 vs host x2 16-18/17-18/18-19, 4-9 overruns per 5 min with half-field gap; edge pauses a little more on some seeds (25 vs 0-13 per 10 player-hours)
- **Verdict:** works
- **Raw data:** branch aether-sim cb1bde2
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7583869796)

### 2026-12-09: How does the Saturn UART serial speed change round trip time?

- **Ran on:** 1 real Saturn (SBLINKF LINK TEST) + DreamPi, vs Mac Beetle
- **Result:** Div 8 (14400) on V.34 14,400: RTT median 121 ms p90 133; div 8 on V.32bis 14,400: about 100-107 ms p90 about 118; div 4 (28800) on V.32bis 14,400: median 84 ms p90 about 88; 38400 on V.34 28,800: median 84 ms p90 85-98; NetLink does connect at 28,800 and accepts +MS=10; the 14,400 cap was the Saturn's DTE rate not the modem; at fast serial line rate does not change RTT
- **Verdict:** works
- **Raw data:** branches claude/fast-serial, claude/play-modem
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7566498594) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7577984557)
- **Second record of this run:** Serial 14400 = 100-121 ms; serial 28800 = 84 on a 14400 line; serial 38400 on a real 28800 line = 84 (line speed itself gains nothing). Error correction off = garbage, 2 of 2 calls. (R11's private notes: modem setting measurements)

### 2026-12-09: Does 28800 work on a real NetLink, and does the serial speed or the line speed matter?

- **Ran on:** 1 real Saturn, NetLink, SBLINKF test disc, DreamPi with V.32bis forcing off
- **Result:** SBLINKF with Serial 38400 + V.34 28800: CONNECT 28800 on both sides, link-test round trip median 84 ms, p90 about 98, 0 lost over about 60 s (vs V.34@14400 121 and V.32bis@14400 107). Serial-speed matrix (40/36 samples each): serial 28800 or faster with V.34 28800: median 84, p90 85-86; serial 28800 on a V.32bis 14400 line: median 84, p90 86-90; serial 14400 on V.32bis: median about 95-102, p90 about 118, min about 81. Conclusion: the Saturn's serial speed is the lever; the line rate does not matter at fast serial. The 14400 cap was the Saturn UART divisor, not the NetLink. NetLink accepts +MS=10 from the Saturn side.
- **Verdict:** works
- **Raw data:** none named; reference lists SBLINKF 2026-12-10 (#20 comment 06:56Z)
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
