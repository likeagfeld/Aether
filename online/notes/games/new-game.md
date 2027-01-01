# Checklist for a new game

In this order. The first five are reading only, and any of them can end the idea. Write the answers into [the table](README.md) as you go.

**Before any code**
0. **The source image must be the Redump one, first of all.** Compare Track 01's md5 with the Redump list (`~/sblab/newgame/tools/redump.sh "3_RACING/Game folder"`, list in `~/sblab/redump/saturn.dat`). Some images on the NAS had their boot area changed (JTUBKAEL); a disc made from one refuses a player's own image. Not in the list: find the right image before anything else. The builder refuses images that are not in `online/tools/vanilla_md5.json`: add the new game's md5 there, with "- Redump list".
1. **A mode of its own for two or more players.** We add none. Needs no memory cart: that slot holds the modem.
2. **Has it been done already?** Look in the table, in all branches of both repositories, and in the [experiment log](../experiments/README.md).
3. **The disc:** its md5 (step 0), and where the program and its parts load.
4. **One place that reads the pads, once per step?** Several main loops mean several places. [pads](pads.md)
5. **Room for our code:** 2.5 to 4 KB that the game never writes. Best the end of the disc's boot area; watch out for games that load over 0x06002800. [leaving](leaving.md)
6. **Random numbers:** where, started from what? [random-start](random-start.md)
7. **Second processor:** what does it do, what does it share? [second-processor](second-processor.md)
8. **Drive and music:** who asks the drive, a track, a voice? [drive-waits](drive-waits.md)
9. **Clocks:** who reads the field count or the clock? [own-clock](own-clock.md)
10. **Saves:** what happens at the start with empty and with full memory? What is locked in a fresh one? [save-at-start](save-at-start.md), [unlocks](unlocks.md)
11. **Movies:** where, with which loop? [movies-together](movies-together.md)

