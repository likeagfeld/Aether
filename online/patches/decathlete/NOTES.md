# DecAthlete (USA): two players online, all modes

Disc: DecAthlete (USA) MK-81115 V1.000 (19960611), Track 01 md5 184a84079bb2fbca2f8486d32c313563, 10 CD-DA tracks;
00EXEC.EXE md5 598350e6f7ed76f483e5b7cc1125b70e. The online disc is SBDEC, its match id in `tools/mkonline.py`; it replaces the one made
from Decathlete for SegaNet (Japan), which played over that disc's own online mode. What Sega changed for it, and why
this hook does what it does: `notes/games/sega-online-versions.md` on claude/experiment-log. None of its code is here.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py dec, rig/twocon.py dec)
/usr/bin/python3 -I mkda.py "SRC.cue" OUT --name SBDEC                # tools/mkonline.py SBDEC SRC.cue OUT does it all
/usr/bin/python3 -m unittest test_turn
```

## The disc

The stock root becomes the game directory DA/ and the online layout comes after the last data sector; its root lists the
retail files too (after ours: 434 records of the 450 the game's table holds), because the game's GFS reads the root. The
10 records that point past Track 01 move along. 00EXEC.EXE goes to new sectors, grown to 0x06056000, where
the event programs load: its last 2 KB are the hook's .text2. DAIP.BIN is the game's IP (0x1800 bytes, now 0x2000) with
the hook in its tail; the AIP's jump (a literal at 0xF10, not the header's first-read field) goes to hook_boot, and in
the system IP to our loader. The AIP leaves for the BIOS when HIRQ says DCHG, which is still up after our loader: that
test is skipped and hook_boot clears the flag, as the game's vblank callback asks it too.

## The hook

Text 0x06003240-0x06003FF7 and 0x06055780-0x06055FFF, bss 0x06002100-, the shared save 0x06002D48-0x0600322B, mailbox
0x06003FF8/0x06003FFC. 0x06002800-0x06002D47 is Aether's stub.

- Lockstep starts at the main loop's first slSynch (the literal 0x0602DB44), so logos, title and demo are in step too.
  There slRandom's state (0x060FFF3C) becomes the session seed and the field counts 0.
- The step is slSynch (0x060104BE, as in Winter Heat): every loop of the game and the event programs calls it once a
  picture, waits, fades and the pause included. Player 1 is SGL's record 0, player 2 record 15 (the second port); the
  game reads SGL's table through a pointer (three literals of 0x0600FEF0, now `hook_per`).
- The game's vblank callback (0x0603B25C) keeps its drawing and sound: scroll map 0x06039914, two palettes 0x0603780A,
  the sound command queue 0x0603A28A. Its two counters, 0x0605024C (+1, the events' clock) and 0x06050258 (+109), go to
  words of the hook's in a session (patch()) and the step counts the game's.
- **A late step needs no help** (emulator, 2027-01-02): the picture is interlaced (slInitSystem type 29, one field a frame), so the VDP1 changes
  its frame buffer every field and the athletes keep up with the ground. Holding SGL's registers back in a wait, as Winter Heat's hook does
  for its events, puts them a frame apart. `late-frame.md` on claude/experiment-log has the runs.
- Background reads: the loading screen before an event polls how many are not in yet (0x06022EE2, called at 0x0602BD16)
  and moves on at 0. Each drive gets there at its own picture, so hook_reads stays in that one step until they are in.
  Every other read is waited for in place, without a step.
- The second processor does SGL's drawing only: no game job (its launch 0x060115AC is SGL's own).
- Dates: the reads of SGL's clock (three literals of 0x0600FEE8) get 1996-06-11 12:00 in a session.
- The online save is DECATHLT_ON (0x4B8 bytes, the retail one is DECATHLETE_), through patches/common/lssave.h.
- The check (LS_PARTS): slRandom ^ the main loop's clock 0x06050250; SGL's fields a frame; the field count; the drive's
  status.

## Whose turn (turn.h)

Mode 0x0604C9FC (0 title and demo, 4 main menu, 1 a game), step 0x0604C9FE (9 the event), event 0x0604C4FE (0 100 m,
1 long jump, 2 shot put, 3 high jump, 4 400 m, 5 hurdles, 6 discus, 7 pole vault, 8 javelin, 9 1500 m). A field event
steps through a list of routines by 0x0604C500, alike in all six programs: 0 sets player 1's try up (one
run), 1 is the try to its result, 2 and 3 the same for player 2, and so on per try; a player not there is skipped
(rig/daroom.py's watch: long jump and shot put, about 1500 runs in an odd state). Who takes part: bit 7 of 0x06046D14 and 0x06046ED0 (the players' blocks
0x06046B5C and 0x06046D18, 0x1BC bytes, +0x1B8).

## Other addresses

Main loop 0x0602DAA4; pads 0x0602D10E: held 0x0604C5A0, pressed 0x0604C598, a word a player; pause 0x0602D75C (a loop of
its own with the same slSynch: both consoles pause together); A+B+C+START to the title 0x0602D694 (never seen in a
session: a pad with all four goes up without its START). The heap 0x06060000-0x060DFFFF is handed out by
0x0602DBB6 as it is; in a session hook_alloc clears each block (the host's own backup RAM work would stay in it). Event programs PSETU, P400, P1500, PHDL, PLONG, PSHOT, PHIGH, PDISC, PPOLE, PJAV .DAT at
0x06056000.

## Runs (emulator)

rig/twocon.py: two Beetle consoles, every step held and the game's memory compared (rig/games/decathlete.py DEC_LOGIC less
DEC_NOISE: the disc library's work area, flags and positions the vblank owns, the read-ahead buffer).

| Run | Result |
|---|---|
| title to the hurdles, discus and pole vault, 40001 runs, console 1 with another cache mode | 0 differences (the read-ahead buffer compared too) |
| the whole DECATHLON, final results, ceremony, into the credits, 72001 runs, console 1 with another cache mode and its drive 400 ms slower a seek | 0 differences |
| the same with the first script, without hook_reads | differs at run 1098, the first loading screen |
| the host's save shared, and no save, 11001 runs, console 1's drive 200 ms slower | 0 differences |
| ARCADE MODE and PRACTICE MODE, 6001 runs each, the same drive; OPTIONS in and out, 1501 runs | 0 differences |
| START by player 1, then by player 2, in the 100 m | both consoles pause and go on together, 0 differences |

rig/lsharness.py: a host's own backup RAM takes the session's save, a guest's stays as it was; DECATHLETE_ untouched.

rig/daroom.py: two consoles in a room, each with its own helper, Adaptive:

| Line | Result |
|---|---|
| 14400,15 | the whole DECATHLON to its final results, 79360 runs, 0 desyncs, 130 of 130 digests equal, 39 tries played at once; then both leave with A+B+C+START and are on their room screens 14.7 and 14.1 s later |
| 14400,60, 1% of the frames damaged | three events, 18990 runs, 0 desyncs, delay 21 |

Launch check (one console from Aether's menu, a scripted second player): started, 1046 runs at 60 a second, left at the
first press, back in the room after 10.7 s.

## Open

- Real Saturn, MiSTer: not run. The script plays badly (fouls, no new records but one): good results and record screens are little tested.
- One console that holds the line for long (a call lost in a load) was not tried here.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id 057E7EEF, rig/swaproom.py --cut) in an event: in the room program within 10 s, the others play on.
