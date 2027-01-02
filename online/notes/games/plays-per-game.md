# Two emulated consoles, game by game: image, disc, script, from which step it plays

For `rig/twocon.py`. Collected on December 31, 2026 from the folders on R11's Mac (`~/sblab`) and the rig itself. Nothing was run for this page.

## The same for every game

1. **Image:** `~/sblab/disc-images.json` has the place on the NAS under the disc code in the table; `~/sblab/newgame/tools/nas.sh "FOLDER" OUT` copies it (in a loop give it `< /dev/null`, or it eats the loop's input).
2. **Hook:** `HARNESS=1 ./build.sh` in `online/patches/GAME`. Sega Rally's no longer fits with the shared code of 82c87b98 ("hook code runs into the mailbox").
3. **Plain disc:** `/usr/bin/python3 -I patches/GAME/mkXX.py SRC.cue OUT --plain --hook patches/GAME/build-harness/hook.bin --name LSH`, or `lsharness.plain_disc(KEY, SRC.cue, OUT)`, which knows the right `mk` script. Result `OUT/LSH.cue`. Keriotosse: `rig/kerplain.py SRC.cue OUT`.
4. **Run:** `RIG=~/sblab/drive-waits-2026-12-24/kit $RIG/.venv/bin/python twocon.py KEY OUT/LSH.cue DIR --runs N --save ~/sblab/duke/save%d.bin --shots 50 [--script FILE]`, in `online/rig`. The saves are two empty memories. With a time limit: `~/sblab/newgame/tools/try.sh`.
5. **Flags used again and again:** `--cd-delay 1:300` (one slower drive), `--jitter 0:0.05`, `--hold --hold-from STEP --after 99999` (memory compared at every step).
6. **A press of your own:** `--press SEAT,STEP,STEPS,PAD`, seats from 0, A+B+C+Start = `0x0F00`, with 4-byte pads `0x0F000000`. From the press to 40 steps after it nobody else presses anything. The press goes into the line behind the hook: it shows what the game does with it, not whether the hook reads or passes it.

**What no longer exists:** every retail image, every plain disc (`plain`, `d-*`, `fvn*`, `mmn*`, `vfn*`). Scripts, logs and `summary.txt` with all calls are still there, except where noted.

**Five images on the NAS have another boot area** than the `mk` script wants and are refused: Daytona USA, Puzzle Bobble 3, Shadows of the Tusk, Virtua Fighter Remix, Sega Worldwide Soccer 98. For a trial on this Mac only, `T1_MD5` in the `mk` script was set to the copy's own.

**"Plays from" is read from the script**, not seen, unless it says so. **The scripts go by step, and the older ones are out of date:** sessions now start at another moment than when they were timed. Look at the pictures first.

## Games with a play script of their own folder (December 25 to 29)

| Game | Key | Code | Pad bytes | Script | Plays from step | Remarks |
|---|---|---|---|---|---|---|
| Batsugun | bats | SBBATS | 2 | `batsugun/s-play.py` | 1200 | also `s-long.py` (with `--keep`, lives), `s-opt.py`. START every 400 steps (continue, join) |
| Daytona USA | day | SBDAY | 4 | `daytona/s4.py` | 1900 race | seat 2 on a 3D pad; `s2.py` both digital |
| Decathlete | dec | SBDEC | 2 | `decathlete/s3.py` | 900 | `--cache 1:data_only --stuck 6000`; environment `MODE`, `PAUSE` |
| Duke Nukem 3D | duke | SBDUKE | 4 | `duke/s2.py` | 1400 | random walk, now and then START |
| Elevator Action Returns | elev | SBELEV | 2 | `elevator/s-play.py` | 1700 | `s-long.py`: options first, play from 2400 to 6200 |
| X-Men vs. Street Fighter | xvsf | SBXVSF | 2 | `xmvsf/sv.py` (rig), `xmvsf/r2.py` (room) | about 700, by the game's state | MODE=arcade JOIN=2500: the second player joins |
| Manx TT | manx | SBMANX | 4 | `manx/race.py` | 1450 | steers by the game's own line; needs `manx/bot.py` |
| NiGHTS | nits | SBNIGHT | 4 | `nights/v1.py` | 1300, 2P VS | random flight |
| Puyo Puyo Sun | puyo | SBPUYO | 2 | `puyo/s5.py` | 1100 | |
| Puzzle Bobble 3 | pb3 | SBPB3 | 2 | `pb3/s5.py` | 560 on, menus mashed by seat 1 | compared from 700 |
| Puzzle Fighter | spf | SBPUZZ | 2 | `spf/s4.py` | 3500 | title at 1700, characters from 2350; needs `s3.py`, `s1.py` |
| Salamander | sala | SBSALA | 2 | `salamander/s9.py` | 1950 (Salamander), 4590 (Life Force), 7480 (Salamander 2), 10220 | uses X+Y+Z+Start to go back to the disc's menu; compare `s7.py`, `s8a-c.py` |
| Sega Rally Plus | ral (ral3, ral4) | SBRALJ | 4 | `rally/s4.py` | 1500 race | |
| Sega Worldwide Soccer 98 | wws | SBWWS | 2 | `wws/s4.py`; four players `wws98/k2.py --seats 4` | 3000 | compared from 3700, four players from 1300 |
| Sexy Parodius | sexy | SBPARO | 2 | `shooter/s2.py` | 2600 | options first; `s0.py` without |
| Shadows of the Tusk | tusk | SBTUSK | 2 | `tusk/s2.py` | 2520 duel | deck and menu from 400 |
| Sonic R | sonr (sonr5: five) | SBSONR | 2 | `sonicr/s3.py` | 1430 race | `s5.py`: to the end of the race with `--add 2000:0600B434:3` |
| Street Racer Extra | strt | SBSTREET | 2 | `street/s8.py`, eight players `s11.py --seats 8` | 1900, `s11.py` 1700 | needs `street/pl.py` |
| Virtua Fighter Remix | vfr | SBVFR | 2 | `vfr/s5.py` | 420 | START by seat 1 at 100 and 240 of every 1500 steps |
| Virtua Racing | vrac | SBVRACE | 4 | `vr/bot.py` | not in the file as a number; menus until 2500 | needs `vr/m1.py`, `vr/path1.txt`; menu presses for other runs in `P` of `vr/*.sh` |
| Virtual-On | von | SBVON | 2 | `von/s2.py` | 560 | the rig's own script was in a fight at step 3450 (seen, 82c87b98) |

Paths are below `~/sblab/`.

## Games with the rig's own script (December 24 and before)

`rig/games/GAME.py`; a wrapper for `--script` in `~/sblab/drive-waits-2026-12-24/s_*.py`, all calls in `summary.txt` there. They import the rig copy `drive-waits-2026-12-24/online/rig`, which still exists. Usual flags: `--hold --hold-from 200 --after 90000 --stuck 1500 --cd-delay 0:400:200`.

| Game | Key | Code | Pad bytes | Script | Plays from step | On December 31 with 82c87b98 (empty saves) |
|---|---|---|---|---|---|---|
| Astal | ast | SBASTAL | 2 | own, `--ast-stage N --ast-play all` | by the game's state | not looked at |
| Battle Garegga | bgg | SBGAREG | 2 | own; `s_bgg2.py` | 900 to 1800, again each 1800 | at 2350 and 2950 **not** in play (opening, ranking) |
| Blast Chamber | bc | SBBLAST | 2 | own | 900 after the title | not run |
| Burning Rangers | br | SBBR | 4 | `s_br.py`, environment `BR_GO` (1400) | 1400 | not run |
| Cho Aniki | cho | SBCHO | 2 | `s_cho.py`, environment `CHO_GO` | 1950 | not run |
| Cotton Boomerang | cb | SBCOTTON | 2 | own; `s_cb2.py` | 1600 | at 3450 **not** in play (a demo with PRESS START BUTTON) |
| Death Tank Zwei | dt | SBTANK (Duke Nukem 3D's image) | 2 | own, period 1200, 100 to 500 of each | not reached | at 5450 title, at 6250 the join page |
| Die Hard Arcade | dh | SBDHL | 2 | `s_dh.py` | not noted | not run |
| DoDonPachi | ddp | SBDDP | 2 | own; `s_ddp3.py` | 600 to 1500, again each 1500; `s_ddp3.py` 2300 | at 3450 **not** in play (title) |
| Fighting Vipers | fv | SBFV | 2 | `fv_script.py`, environment `FV_MENU`, `FV_GO=740`, `FV_PLAY=mash`; calls in `fv-runs.sh` and the `t*.sh` | 740 | not run |
| Fire Pro Wrestling S | fps | SBFPS | 2 | `s_try.py`, `TRY` as `C=` in `h*.sh`, `TRY_GO=1000` | 1000 | not run |
| Guardian Force | gf | SBGFORCE | 2 | own | 600 to 1800, again each 1800 | at 3450 **not** in play (ranking) |
| Guardian Heroes | gh | SBGH | 2 | own (`gh_bits`) | 2670 talk, 4170 fights | broken off by me after 3 minutes, no result |
| Keriotosse | ker | SBKER4 | 2 | `rig/kerplain.py`, `kerstages.py` | not noted | not run |
| Legend of Oasis | oasis | SBOASIS | 2 | `s_oasis.py`, `--stuck 9000` | 2400 house, 4000 village | not run |
| Megamix | mega | SBMEGA | 2 | `mega_script.py`, environment `MM_GO=2350`, `MM_PLAY`; calls in `mm-runs.sh` | 2350 | not run |
| Radiant Silvergun | rsg | SBRSG | 2 | own | 2960 | not run |
| Street Fighter Alpha | sfa | SBSFA | 2 | own | 470 | no result |
| Three Dirty Dwarves | tdd | SBTDD3 | 2 | `s_try.py`, `TRY=100:0:0x800,200:0:0x800,300:0:0x800,400:0:0x400,500:0:0x400,600:0:0x400 TRY_GO=900 TRY_START=1500`, `--stuck 3000` | 900 | the key is only in the old rig copy above, not in today's rig |
| Virtua Fighter 2 | vf2 | SBVF2 | 2 | `fv_script.py` with its own `FV_MENU`, `FV_GO`; `vf()` in `fv-runs.sh` | about 730 | not run |
| Winter Heat | wh | SBWH4 | 2 | own | 400 | at 3450 **not** in play: title, then the main menu. Its START presses come before the title |

Not in the two-console rig: **Saturn Bomberman** (scripts in `~/sblab/bomb-drive-2026-12-24`, its own runner) and **WarCraft II** (no lockstep).

## What A+B+C+Start did on December 31

The hooks' own blocks were opened, where there are any (diff in `~/sblab/leave-buttons/leave-plan-b.diff`); player 2 pressed first, player 1 700 steps later. Pictures in `~/sblab/leave-buttons/res/KEY.png`, numbers in `KEY.json`.

| Game | Where | What happened on both consoles |
|---|---|---|
| Battle Garegga | opening | to the title, in step (today's hook, nothing opened) |
| Virtual-On | in a fight | no reset and no pause; the fight went on, in step (today's hook) |
| Guardian Force | ranking | starts again from the opening logos, in step |
| Decathlete | picture of a sky (opening or title) | **leaves the disc: the console's CD player** |
| Puyo Puyo Sun | maker's logo | **leaves the disc: the console's CD player** |
| DoDonPachi | title | the menu opened (its START), then black and the ranking; whether that was a reset can't be told |
| Cotton Boomerang, Death Tank | demo, title | not in play, says nothing about play |
| Winter Heat | title | with today's hook, which blocks it: only the main menu |
