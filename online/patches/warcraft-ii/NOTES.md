# WarCraft II (USA): two players online, on the retail disc

Two consoles, one player each; seat 1 (normally the room's host) is the master and hosts the map, the other console the slave.
Made from the Redump image **WarCraft II - The Dark Saga (USA)** (Track 1 md5 `634edb3622c00b75f55bbcf8d377420e`)
alone: no classic build is an input, no retail file is written. Disc SBWC2; players see "WarCraft II (Aether)". Match
id 09B28CF7 (mkonline.py MATCH_IDS; the classic-build discs' 8548D934 and 0B92CDD7 stay in the helper's ROOM_GAME_IDS),
Track 01 `c084a3b22e8419d7686174ab8fe97a22` with switchboard 9e2f4dcd and hook.bin 4b4690cb.

WarCraft II has no local multiplayer mode (its menu is New Game / Load Game / Enter Password / Options; forcing two
players ends in Defeat after one tick). It has a compiled-in network mode: the PC game's session layer (8 slots, one
gather per frame, typed packets) behind a provider table whose only initialised provider is a null stub. LikeAGFeld's
WarCraft II port makes that mode play: his provider (`game/wc2_net.c`) in the game's own provider table, his setup
handshake, menus, guards and input code (`game/`) over his generic glue (`glue/`). On this disc his glue and port run
as he wrote them; the network calls they make are `link.c`'s, over Aether's lockstep wire, in place of the old
network library. This is the game's own netcode (the relay kind of port), carried as a transport slot.

## Build

```sh
./build.sh                                     # build/hook.bin (the image, then hook_boot), build/link.s
/usr/bin/python3 -m unittest -v test_wc2 test_glue
/usr/bin/python3 prove_fail.py                 # every mutation of the logic, the boot and the port fails a case
python3 ../../tools/mkonline.py SBWC2 "Redump.cue" OUT
WC2_CUE="Redump.cue" WC2_DISC="OUT/AetherOnlineGames/WarCraft II (Aether)/WarCraft II (Aether).cue" /usr/bin/python3 -m unittest -v test_wc2
```

## The disc (mkwc2.py)

- **Layout.** Our loader as root `0`, `WC2IP.BIN`, `HOOK.BIN`, `AETHER/SB.BIN`, `AETHER.DSC`, `COVER.BIN`, and `WC2/`:
  the retail root's own sectors and records, unchanged and in order (`. .. 1.BIN 2.BIN ABS.TXT BIB.TXT CPY.TXT DATA`),
  every retail file at its retail LBA, `DATA/` through its own `..`. 1.BIN's hard-coded `GFS_LoadDir(7)` (0x0604B1F0)
  still names DATA, so the classic build's FID1 patch is not needed (measured: the game loads its DATA files and
  reaches the main menu, below).
- **Boot.** Our launcher loads the game directory's first file, the retail 1.BIN (1,032,192 bytes, 0x06004000 to
  0x06100000), and copies `WC2IP.BIN` to 0x06002000: the retail IP (0x1000 bytes) grown to 0x2000, with `hook_boot`
  (.text2) at 0x06003000, the AIP's jump literal (IP + 0xE28) on it, HOOK.BIN's LBA, size and CRC-32 in .text2's last
  12 bytes, and the front end's mailbox at 0x06003FF8 (session seed) / 0x06003FFC (START's seed, `--mailbox 06003FFC`).
  `hook_boot` takes the mailbox, zeroes low RAM, reads HOOK.BIN to 0x002D0100 (`cdboot.h`), checks its CRC, puts
  1.BIN's words in RAM and enters 1.BIN; a bad read, CRC or retail word goes to `*0x0600026C` (Aether's guard, else
  the BIOS). The boot IP (sectors 0-15): the retail header with area JTUBKAEL and a jump to our loader.
  hook_boot zeroes all of low RAM (0x00200000-0x00300000) while it runs on the stack the AIP was entered with: it boots
  in Beetle, so that stack is not in low RAM there (the IP's stack fields are 0, the BIOS default); not read, and
  unverified on hardware.
- **2.BIN.** 1.BIN's own loader (0x0604B124) reads 2.BIN (1 MB) to 0x00200000 in 0x8000-byte chunks while the
  remaining count `*0x060D3188` (set by its fopen) is not 0. `wc2_bin2_open` (the fopen's pool 0x0604B27C, sole loader
  0x0604B19E) caps that count at 0xD0000, so the load ends at 0x002D0000 (2.BIN is zero from +0xB0720), below the
  hook's home; `wc2_bin2_close` (the fclose's pool 0x0604B298, sole loader 0x0604B1D6) puts 2.BIN's words in. The
  classic build shortened 2.BIN on its disc to the same 0xD0000 bytes; here 2.BIN is the retail file.
