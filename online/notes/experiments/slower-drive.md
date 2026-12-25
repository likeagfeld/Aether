# A slower disc drive on one side

**Question:** Do two consoles stay equal when one of them reads its disc more slowly?

**Verdict:** Fifteen games do, as far as they were played on the emulator ([how far, per game](../games/drive-waits.md)). **Saturn Bomberman's release doesn't:** its last two bosses and its credits split. DoDonPachi's check gave a false alarm. Fixes for both are on branches and hold on the emulator.

**Setup:** `rig/twocon.py`, two emulated consoles, equal input, game memory compared at every step (`--hold`), every seek of one console's drive 400 to 600 ms longer (`--cd-delay SEAT:400:200`). Real drives have not been measured. Radiant Silvergun has [its own page](desync-radiant-silvergun.md), Guardian Heroes' background reads are [here](game-guardian-heroes.md).

**Raw data:** `~/sblab/drive-waits-2026-12-24` on Rudger's Mac: `summary.txt`, one folder `out-TAG` per run.

## Runs, newest first

### 2026-12-25: Do The Legend of Oasis, Three Dirty Dwarves and Fire Pro Wrestling S stay equal?

- **Ran on:** Emulator, release hooks, two consoles, both players scripted, one drive 400-600 ms slower; both whole memories saved every 100 or 250 steps and compared
- **Result:** Yes, no check failed in the long runs
  - The Legend of Oasis, 16,000 steps: the opening talk, the house, the village. The script then stands in a talk from about step 5000 on. 48 words of memory ever differ: counters, stacks and the pad's working area. The load after the title takes 29 s with so slow a drive; the other console waits
  - Three Dirty Dwarves, 6,125 steps: stage 1, a game over, "Continue?" running out, which takes both back to the room at the same step (6160). 11 words ever differ, timers and sound. The slower console shows its pictures one or two steps later
  - Fire Pro Wrestling S, 16,000 steps: one match against each other to its end, the menus, a second match. What differs is the streamed sound, library state and stacks
- **Seen once:** Oasis with a drive only 50-80 ms slower: the very first check (step 0) differed, all 175 after it were equal. Same kind as Street Fighter Alpha's false first check; not looked into
- **Verdict:** works (emulator), as far as played
- **Raw data:** Q-oasis, K-oasis, L-o1, L-o2; P-0, P-1, P-k, M-n0, M-n1, M-c, N-s, N-e; Q-fps, K-fps
- **Traps:** K-tdd and M-h hang because of the rig: it stopped the Dwarves while their interrupts were off. K-oasis' first try "hung" only because the rig gave up after 1,500 pictures of loading
- **Not run:** WarCraft II. It has its own networking and no part in this rig; it needs two consoles in a room in real time, one with the slower drive

### 2026-12-25: Do seven more games have Saturn Bomberman's fault, past their first stage or match?

- **Ran on:** Emulator, release hooks, two consoles, both players scripted, drive of console 1 400-600 ms slower
- **Result:** No game fell out of step; no check of the games' own failed

| Game | Played | Steps | Memory |
| --- | --- | --- | --- |
| Radiant Silvergun, Saturn mode | the first stage with its dialogues, several bosses, on into the next section; both ships' lives held at two | 18,584 | equal at every step |
| Cho Aniki | movies, stage 1 to its boss, a continue, game over, the opening again | 14,000 | equal at every step, without the movie's leftovers at 0x060FB000 |
| Street Fighter Alpha | two versus matches with the load between them | 12,000 | equal at every step |
| Die Hard Arcade | scene 1, the cut scene, scene 2, a game over of one player | 14,000 | equal at every step |
| Death Tank Zwei | several rounds, shop, a new game | 9,000 | equal at every step |
| Burning Rangers | mission 1 with voices and scene cuts, sections 1 to 6 called up by the script | 9,458 | not usable: the skipped opening movie's leftovers differ. Pictures equal every 500 steps, but for 42 dots of background once in two runs |
| Guardian Force | stage 1, a long pause, one player's game over | 12,000 | equal but for the debug text and what follows it at step 442; not compared further |

- **Verdict:** works (emulator), as far as played
- **Raw data:** H-rsg, I-cho (H-cho), E-sfa, H-dh, F-dt, H-br, I-br, E-gf. E-rsg, F-rsg0, F-rsg1, E-br and F-br stood in a dialogue or menu: the script had overwritten the bits in the pad with which these games' hooks talk to each other. out-H-br also holds later pictures of a stopped run
- **Not run:** The Legend of Oasis, Three Dirty Dwarves, Fire Pro Wrestling S (see above), WarCraft II

