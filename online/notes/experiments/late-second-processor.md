# A second processor that runs late (Megamix, Vipers, Virtua Fighter 2)

**Question:** Do these fighters split when one console's second processor is a little slower, and do the fixes hold?

**Verdict:** All three do. All three are fixed on the emulator. Nothing tried on a real Saturn.

**Setup:** `rig/twocon.py`, two emulated consoles, equal input, game memory compared at every step (`--hold`). One console's second processor runs a fixed number of cycles behind (`--slave-lag`), or its main processor pauses just after it has handed over a job (`--master-stall`, `--stall-at`). These options are in the rig copy named below, not in the repo. 200 cycles are about 7 microseconds. How far two real Saturns are apart has not been measured. A console with `--slave-lag` also shows fewer steps per second, so these runs say that a race exists, not how often it happens.

**Trap:** a pause at the address where the job is posted does nothing, because it comes before the write. Take an address the main processor writes afterwards.

**Raw data for all runs:** `~/sblab/drive-waits-2026-12-24` on Rudger's Mac: `summary.txt`, one folder `out-TAG` per run (tags below).

## Runs, newest first

### 2026-12-24: Does Megamix's repaired final version hold (new5)?

- **Ran on:** Emulator, `claude/vipers-second-processor` 9fe96050, 4,000 to 6,500 steps a run
- **Result:** 0 failed checks in 18 runs: blows 200, 500, 800 cycles late on console 1 and 300, 800 on console 2, an uneven line, throws by either side, the wall script (600 late, uneven line), Candy against Candy. Fighters equal at every compared step; sparks (0x06075DBC) and a stage word (0x06099025) differ, display only. From power-on nothing foreign writes into the new code after the program is loaded. Same speed: 9,785 fields for 4,500 steps
- **Verdict:** works (emulator)
- **Raw data:** w-*, q-*

### 2026-12-24: Do the final versions hold (each step reads the other fighter in a copy)?

- **Ran on:** Emulator, `claude/vipers-second-processor` 8c1a4d3f (VF2 new3, Vipers new4, Megamix new4); before that 65983df3 (VF2 new2) and 43d5c215 (Vipers new3)
- **Result:**
  - Virtua Fighter 2: equal at every step in 5 runs of 3,000 steps (crouch 100 and 800 cycles late or with an uneven line, player 2 throwing 300 late on either side). The version before was equal in play in 10 runs, but in 4 of them player 2's head differed in the replay (steps 1565 and 2214). Same speed as before
  - Vipers: equal at every step in 8 runs of 3,500 steps (blows up to 800 late, throws by either side). Same speed
  - Megamix: **hangs at the title, step 0, 3 of 3 runs.** The new routines lie in the window heap at 0x0606C770, which the game clears at its start (0x0600CC8A)
- **Verdict:** Virtua Fighter 2 and Vipers work (emulator); Megamix doesn't yet
- **Raw data:** z-*, y-*, k-*; menus m-opt, m-pau, m-sel, y-menu. x-* was meant as Megamix with the copy, but that commit did not have it: those 7 runs repeat the second fix, all without failed checks
- **Lesson:** watch the memory for new code from power-on, not only during a fight

### 2026-12-24: Does guarding split Virtua Fighter 2?

- **Ran on:** Emulator, Akira guarding, Lion attacking, 2,500 steps, release hook
- **Result:** Yes, in a small way. Guard held, uneven line alone: at step 848 player 2's head angle differs (0x06063256 and 0x06063258, written at 0x060122CE and 0x0601226E: the head turns towards the opponent), and with it a hit sphere (0x060E03D3). Guard pressed anew every 15 steps, 300 cycles late: the same at step 844. Guard and crouch together, uneven line: no difference, the read at 0x06008D20 came after the write all 80 times. The read at 0x0600933A never occurred. 0 of 625 checks failed in all three
- **Verdict:** open, a second place beside the crouch
- **Raw data:** vg-g, vg-p, vg-cg, vh1

### 2026-12-24: Do throws split Megamix with the second fix?

