# Cotton Boomerang (Japan): two players online

Disc: Magical Night Dreams - Cotton Boomerang (Japan) T-9906G V1.001, Redump, Track 01 md5
b84b0a35d3e4dec786862cb12e7a36bd, one audio track (the warning). The online disc is SBCOTTON; its match id is in
`tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read from its code
unless a line says otherwise.

## What a session plays

The arcade game for two at the same time: GAME START picks three characters for player 1, player 2 joins in play with START and
picks three too. Options and credits are the host's, from the shared save.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py cb, rig/twocon.py cb)
/usr/bin/python3 -I mkcb.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_cb && /usr/bin/python3 prove_fail.py
CB_CUE="SRC.cue" CB_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_cb test_hook     # with the retail and the built disc
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder COTTON/ (`patches/common/disclayout.py`), and its
224 files are listed in the new root too. Our own entries must be in the root's first sector. The game's table holds 240.
A00.BIN, the program, moves behind the last file: it has our save name, the open fresh save and the hook at its end. CBIP.BIN is
the game's IP grown from 0x1800 to 0x2000 bytes; the hook does not fit there, only the room program's two words.

## Memory

- A00.BIN at 0x06004000, its variables to 0x0604F74B; then the hook, its variables, and the shared save at 0x06059000. The
  scenes load at 0x0605A000. Nothing in any program names the hook's place, and it is zero on the retail disc.

## The game and the hook

- **One step a game frame**: the frame sync 0x06004994, which every scene's loop calls. Loads and fades have none.
- `hook_boot` changes the program in RAM, only in a session and only if every word is the retail one.
- **The pads**: three places read the library's records; in a session they see 30 of ours, players 1 and 2 as records 0 and 1.
  An absent player is a connected pad with nothing held, because the game pauses for a player whose pad is gone (0x06006066).
- **A stage object's speed** follows the vblank count's lowest bit (0x06073F5A): in a session the step count's.
- **Leaving works during a load**: the vblank watches this console's pad (`hook_vbl`) once 20 fields went by without a step. A
  write to backup RAM is never cut short; the leave comes after it.
- A+B+C+START is the game's own reset (0x060089D0); in a session it leaves instead.

## Saves and unlocks

- `COTTONBMDAT`, 0x658 bytes: a sum, options, 20 scores, then the first clear, the credits and the gallery's 32 pictures. The
  online disc uses `COTTONBM_ON`, so the retail save is never touched. The host's is kept in memory for the whole session;
  only the host's console writes back.
- **Everything is open in a fresh save**: `hook_fresh` writes what the title's own button code sets (TTL.BIN 0x0606BB5E): the
  clear marks, which add OPTION lines, 0x7F credits and the whole gallery.

## Runs

- Two emulated consoles, one with a slower drive, 2026-12-24: 14,000 steps through the first boss, stage 2, game over and a
  continue; all 3,500 checks equal.
- Leaving 30 and 120 fields into a 402-field load, 2026-12-22: gone 3 fields after the press began.
- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.

## Open

- When a frame is late the vblank does display work (0x060048DC, 0x0601697C). No effect on the game was seen up to stage 2.
- Each console waits out its own time in loads and fades.
- Not played: stages 3 to 7, the ending, the gallery and the rankings.