- **The sites (`sites.h`).** LikeAGFeld's 38 words of 1.BIN and 10 of 2.BIN (his classic build's list; each pool
  word's sole loaders are named in `game/port.c`'s comments and his notes), plus the two above: 50 words, each checked
  against its retail value before any is written, all in RAM. The `@table` markers let gate 3 (`tools/oldnet.py`
  `ram_sites`) check every one against the retail image's old-network runs.

## Memory (low RAM)

| range | tenant |
|---|---|
| 0x00200000-0x002D0000 | 2.BIN (the capped load) |
| 0x002D0000-0x002D0100 | zero (2.BIN's own zeros natively; hook_boot zeroes low RAM) |
| 0x002D0100-0x002D0200 | the glue's canary (`XB_PORT.guard`, 0x100 bytes) |
| 0x002D0200-0x002D2600 | `XB_LIB_BASE`: link.c's span (code, the info record at +0x200, the receive counts at +0x226/0x227) |
| 0x002D2600-_image_end | the glue, the port, boot.c's .text (HOOK.BIN ends here) |
| _image_end-_end | bss (zeroed by hook_boot), below 0x002FF000 (wc2.ld asserts) |

The classic build's measured ledger stands for the game's side (the user's notes: the highest low-RAM pool literal in
1.BIN and 2.BIN is 0x002D0080; the home 0x002D0100-0x002FF000 read back intact over his paired runs).

## link.c: the network calls

| the glue's call | here |
|---|---|
| `xb_init_net` | a network game when the mailbox holds a 2-seat transport START (`4C53 02 0C`); the seat from the runs; else a local game (offline play, every hook passes through). The other console never showing (600 runs, or 3 minutes): SYSRES |
| `xb_local_is_master` | seat 1 (the room's host) |
| `xb_open_session(12, rate)` | checks the size; the glue paces its own calls |
| `xb_exchange` | our packet k goes up as run k's slot; the pair of exchange k - 8 comes back (before that, the pair of exchange 0, as the old library primed its queue) |
| `xb_get_info` | queue 8, packet size 12, lsnet's counters; the record lies in link.c's span, as the glue checks |
| `xb_vbl_task` | every field: the FIFO is read and the up queue drains, unless the main context is inside lsnet |
| `xb_close_session`, `xb_hangup_modem`, `xb_ready_to_exit` | after the close (the glue's quit, both consoles past its END barrier): the leave below; the hang-up alone (the halter): DTR off, the screen stays |

The wire, the numbered stream (`chan.h`: nothing lost, repeated or reordered), the seat test and the concurrency rules
are those of the earlier library (its `run.h`/`chan.h` are unchanged): see `chan.h`, `run.h`, `test_wc2.py`. The
helper takes the disc by its title, `ROOM_GAMES` `("WARCRAFT II", 2, K_LOCKSTEP, LS_TRANSPORT, 6)`.

## Leaving

A+B+C+Start on this console's own pad (the game's port-1 copy 0x060FCFBC, Start A C B = 0x0F00) is the player
leaving: every packet then says LEAD 0x80 and the helper ends the game (for everyone when this player is the host,
else for this console). The other console's slot idle for 30 runs is a leave too. The glue's own quit (End Scenario,
the Rematch prompt's Quit) ends in the session close and then the same leave. Any leave waits at most 720 fields for
the helper's RESET, then `ls_sysres` (Aether's guard, or a Lite reboot); the call gone is the same.

## What the player sees (the user's port, kept)

Every behaviour of LikeAGFeld's port is his code on this disc, unchanged but for its names: the setup handshake (the
host picks scenario, resources, units, terrain and its race; the other console its race; hash and start barriers,
`wc2_setup.h`), Opponents locked, the Game speed slider and the waiting console's Select Scenario / Start Game
disabled online, its "Waiting for host to start..." line, Rematch / Quit with sync text (`wc2_rematch.h`,
`wc2_synctext.h`), the post-match keepalive, desync detection and its halter (`wc2_desync.h`, `wc2_guard.h`), Hold
ignored online, replicated deselects, the end-of-match check, the stats screen's 20 s auto-close, a pulled pad not
pausing one side, mouse, 3D Control Pad analog, keyboard and mouse on a 6P tap or in any port (`wc2_input.h`,
`wc2_kbd.h`), and the track's 150-sector postgap.

Changed, for the repository's naming rule only: the Rematch prompt's quit button reads "Quit to Lobby" (13
characters, as the classic text it replaces); the halter's title row reads "WARCRAFT II".

## Evidence

- `test_glue.py`: LikeAGFeld's own host tests (desync, guard, input, kbd, net unit + stream, rematch, setup, session,
  pump, the two-console shim in four scenarios, the drain, the barrier pacing in his five builds), 20 runs, every one
  RESULT PASS; `prove_fail.py` breaks his setup, rematch, desync, guard, input, keyboard, provider and pacing code
  once each and each is caught. Not carried: his `kbd_port_test.c` (it reads the game's 1.BIN and DATA files).
- `test_wc2.py`: link.c's logic against the helper's own code (320-exchange sessions, lost up packets, delay changes,
  lost down bytes, the other console gone, both leaves, the close's leave); the three leave paths; the boot order; the
  built layout (`.text2` at 0x06003000 below the mailbox, cdboot in .text2, link.c in its span); the site tables (50,
  each retail word read from the Redump 1.BIN/2.BIN, each new word a hook symbol, all read by `oldnet.ram_sites`);
  mkwc2.py's IP, boot IP and hook file; the built disc (every retail file at its LBA, byte for byte); no multiply or
  MACH/MACL in link.c's assembly; no old-network names in this folder. `prove_fail.py`: each mutation is caught.
- Gates 1 and 3 on the built Track 01 against the Redump one (oldbytes with the six old boot files as references and
  libgcc/libc as runtime, as `run_all.py`): 0 bytes added, no violation; 595 old runs (65,143 B: SDK and sound driver
  code) in the retail image, 0 written; no named old-network file in the retail tree; 50 RAM sites, 0 inside a run.
- Two-console Beetle rig (two modem kits, each with its own helper on 127.0.0.1 only and a local matchmaker; the disc
  booted alone, the Lite launch), 2026-12-22, seven matches: the session comes up at boot, both consoles go straight
  to Custom Scenario, the waiting one shows "Waiting for host to start...", Opponents is hidden in Custom Settings, the
  host's Start Game with no scenario resolves one from the seed, "SYNCHRONIZING WITH OPPONENT..." at the load, both
  play the match; the helpers' bundle digests are equal on both consoles in every report (to bundles 0-6599), no
  desync. Every leave brought both consoles back to the room in the same seats: the guest's A+B+C+Start (the glue's
  exchanged quit), the host's, End Scenario from the pause menu (the glue's quit: the guest closes first, the host
  follows after 30 idle slots), the guest's console switched off in the session's menus, the host's switched off in
  play (the guest back alone, keeping its seat). The final disc (09B28CF7): digests equal to bundles 0-2999, the
  guest's leave back to the room.
