# Modem: what happens when the Saturn reads too slowly

**Question:** Does the modem drop or hold bytes when the Saturn's 16-byte buffer is full, and does reading twice a field help?

**Verdict:** A real NetLink holds them; reading twice helps where there is room.

**Setup:** More bytes a field than one read can take, on the FIFO step of the lab, and models of the same.

**Read this first:** The emulator's and the MiSTer's first line models dropped bytes, which was wrong; the hold model replaced them.

## Runs, newest first

### 2026-12-09: Does reading the UART from an interrupt in Death Tank and Die Hard break during CD access?

- **Ran on:** Not yet run (raised as open risk)
- **Result:** Unverified; WH notes warn against UART reads during CD access; bench replays to show
- **Verdict:** never finished
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7558608846)

### 2026-12-09: How much FIFO window does reading at two VBlank edges buy (edges 39 lines apart)?

- **Ran on:** Simulation (helper FIFO model, 7 changing 2-byte pads, 14400 line, +-3 ms jitter, every phase)
- **Result:** Worst bytes lost by window in fields: 0.75=424, 0.9=269, 1.0=176, 1.1=12, 1.2=0, 1.35=0; so the edge-placed second read buys about 10% not half; window set to 1.35; a mid-field timer read (about line 112, window about 1.0) would be needed to approach the sim's 0.75
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7558608846) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7559039112)

### 2026-12-09: Can ls_read2 with a chained VBlank handler fit in the free hook code of Bomberman, Guardian Heroes and Megamix?

- **Ran on:** Build / link of hook code
- **Result:** Free hook code at 5aa31af: Bomberman 75 B (link fails, needs about 150 B), Guardian Heroes 28 B plus 176 B tail region, Megamix 8 B, other seven 1.2-13.5 KB; later Bomberman minimal stub still needs about 124 B vs 75 free, about 50 B to be freed; Bomberman attempt parked, these three read once
- **Verdict:** doesn't
- **Raw data:** gist 9c3c2b966eaf (likeagfeld secret gist 9c3c2b967cea63277f91663de85a5be5): read2_bomb_wip.patch, ls_vbl.h.wip.txt, edge_progress.md
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557247093) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557946132) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557802374)

### 2026-12-09: Does the second FIFO read per field (ls_read2) consume the bundle at the same step, and does it stop overruns?

- **Ran on:** Simulation / unit tests (aether-read2 bf5293a)
- **Result:** Bundle consumed at the same step with one read or two in all 5 hook build shapes; 24 B/field overruns one read but never two; busy guard works; test_lsnet 27/27; py37 test_lockstep 145 pass
- **Verdict:** works
- **Raw data:** branch aether-read2 bf5293a
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7556264624)

### 2026-12-08: How much FIFO headroom do 10 seats have at one read versus two reads per field?

- **Ran on:** 1 real Saturn (S92161FE) and emulator
- **Result:** 10 seats at one read per field ran p99 14-15 B (max 16) against the 16-byte FIFO, about 1 B headroom; FIFO x2 peaked at 11 B per read, S4 FIFO x1/x2 HOLD x1/x2 DECODE XOR all ok at attempt 0 on real hardware
- **Verdict:** works
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7521406943) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7520460810)

### 2026-12-07: How closely does the new hold line model reproduce the real FIFO test?

- **Ran on:** Simulation / rig (hold model fitted to the real run)
- **Result:** Real hardware: 0 overruns, 0 gaps, about 16 taken per field, 1542 B held. Old model: 1383 overruns, 351 gaps. Hold model headless (14400, 120 ms): 0/0, about 16, 1581 B held; through dlink (14400, 15 ms): 0/0, 1459 B; best fit first at 120 ms one way, later changed to 60 ms (120 starved the FIFO after each release); at 60 B per field no overruns, sender slowed once about 767 + 4096 B held (4096 is an assumption)
- **Verdict:** works
- **Raw data:** branch lab-rig-hold, aether-lab-mode 1698ce8
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7497905647) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7502552893)

### 2026-12-05: Does a real NetLink drop or hold bytes when the Saturn's FIFO is full?

- **Ran on:** 1 real Saturn, NetLink, DreamPi, CONNECT 14400 (FIFO x1 and x2 steps)
- **Result:** FIFO x1 at 18-22 B offered per once-a-field read: 0 overruns, 0 pattern gaps; taken capped at about 16 B per field, most any read got 17 B; backlog about 1.4 KB across steps 5-7 and none lost (1542 B held at the end per the later fit). The real NetLink holds bytes, never drops them; the emulator and MiSTer rigs' no-flow-control model was wrong
- **Verdict:** works
- **Raw data:** session S43C0ED3, gist ffceab749a4e4a3eaa0413f45eb6de9d, branch claude/fifo-hold-test
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7451433040) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7494404656) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7497905647)
- **Second record of this run:** HOLD: FIFO x1 steps 4-7 (16-22 B offered per once-a-field read): 0 overruns, 0 pattern gaps, taken capped about 16 B/field (1921/120), backlog about 1.4 KB over steps 5-7 exceeded the 767 B ring and still no loss. The real modem holds bytes; our MiSTer core's drop and the rig's 'FIFO overrun' model are wrong. (R11's private notes: aether online plan log to 20261214 (archive))