- **Ran on:** Emulator, Akira against Tokio, throws by either side, 3,700 to 4,500 steps; second processor 300 cycles late, or an uneven line
- **Result:** No difference in the fighters, 0 failed checks. The thrower's step does write the other fighter's position (0x060654E4, ten steps in two throws), but in the throws looked at the other step wrote its own value last each time. One stage picture word (0x06099014) differed once
- **Verdict:** works for these throws; other throws not tried
- **Raw data:** th-0, th-1, th-300, th-j, tw-0, tw-1, tw-j, tw-100

### 2026-12-24: Does crouching during an attack split Virtua Fighter 2?

- **Ran on:** Emulator, Akira crouching over and over, Lion attacking, 3,000 steps; release hook, and the hook with the hit-test fix
- **Result:** Yes. With an uneven line alone (`--jitter 0:0.4`, processors untouched) player 1's position and frame count part at step 1109; with 100 or 300 cycles at step 807, both hooks alike. Player 1's step reads player 2's frame count (0x060632B6 at 0x06008D20) while player 2's step counts it: 11 times before, 17 times after, by as little as 57 cycles. The difference stays, but the same rounds were won, and the game's check failed 0 of 750 times: it does not see this
- **Verdict:** open, fix being written
- **Raw data:** vc-j, vc-100, vc-n100, vc-300, v-crouch

### 2026-12-24: Does the second fix hold in Fighting Vipers?

- **Ran on:** Emulator, Grace against Picky, both attacking, 6,500 steps; 300 and 800 cycles late on console 1, 500 on console 2
- **Result:** Memory equal for 5,000 steps, then two sound commands in swapped order; 0 failed checks. The old hook's memory differs from the first compared step (0x0606666B), also without failed checks
- **Verdict:** works (emulator)
- **Raw data:** fk-a3, fk-a8, fk-b5, fk-o3, fk-o8

### 2026-12-24: Does the second fix hold in Fighters Megamix?

- **Ran on:** Emulator, Akira against Tokio, both attacking; 200, 300, 400, 500 cycles (4,000 steps), 600, 800 (6,500 steps) on console 1; 200, 600 on console 2
- **Result:** 0 failed checks in all eight. What still differed is the list of picture jobs at 0x06069BD8. Same speed as before: 9,785 fields for 4,500 steps with either version
- **Verdict:** works (emulator)
- **Raw data:** n2-a200 to n2-a800, n2-b200, n2-b600; speed sp-new, sp-new2

### 2026-12-24: Do Megamix's first three fixes hold?

- **Ran on:** Emulator, release hook (old) against the first fix (new)
- **Result:** Random numbers (Candy against Candy, standing still, main processor delayed 900 to 2,100 cycles): old splits at step 2728 on either side, one console makes player 1 do the move and the other player 2; new equal for 2,700 steps. Walls (600 late): old 678 of 1,624 checks fail, new 0. **Real blows: both fail**, 674 of 1,625 checks with 600 cycles, 55 of 999 with 200 to 500, none with 100. Cause: a fourth race, the main processor goes on with hit-test results (0x060E1188 downwards) that the second one is still writing. With an uneven line alone both showed small differences (step 3947 and 2548) and no failed check
- **Verdict:** two of three shown to work, one race more found
- **Raw data:** mq-old, mq-old1, mq-new; mw-olds, mw-news; mh-olds, mh-news, ml-n100 to ml-n800; nj-old, nj-new, ns-old, ns-new

### 2026-12-24: Does Vipers' second processor draw shared random numbers?

- **Ran on:** Emulator, Honey against Honey, standing still
- **Result:** Old hook: 7 times in 900 steps, always in a step where the main processor draws too; new hook: never. No split in 3,800 steps with the main processor delayed 3,000 to 6,000 cycles, though the two draws then came in a different order on the two consoles; nor in 2,800 steps with 900 to 2,100
- **Verdict:** the shared draw is shown and gone; a split from it is not shown
- **Raw data:** fh0, fh1, fs-old, fs-old1, fs-new, fz-old, fz-new
