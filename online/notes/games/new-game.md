# Checklist for a new game

In this order. The first five are reading only, and any of them can end the idea. Write the answers into [the table](README.md) as you go.

**Before any code**
1. **A mode of its own for two or more players.** We add none. Needs no memory cart: that slot holds the modem.
2. **Has it been done already?** Look in the table, in all branches of both repositories, and in the [experiment log](../experiments/README.md).
3. **The disc:** a Redump or TOSEC image, its md5, and where the program and its parts load.
4. **One place that reads the pads, once per step?** Several main loops mean several places. [pads](pads.md)
5. **Room for our code:** 2.5 to 4 KB that the game never writes. Best the end of the disc's boot area; watch out for games that load over 0x06002800. [leaving](leaving.md)
6. **Random numbers:** where, started from what? [random-start](random-start.md)
7. **Second processor:** what does it do, what does it share? [second-processor](second-processor.md)
8. **Drive and music:** who asks the drive, a track, a voice? [drive-waits](drive-waits.md)
9. **Clocks:** who reads the field count or the clock? [own-clock](own-clock.md)
10. **Saves:** what happens at the start with empty and with full memory? [save-at-start](save-at-start.md)
11. **Movies:** where, with which loop? [movies-together](movies-together.md)

**Building**
12. Start from a hook of the same kind: SGL, Fighting Vipers; SBL, Die Hard Arcade; many players, Winter Heat; streams from the disc, Radiant Silvergun. Shared code is in `patches/common`: network `lsnet.h`, saves `lssave.h`, disc `disclayout.py`. No old network files.
13. Wait with interrupts on if at all possible. [late-frame](late-frame.md)
14. Loads: signs of life (`LS_KEEPALIVE`) or silence the helper allows; leaving must work.
15. A check word that covers the random state, a step count and the players.

**Testing** (the user, 2026-12-25: real Saturns tell more than checks). It goes out the same hour these four are done:
16. **One play-through in step** on two emulated consoles: title, menus, a match, the result, a second match. [finding-a-split](finding-a-split.md)
17. **A room of three** (`rig/swaproom.py`): two play, the third watches; swap the watcher in for each player during the match and back. All three stay in step. What a console draws as its own (its car, its side, its camera) follows the seat, not the console: `LS_PLACE` in `lsnet.h` tells the hook its seat, also after a swap. So does an analog pad, and a turn played without added delay.
18. **Back in the room** with A+B+C+Start, each console.
19. **None of the old network code**: `tools/rebuild.py` once (gates 1 and 3).

Only when real Saturns show a fault: slower drives, poor lines, one late console, a full memory, leaving during loads, memory compared byte for byte. Until two real Saturns have played it, it is marked untested.

Every run goes into the experiment log the same day.