- Beetle (the modem kit's core, one console, no session), a probe disc whose system IP is WC2IP.BIN (so the BIOS
  loads 1.BIN and enters hook_boot, as our launcher does): hook_boot read HOOK.BIN and put 1.BIN's words in, the 2.BIN
  load stopped at 0x002D0000 (0x002D0000 still zero, the hook's first word intact after it), 2.BIN's words went in;
  intro, language screen, title and the main menu at the retail disc's own frames (~7,800 fields); Custom Scenario,
  a map loaded and played offline.

## Port gates

**Native rate, the vanilla disc** (Beetle, one console, offline; `wc2work/rate`): fields per game frame = VBL
counter 0x06064380 (VBL-OUT 0x06004490) per presented frame (the submit flag 0x06064394); in play, counters on
meta_game_loop's call (pool 0x060063CC), game_loop -> game_unit_loop (the tick) and -> packet_process (the turn).

| phase | vanilla, offline | this disc, offline (hook not armed) | in a session |
|---|---|---|---|
| language screen, main menu, Custom Scenario, Select Scenario | 1.00 | (menus reached at the same frames) | 1.00 / 1.045 (the two consoles; a lobby exchange every 2.09 fields) |
| loads (2.BIN, maps), title picture, copyright | static screens | | |
| logos, intro and attract movies | the movie player owns the interrupts (not measured); online the intro never runs | | |
| play, speed option 6 (the default), 3vs3 map with three AI players, 36,000 fields | loop 1.00-1.017, tick 1.003, turn = tick | loop 1.00, tick 1.00 (6,000 fields) | loop 1.008 / 1.012 (~600 fields, both consoles; the game's own 1v1 at speed 6) |
| play, speed option 0..6 | tick 6.0 / 5.0 / 4.0 / 3.008 / 2.003 / 2.003 / 1.003 | | |
| victory, defeat, stats | not measured yet | | |

- **Clock:** 352 wide in every game screen (screenshots 352x224; the user's Mednafen reading: TVMD 0x8011, 28 MHz):
  the return needs `SYS_CHGSYSCK(0)`, which Aether's launcher (`ret_clock`) does.
- **Intro vs no-show:** online the glue opens the session at the intro hook (after 2.BIN's load, ~1,500 fields after
  the launch) and the intro never runs: under `LS_NO_SHOW_S` (90 s).
- **Return:** through Aether's guard (`ls_sysres`; no `LS_NO_GUARD`).
- **CD at the return:** the drive can be streaming (Track 1 plays under the intro and title); Aether's return stops
  it (`rl_cd_stop`). Not measured at a return.
- **Delay:** the room's (6); none fixed. Not measured on a line.
- **GAMES.DB / cover:** product code T-5023H (the retail IP's, kept), in build/db/GAMES.DB; COVERS.PAK not checked
  here (the same code as the feed's earlier WarCraft II entries).
- **Lite:** the rig's launch is the Lite one (the disc booted alone): every leave went through `ls_sysres`, the disc
  rebooted and the console came back to its room and seat. The feed keeps `lite: false` until the launches from Aether
  (In Game Reset on and off) are run.

- **Latency gate:** not measured. Where the frames go (from the code, not a measurement): menus, the cursor and the
  selection box are the game's own local UI (no hook in their path but the port's device rewrite in the same field);
  an order goes into the game's own network turn (the port sets packet speed index 4), the glue exchanges at most
  every 2 fields, and an exchange's pair comes back 8 exchanges later (link.c LIB_Q, which has to cover the wire's
  delay of 6 runs plus a margin: a smaller queue would make every exchange wait). So an order shows about 16 fields
  later than offline, plus the game's own turn; each part still to be measured, stock against a session at two
  delays. LIB_Q is the earlier library's value, kept. The instrument: LikeAGFeld's order fixture (his classic
  patcher's `sim/probes/wc2/order_fixture.py`: a RAM call of `upacket_select_units` 0x06024BC8 for the local player),
  fields from its call to the unit's state change, offline and in sessions at two fixed delays; cursor presses
  are not repeatable (his notes: stateful UI, a hit window of about 8 px).

## Open

- The latency gate above; the Rematch prompt on the rig (needs a finished match; LikeAGFeld's rematch host tests
  pass); the launches from Aether with In Game Reset on and off (the rig has no Aether menu; the leave is lsnet's
  `ls_sysres`, as every hook's); victory/defeat and stats rates; real hardware.
- The room's host on seat 2 (after a rejoin) waits for seat 1 to pick the map: the master is seat 1, as before.

## Credits

LikeAGFeld: the WarCraft II port (its glue, provider, setup handshake and game logic, all carried) and all its
customisations listed above. Aether: link.c, boot.c and this layout. Rudger: the switchboard, the lockstep wire,
lsnet.h, mkdisc, mkonline and the hook pattern.
