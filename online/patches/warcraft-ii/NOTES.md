# WarCraft II (USA): two players online

Disc: WarCraft II - The Dark Saga (USA) T-5023H, Redump, Track 01 md5 634edb3622c00b75f55bbcf8d377420e. The online disc is SBWC2;
its match id is in `tools/mkonline.py`.

**State: plays on real Saturns and on emulated consoles** (Runs, below). The game side is LikeAGFeld's WarCraft II
port, as he wrote it; the network calls it makes go over our transport.

## What a session plays

Custom Scenario for two, one player a console. Seat 1, normally the host, picks scenario, resources, units, terrain and his race;
the other player his race. Both have the 3D pad, mouse and keyboard. After a match: Rematch or Quit.

**This is no lockstep of the whole game.** WarCraft II has no mode for two on one console. The program still holds the PC version's
network layer; the port gives it a line. Each console sends its orders and the game keeps both equal, with its own check.

## Build

```sh
./build.sh                                                            # build/hook.bin
/usr/bin/python3 -I ../../tools/mkonline.py SBWC2 "SRC.cue" OUT       # the disc (mkwc2.py, then mkdisc.py)
/usr/bin/python3 -m unittest test_wc2 test_glue && /usr/bin/python3 prove_fail.py
WC2_CUE="SRC.cue" WC2_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_wc2        # with the retail and the built disc
```

- `game/`: the port (session, setup, guards, input). `glue/`: his layer between game and network. Both have his own host tests.
- `link.c`: the network calls the glue makes, over `patches/common/lsnet.h`. `chan.h`, `run.h`: its numbered stream.
- `boot.c`, `sites.h`: `hook_boot`, and the 50 words that change in memory with their retail values.

## The disc

**No retail file is written**: all stay where they are, in the folder WC2/. The hook is a file of its own, HOOK.BIN. WC2IP.BIN is the
game's IP with `hook_boot` in its second half, which clears low RAM, reads HOOK.BIN, checks it, changes 1.BIN in memory and starts
it. If anything does not fit, the console goes back to Aether.

## Memory

- 1.BIN at 0x06004000 fills high RAM to its end.
- 2.BIN loads at 0x00200000. It is empty from +0xB0720 on, so its load is cut at 0x002D0000 to make room (`wc2_bin2_open`), and its own
  words change when it is in (`wc2_bin2_close`).
- 0x002D0100-0x002FEFFF: a guard area, `link.c` with its counters, the glue, the port, variables (`wc2.ld`).

## The network calls

- An exchange is 12 bytes a player. The pair that comes back is the one of eight exchanges ago, as the port expects.
- The FIFO is read every field, unless the main program is in the transport itself.
- `link.c` may not multiply: it must leave MACH and MACL alone (checked by `test_wc2`).

## Leaving

A+B+C+START leaves; the pause menu's End Scenario and the Quit after a match do, too. The other console notices after 30 empty
exchanges. A console waits at most 720 fields for the helper, then goes back by itself. The game runs at the 352 clock; the hook sets
the 320 clock before a disc without Aether starts again (`LS_LITE_PREP`).

## Speed

- 60 frames a second in play, in a session as on the retail disc.
- **An order shows about 25 fields after the press** in a session, 2 on the retail disc. About 16 of them are the port's choice of 12
  game loops a turn (`game/wc2_session.h`), the rest the queue of eight exchanges. The room's delay up to 8 adds almost nothing.

## Saves and unlocks

No shared save, and nothing is locked that we know of: the scenarios are on the menu.

## Runs

- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.
- Two emulated consoles, 2026-12-22: seven matches, no split; every way of leaving brought both back to the room.
- Two emulated consoles started from Aether, 2026-12-22: a match, and leaves with its return code whole and broken.

## Open

- The end of a match, victory or defeat, and the Rematch after it: only his host tests ran.
- When the host sits on seat 2, seat 1 picks the map.

## Credits

LikeAGFeld: the WarCraft II port (its glue, provider, setup handshake and game logic, all carried) and all its
customisations listed above. Aether: link.c, boot.c and this layout. Rudger: the switchboard, the lockstep wire,
lsnet.h, mkdisc, mkonline and the hook pattern.