**Building**
12. **Branch:** from the newest new-game branch (now `claude/sonic-r`), named after the game, in a worktree of its own. Folder `online/patches/<game>/` with `hook.c`, `hook.ld`, `Makefile`, `build.sh`, `mk<xx>.py`, `test_patch.py`, `NOTES.md`.
13. **Start from a hook of the same kind.** Two players, one program for the whole game: Sonic R. A game folder beside other programs on the disc: Duke Nukem 3D, Sega Rally Plus. SGL: Puzzle Bobble 3, Fighting Vipers. SBL: Die Hard Arcade. Many players: Winter Heat, Death Tank Zwei. Streams from the disc: Astal, Radiant Silvergun. Shared code is in `patches/common`: network `lsnet.h`, saves `lssave.h`, disc `disclayout.py`. No old network files.
14. **What a hook does**, in the order it usually gets done:
    - `hook_boot` in place of the last jump of the game's boot code: clear our memory, take the session's start value (`ls_take_seed`), the save, start the game.
    - **Room behind the program:** what lies between a program's end and the memory it clears is often free, and the disc loads it along (NiGHTS: 6.7 KB). A game that loads through 0x06002000 needs its buffer moved.
    - **The step**, at one place every loop passes: `ls_arm()` once, own pad into `S.local`, `ls_next()` (waits for everybody's pads), `ls_pad_of(i)` into the game's pad records, `LS_SNAP()`, `S.run++`. The game's own pad reading stays, but what it reads is only our own pad.
    - A+B+C+Start in every picture interrupt (`ls_leave_watch`), and never let the game see the four buttons itself: many reset on them.
    - The save calls through `lssave.h`: the host's save on every console, under a name of its own.
    - A fresh save has everything open. [unlocks](unlocks.md)
    - The game's address constants are pointed at our functions by a list in `mk<xx>.py` (`LITS`: where, old value, our symbol). The old value is checked, so a wrong disc is refused.
15. **Memory:** never 0x06002800 to 0x06002D47 (Aether's return code). [leaving](leaving.md)
16. **Split screen?** Each player gets a full one. [own-view](own-view.md)
17. Wait with interrupts on if at all possible. [late-frame](late-frame.md)
18. Loads: signs of life (`LS_KEEPALIVE`) or silence the helper allows; leaving must work. [drive-waits](drive-waits.md)
18b. **A player who leaves:** the helper goes on with an idle pad for them (0), not an absent one. Does anything wait for one certain player (a character, "ready", the last one through)? It needs a way on without them.
19. A check word that covers the random state, a step count and the players, and nothing that belongs to one console's picture.

**First runs**
20. Add the game to `rig/lsharness.py`: its line in the list of games (folder, hook and mailbox addresses, `mk` script, room for the rig's mailbox) and `<NAME>_LOGIC` / `_NOISE`, the memory to compare and what to leave out.
21. `HARNESS=1 ./build.sh`, then `mk<xx>.py SRC.cue OUT --plain --hook build-harness/hook.bin --name LSH`, then `rig/twocon.py`. The first goal is only: title and menus in step on two consoles, driven by a script of presses `bits(run, seat)`. Always with a time limit: a broken picture list locks the emulator up. Image, disc, script and its first step of play for every game so far: [plays-per-game](plays-per-game.md).
22. Commit after every step that works.

**Testing** (the user, 2026-12-25: real Saturns tell more than checks). It goes out the same hour these four are done:
23. **One play-through in step** on two emulated consoles: title, menus, a match, the result, a second match. [finding-a-split](finding-a-split.md)
24. **A room of three** (`rig/swaproom.py`): two play, the third watches; swap the watcher in for each player during the match and back. All three stay in step. What a console draws as its own (its car, its side, its camera) follows the seat, not the console: `LS_PLACE` in `lsnet.h` tells the hook its seat, also after a swap. So does an analog pad, and a turn played without added delay.
25. **Back in the room** with A+B+C+Start, each console.
25a. **The room has the seats you asked for.** `rig/swaproom.py` stops when the session's seats are not `--playing`'s. Rally's first room "of three" was two players and a watcher, and in step all the same (2026-12-26).
    - After a swap the rig's step count stands still for about 5 s (300 steps): keep the script's menu presses clear of it, and look at the pictures. Salamander's first two rooms never left the first of its three games (2026-12-26).
25b. **Line cut in play: back in the room.** `rig/swaproom.py ... --cut 2:RUN` takes console 2's call away in play. It must be back on its room screens by itself (`LS_DROP_RESETS` in the hook), and the others play on. Without it the game "plays on as the stock disc", and a game that needs a partner's pad stands still with the leave buttons dead (Virtual-On, Sega Rally, Puzzle Bobble 3, 2026-12-26).
26. **None of the old network code**: `tools/rebuild.py` once (gates 1 and 3).
27. `test_igr_ranges`, `test_leave_buttons` and the rest of `patches/common/tests`; the tests in `tools`; in `helper/tests` at least `test_games`, `test_lockstep`, `test_mkonline`, `test_manifest`, `test_aether_feed` (the whole folder takes over half an hour). Three tests of `test_aether_feed.Committed` fail for a game that is not in the feed yet; no others may.
28. The other games' hooks are byte for byte the same as on the branch you started from.

**`twocon.py` puts its script's pads in the place of the console's own.** So it can't show that the hook reads the real pad wrongly: only the room does (Puzzle Fighter's never read it: its library calls a port with a pad straight in it `F0 01`, and the hook took `F0` for an empty one). In the room, check that a press arrives before you trust anything else.

**Look at the pictures of every scripted play, at full size, before you call it a play.** Steps, desyncs and the way back to the room say nothing about it: a script whose press got lost may have stood in a menu, in PAUSE, or have played another mode (Salamander, Sexy Parodius and Elevator Action, 2026-12-29).
- Write down what the play reached: which mode, how many players, how far.
- A play over the WiFi adapter: compare its pictures with the NetLink's at the same steps. A score line that is there twice, or text cut off at the edge, is a fault of the picture, not a detail of the game (four games, found a day late).

Only when real Saturns show a fault: slower drives, poor lines, one late console, a full memory, leaving during loads, memory compared byte for byte. Until two real Saturns have played it, it is marked untested.

**Registering the disc** (a game no release has yet)
- `tools/mkaether.py` `DISPLAY_NAMES`; `tools/mkonline.py` `GAMES` (source md5, script, `--save NAME:002FC000:SIZE`, last field `False`), `TITLES` (at most 24 letters), `NEXT_IDS`; `helper/sbhelper.py` the title's row (players, bytes a pad) and `ROOM_GAME_IDS`; `patches/common/tests/test_leave_buttons.py` `HOOKS`.
- **Track 2 is data?** (NiGHTS: the movies.) Then track 1 must keep its length: file places and sector addresses count from the disc's start. Put the new files in the place of something nobody needs (NiGHTS: big pictures for a PC, `InRoom` in `mknights.py`).
- The id comes from the disc's contents: build once without a fixed id, write that id everywhere, build again, `tools/pins.py record`. Any change to the hook gives a new id.
- A disc remade after others have it: the old id goes to `RETIRED_IDS`.

**Handing over**
- In `NOTES.md` too: what of the disc's own network mode still runs (if it has one), and why the freeze reporter, a first-split recorder or a check of failed allocations is off.
- `NOTES.md` of the game, its row in [the table](README.md), a page in the [experiment log](../experiments/README.md) with its row, the same day.
- The last commit of a push to a new-game branch or to this log says `[skip ci]`.
- One text for #15, posted by the coordinating session: branch, id, what a session plays, what was run, what was not tried.
- Delete the copies of the disc.
- Put the disc in our one set: `tools/update_discs.py SBXXX` on your branch, after `pins.py record` and the commit.

**On the Mac this is done on**, `~/sblab/newgame` has all of it as scripts: `tools/listing.sh` (a program of the disc as a readable listing), `tools/f.py`, `who.py`, `lind.py` (a routine, who uses an address, exact instructions), `tools/try.sh` and `two.sh` (two consoles, with a time limit), `tools/diff.sh` (first difference), `tools/sheet.py` (pictures on one sheet), `final-new.sh` (id and disc), `gate.sh`, `samehooks.sh`, `room.sh` (three consoles). Each says at its top what it wants. The original discs are on the NAS, read only: `tools/nas.sh "3_RACING/Sonic R" OUT` copies one (its scp and rsync refuse the path).

**One set of our discs:** `~/sblab/discs`, for every session, the emulator and the MiSTer. `online/tools/update_discs.py` (branch `claude/update-discs`) brings it up to a branch and does no more than needed: it leaves a right disc alone, swaps only the room program where only that is new, and builds a game anew when its own part changed. It fetches that one image from the NAS itself (`~/sblab/disc-images.json` says where; add a new game there) and deletes it after. No full sets in folders of your own. Try `--dry-run` first.

**A new worktree has no builds.** Before `final-new.sh` the room program must be there: `online/sb/build.sh`, or a copy of `sb/build` from a worktree with the same `online/sb`. `test_igr_ranges` fails for every hook that hasn't been built; look for the game's own name in what fails.