### 2026-12-25: Is Saturn Bomberman's fix ready: credits, and the stages of worlds 2 to 5?

- **Ran on:** Emulator, `claude/bomberman-drive-waits` e319f747, two players, drive of console 1 400-600 ms slower. A stage counts as cleared after 200 to 300 steps of play, by changing memory on both consoles alike
- **Result:**
  - Credits, 16,600 steps: both consoles reach the title together. The random numbers differ at two of the compared steps during the credits and are equal again at the next; equal from there on, 1,600 steps into the title and menus
  - Stages: no difference in 10 runs of 12,000 to 16,000 steps, checked by the random numbers, clocks, lives and the game's own check. Played: 2-1 to 2-3, 2-5, 2-6; 3-1 to 3-7; 4-1 to 4-10; 5-1 to 5-8. The players die often and few stages are played long
  - After stage 4-3 is cleared this way the game crashes, always at the same step, with equal drives and with the release too. **The retail disc without our patch does the same**, so it is not ours. Whether it also happens after clearing 4-3 by play is not known
- **Verdict:** works (emulator). New match id 36E71D08 (commit 5d2ff7c0); the disc passes rebuild.py's checks
- **Raw data:** `~/sblab/bomb-drive-2026-12-24`: fend, w2, w3, w4, w5, y1-y3, z25, z41, z43, z54, k33-k46, he, ho, hod, hj; the retail check is retail.py with r-r42.log, r-r43.log, r-r33.log; disc: `~/sblab/disc-bomberman/table.md`

### 2026-12-25: Does the completed fix hold at Saturn Bomberman's last bosses?

- **Ran on:** Emulator, `claude/bomberman-drive-waits` e319f747 (after every movie each console clears what the movie player left: 0x002F0000-0x002F318F and 0x060C341C-0x060E8C9B), 6,000 steps a run
- **Result:** Equal to the end in 5 of 5: last boss with the drive 400-600 ms slower on either side, 30-50 ms slower, and with equal drives; the boss of stage 9 with 400-600 ms. The credits followed, see above
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/bomb-drive-2026-12-24`: v0, v1, ve, v8, vs

### 2026-12-25: Do the movie's leftovers matter before Saturn Bomberman's last boss?

- **Ran on:** Emulator, one drive 400-600 ms slower
- **Result:** Not seen. Release hook, two players, straight from the story movie into the bosses of worlds 1, 2, 3 and 4 (stages 1-7, 2-9, 3-9, 4-10): equal for 6,000 steps each. One long story run from stage 1-1, with the release and with the completed fix: equal, but it is worth less than its 45,000 steps: it got through world 1 to its boss, where the script froze the fight after about 26,000 steps, and player 2 dropped out early
- **Verdict:** no effect seen; for the other stages of worlds 2 to 5 see above
- **Raw data:** `~/sblab/bomb-drive-2026-12-24`: x06, x18, x28, x39, long, longo

### 2026-12-24: Does the first fix hold at Saturn Bomberman's last two bosses and in the credits?

- **Ran on:** Emulator, `claude/bomberman-drive-waits` 840ba1d9, 3,700 to 5,000 steps a run; drive 400-600 ms or 30-50 ms slower, on either side, or an uneven line
- **Result:** The changes of scene now come at the same step: boss of stage 9 equal in 2 of 2 runs, last boss through his change of form in every run with a slower drive, also with a pause and with time running out during it
  - Credits with the slower drive: the consoles leave them together, and the random numbers are equal at the title and for 1,600 steps after it (1 run)
  - **A second cause, not fixed yet:** with a 400 ms slower drive the last boss still splits later (step 3632, or 3696 with the pause), 3 of 3 runs that got that far. The game puts its objects (0x060D5F30, 124 bytes each) where the skipped story movie had its buffers, and does not clear them; each console's leftovers differ. Clearing 0x060D5F30-0x060D7E2F on both right after the movie: equal to step 4600, 2 of 2, slower drive on either side. Which field the boss reads was not traced
  - **A third difference, in the release as well:** with an uneven line the step counter 0x060C0630 is one ahead on one console from the stage's start, also in stage 1-1, and evens out at a later load. The random numbers differed for moments only; no run fell apart from it
- **Verdict:** partly; the clearing has to go into the hook
- **Raw data:** `~/sblab/bomb-drive-2026-12-24`: n8, n8b, n9a, n9b, n9c, n9j, n9p, n9t, nend, oj, s1, s2, t1-t3, u0, z1-z3
- **Lesson:** a stop in our measuring code must read past the processor's cache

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
