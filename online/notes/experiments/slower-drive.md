# A slower disc drive on one side

**Question:** Do two consoles stay equal when one of them reads its disc more slowly?

**Verdict:** Winter Heat, Battle Garegga, DoDonPachi, Guardian Force and Cotton Boomerang do, as far as they were played on the emulator. **Saturn Bomberman doesn't:** its last two bosses and its credits split. DoDonPachi's check gave a false alarm. Fixes are on branches.

**Setup:** `rig/twocon.py`, two emulated consoles, equal input, game memory compared at every step (`--hold`), every seek of one console's drive 400 to 600 ms longer (`--cd-delay SEAT:400:200`). Real drives have not been measured. Radiant Silvergun has [its own page](desync-radiant-silvergun.md), Guardian Heroes' background reads are [here](game-guardian-heroes.md).

**Raw data:** `~/sblab/drive-waits-2026-12-24` on Rudger's Mac: `summary.txt`, one folder `out-TAG` per run.

## Runs, newest first

### 2026-12-24: Does Saturn Bomberman's story for two stay equal at its last bosses and in the credits?

- **Ran on:** Emulator, release hook, two consoles, world 5 reached by changing memory on both alike; `rig/bombtwo.py` and `bomb_script.py` in the raw data
- **Result:** No, in three places where the game waits for its own drive:
  - Last boss, between his two forms (0x06090068, end of a voice clip): splits with one drive 400-600 ms slower, with 30-50 ms slower, and with an uneven line alone. In one run console 1 had both players dead and began the fight again at step 4404 while console 2 fought on. The game's checks notice it
  - Boss of world 5 stage 9, dying (0x0608C018): splits with 400-600 ms, not with 30-50 ms
  - End of the credits (0x0606492C, end of a CD track): with 400-600 ms the random numbers differ from the title on, for good; the pictures were still equal 1,400 steps later. Equal with an uneven line alone
  - Equal drives: no difference in any of them. The two questions on the battle's results screen are harmless by reading
- **Verdict:** doesn't; fix written (`claude/bomberman-drive-waits` 840ba1d9), not run yet
- **Raw data:** `~/sblab/bomb-drive-2026-12-24`: summary.txt, b8, b9, c8, c9, d8, d9, j9, ee2, ed, ej; the reading in REPORT.md

### 2026-12-24: Does Guardian Force's ending stay equal?

- **Ran on:** Emulator, ending started by changing the loader's table on both consoles, slower drive on console 1 or uneven line on console 2, 18,000 steps
- **Result:** Yes: ending, credits, ranking, title. 0 of 4,500 checks failed, every compared picture equal. With the slower drive only a hidden debug text differs ("cd buffer wait"). Whether the music's end or something else decided the last step was not looked at. Stages with a slower drive not run
- **Verdict:** works (emulator)
- **Raw data:** gf-fd, gf-fj

### 2026-12-24: Does Cotton Boomerang stay equal?

- **Ran on:** Emulator, slower drive on either side, 14,000 steps
- **Result:** Yes by its checks: first boss, stage 2, game over, continue; 0 of 3,500 failed. Memory was compared only up to step 1877, where a ring buffer filled from the disc (0x0604E230) differs
- **Verdict:** works (emulator)
- **Raw data:** cb-l0, cb-l1

### 2026-12-24: Does DoDonPachi stay equal?

- **Ran on:** Emulator, slower drive on either side, scripted players; release hook, and the hook with the changed check (`claude/gh-background-read` 62f943a3)
- **Result:** The game yes, the release's check no: 116 of 2,000 checks fail from step 2664 on, though pictures stay equal to step 8000. The check adds up each player's whole record, and byte +0x1D of it (0x060C005D, 0x060C010D) is the number of a sound channel. New check: 0 of 2,000; and 0 of 3,000 in 12,000 steps through the first boss, game over, scores and demo. Bytes near 0x060AAC28 differ once from the boss on; they look like a library's own, the owner was not settled
- **Verdict:** works (emulator); the release shows a false "out of step"
- **Raw data:** dl-ddp0, dl-ddp1, dw1, dw2, de-old, de-new, de-l0, de-l1, dx-w, dx-n

### 2026-12-24: Does Battle Garegga stay equal?

- **Ran on:** Emulator, slower drive on either side, scripted players, 12,000 steps
- **Result:** Yes: stage 1 with its boss, stage 2, continues, game over, scores, back to the title. 0 of 3,000 checks failed, no byte differs
- **Verdict:** works (emulator)
- **Raw data:** dm-bgg0, dm-bgg1 (dl-bgg0 and dl-bgg1 mostly stood in the pause menu)

### 2026-12-24: Does Winter Heat stay equal?

- **Ran on:** Emulator, slower drive on either side, scripted players, 8,000 steps
- **Result:** Yes: speed skiing, ski jumping, start of the downhill. 0 of 2,000 checks failed, no byte differs
- **Verdict:** works (emulator)
- **Raw data:** dl-wh0, dl-wh1
