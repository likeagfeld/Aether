# Blast Chamber (USA): two to four Saturns online, one player each

Disc: Blast Chamber (USA) T-13003H V1.000 (19961126), Redump (Track 01 + 22 CD-DA tracks; the Track 01 split checked
against the Redump DAT). 1STPROG.BIN (340704 bytes, md5 4e4ba360019e017f29ee4bc3ba801e21, loaded at 0x06004000, entry
0x060101D8 through the IP's last jsr), 2NDPROG.BIN (123876 bytes, md5 ed0cbea6218f38306854118f0aff82ba, loaded once by
the boot at 0x00200100), SGL (slInitSystem(1): 320x240, the 320 clock). Seats are the game's own multitap mode: four
players, each console's pad 1 is its seat and the hook fills the tap's other connectors from the session.

## Build

```sh
./build.sh                                                            # build/hook.bin (tail + .text2)
HARNESS=1 ./build.sh && BC_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_bc      # host, source and retail rules
/usr/bin/python3 prove_fail.py                                        # every mutation fails its case
/usr/bin/python3 -I ../../tools/mkonline.py SBBLAST SRC.cue OUT --lib BOOT_FILES_DIR  # mkbc.py + mkdisc.py, pinned id
RIG=<kit> python3 ../../rig/lsharness.py bc PLAIN.cue OUT --seats 4 --scripted --logic     # a session in Beetle
```

mkbc.py --plain boots the game from the system IP with the hook (no modem; offline it plays as the stock game): for
single-console probes and the rig only. The release disc is the online-disc layout.

## The disc

mkfm.py's layout on the retail Track 01, which keeps every file and directory where it is (nested directories
included): a new root appended after the last file, and the old root's sector is BC/ (1STPROG.BIN first: FLD_KNL loads
the game directory's first file). The path table keeps every stock directory, renumbered under the new root. The
system IP's first read and its own last jsr (IP+0xFE0) both go to LOADER.BIN (0x00280000); BCIP.BIN is the retail IP at
0x2000 bytes with the hook in its tail and that jsr through hook_boot.

The root's order is the game's: its GFS keeps only the first 40 records of the root (the table 0x06058118 ->
0x060649C0, '.' and '..' included). `0` comes first (the BIOS boots the root's first file), then the game's 35 records,
then BC/, BCINFO/, BCIP.BIN, FLD_KNL.BIN, XBAND/, XBMAP.BIN (LOADER.BIN finds XBAND/ only in the root's first
sector: the whole root is one sector's worth, 1986 bytes), then the three ISO text files the game never opens. The
first build put the online-disc entries first: SOUND fell out of GFS's table, `sound\cube_2nd` could not be sized, its LOW_MEM
load failed and the debug print overran its stack (found in the one-Beetle run, below).

Released disc (feed v0.1): match id 3444CE4A (pinned, mkonline MATCH_IDS), source Track 01
7491d990e6160c58d076c9c248aa9214 (the Redump DAT's), target Track 01 a11eb581ac053dde51cd72f054de3f5e. The target's
root holds `0` (Sega's LOADER.BIN, 44976 bytes), FLD_KNL.BIN (4984) and XBAND/ (XBAND.BIN with the switchboard,
DRAMDB.BIN, XBAND.DAT), all carried by the feed's BPS: Release vmcm make-online, in an offline Linux container with
no boot files folder, made it from the vanilla Redump split with Track 01 = the target md5 (2026-12-16; the
fixture's feed copy had the entry ready, the repo's does not).

## The hook

Homes: the IP tail 0x06003480-0x06003FF8 (the IP's code ends at 0x060033FB, its boot variables at 0x0600345F; the
mailbox is the last 8 bytes); `.text2` rides past 1STPROG.BIN's 340704 bytes in its last sector (1312 bytes of slack)
and hook_boot copies it over the IP's own code, dead by then (the IP takes its two interrupt handlers out, then calls
hook_boot, which never returns): the session save 0x06002000, bss 0x060023C0, .text2 0x06002D50. Aether's in-game-reset
stub 0x06002800-0x06002D47 lies between and is never written: up to the v0.1 disc .text2 and bss lay over it, so every
leave found it broken, its guard fell back to SYSRES and the call was lost. No game literal points into
0x06002000-0x06003FFF (the only one near is the slave stack top 0x06001E00). Free (measured on this build, `sh-elf-nm`): 12 B in the tail, 8 B in `.text2`, 224 B
of bss (the rig's build: 8 B in the tail, 80 B in `.text2`). ls_offer is in `.text2` and limit() in the tail, which makes the room for LS_LSR_GONE (a UART that reads 0xFF 120
times in a row is a lost call). The rig's build has the pad log in ls_offer, so there hook_limit_menu is in the tail too. The rig's mailbox is 0x06001400, in the
BIOS work's unused 0x06001000-0x06001BFF.

- **Boot**: moves the session save from where the switchboard leaves it (0x060FE000) and .text2 into place, zeroes its
  bss, takes START's seed, zeroes 0x060572E0-0x060FFC00 and low RAM (not under the stack), enters 0x060101D8.
- **The pads**: every pad the game reads comes from SGL's table through its pointer 0x0600C5A0, read by seven game
  literals (1STPROG 0x060237C0, 0x060328D0, 0x06041114; 2NDPROG 0x0020B0A0, 0x002107C4, 0x00210828, 0x00210868): the
  data only through 0x06041054 (+2, active low), the rest id checks. In a session they point at the hook's table:
  seat k on port 1's tap connector k (id 0x02), every other connector empty (id 0xFF); the game reads records
  port * 15 + connector, connectors 0-5, so 21 records. Proven in Beetle: with the literals pointed at a table holding
  P1 Right, P1 walked right while all four real pads held Left (stock: all four walked left).
- **Runs**: one per game frame, after its slSynch: the match frame (0x06014C64, 20 Hz: 3 fields), the menu frame
  wrapper (2NDPROG 0x0020EFB8, 60 Hz; the title 30 Hz); the score screens' frame loops, which wait on the vblank count
  instead (2NDPROG literals 0x00217AD0, 0x00217C40); the menus' frameless release wait 0x0020B0A4 (four callers),
  which takes the next run for every pass that still sees a button; and the pause menu's pad read (literal
  0x060231E0): its loop passes with no frame while nothing on screen changes, so every pass is a run. The loads' own slSynch calls (0x0603492C,
  0x06049FA0, 0x0020AAF0, 0x0020F968) stay stock: their count is each console's CD time. Lockstep arms
  at the first boot movie, the first thing the game shows: 12.5 s after power-on on the rig (field 752).
- **The clock**: NOW (0x0606A074) is what every game timer and the match clock read. Stock, each frame wait sets it from
  the vblank count, so a console whose frame ran long moved its clock ahead (the A/B's first real split, run ~1050). In
  a session the waits keep the stock pacing on the real count, and NOW moves by the frame's nominal fields: 3 +
  0x06054384 in a match, 1 - 0x0021A98E in the menus. Arming zeroes NOW, its last value and the menus' idle stamp;
  the menus' clock start (0x0020AB6E) reads the session's clock.
- **RNG**: newlib rand() (state at *_impure_ptr + 48); srand is never called; arming seeds it from the session seed.
  slRandom draws only inside slSynch and the game never reads its state. discover.py's "RNG" 0x06037DAA is not one.
- **No attract online**: every menu idles to the in-engine DEMO PLAY and the score table when NOW passes the idle stamp
  0x0021983C by 0x708; in a session the menu frame keeps that gap at 0x700 at most.
- **Movies** (10 AVS, one dispatcher 2NDPROG 0x0020A9A2: ATD attract, LOGO and CUBINT at boot, CUBFIN, SINGLE, and a
  winner's M<colour> after a match): both pad polls (0x0020A87C, 0x0020A7E0) skip on any seat's Start. Online the polls
  step at most one run a field and only once its bundle is in (never a wait), so either player's skip ends it on every
  console at the same run; the dispatcher's call of the movie program then steps with LS_PAD_SYNC until every seat is
  SYNC, so every console leaves the movie at one run.
  The three boot movies too (62.6 s in all): one Start from any player and every console goes on to the title, as
  the retail disc does. The game asks for that Start after the movie (0x0020E090 reads the poll's pads), so hook_movie
  leaves it there on every console, also one whose own movie had ended before the press.
  A poll without its bundle sends STALL, at once and every half second: bundles are lost in the load before a movie (the
  UART's FIFO holds 16 bytes and nothing reads it), and with no STALL the helper never sent them again (rig: both
  consoles stood at one run until the movie's own end). Reading the line in the vblank as well changed nothing.
  The poll that finds the bundle after a STALL sends the closing packet: on a 133 ms line (rig, 7 fields) the helper's
  waits in the movie read 167 ms (median) with it and 233 without, its round trip and ask rose to 166 and not to 244.
- **Leaving**: A+B+C+Start on this console's pad, held two fields, leaves from any scene (the game's vblank callback,
  loads and movies included): lsnet's ls_sysres, back to Aether through its guard, or the Lite room. A bundle's
  A+B+C+Start drops Start, so a leaving player never pauses anyone. Every exit the game takes through SYS_EXECDMP (all
  players' A+B+C+Start, the quit entries, file and load errors, the lid) is a leave in a session.
- **The save**: BLASTCHAMBR (0x390 bytes: options and solo levels) becomes BLASTCH_ON, its data read only from the
  LOAD screen and the A+B+C+Start save. **But the boot looks at the memory too** (0x00214EAE, between the opening and the
  title): each device's state (0x060118D0), the save's name (0x06010AE4), the free blocks (0x06010864); a full or
  unusable memory gets a question ("GAMES MAY NOT BE SAVED UNDER THESE CONDITIONS ..."). In a session every BUP call goes through ls_bup (lssave.h): every console reads the host's
  BLASTCH_ON, a write updates the session's copy and only the host's backup RAM.

## Controllers

The game takes two device ids only, the digital pad (0x02) and the analog stick 0x15 (`cmp/eq #2` / `cmp/eq #21` at
0x0020B084/88, 0x002107E2/E6, 0x0021080A/0E, 0x00210846/4A; 2NDPROG.BIN). Before the first boot movie it checks port 1
twice, in loops with no frame step:
- "CONNECT CONTROL PAD TO PORT 1": the loop at 0x0020E2C4 over 0x0020B078 (table literal 0x0020B0A0) waits for one of
  the two ids;
- "UNSUPPORTED PERIPHERAL. PLEASE REMOVE": the scan 0x002107D4 (table literal 0x00210828, called through 0x0020E600)
  refuses every id but the two and 0xFF (nothing).
A 3D pad in analog mode (0x16) fails the first; with only the first passed, the second. The retail game stays on the
first screen (Beetle: 3,000 fields), and so did a session's console (two Saturns, 2026-12-23): the session armed at the
first movie, so both checks read the console's real table.

In a session the vblank puts the session's table in place (`table()`: every seat a digital pad, nothing held) at the
first field 2NDPROG's last table literal (0x00210868) holds SGL's pointer: the file loads upwards, so its other literals
are in memory too, and nothing is written into low RAM before that. Both checks then read id 0x02 whatever is plugged in.
`arm()` calls `table()` once more, so a literal loaded late or again is right from the first movie, and the vblank's test
puts it back within a field if 2NDPROG's last literal is ever loaded again. This console's wire pad and A+B+C+Start
(`bc_local`) take any digital or analog device whose record has the two button bytes (ids below 0x20 with a size
nibble of 2 or more: both formats begin with the standard buttons, SMPC manual ST-169-R1 tables 3.10 and 3.11; a record
still all zeros is no pad, never A+B+C+Start), so
a 3D pad plays in either mode with its D-pad and buttons; its stick is not read (the game has no analog control).
With no session nothing is written: the disc plays as the retail game, where that pad must be in digital mode.

Beetle, 2026-12-24 (rig build, plain layout): analog pad in a session: old hook "never armed" on the first screen; with
this, armed, 1,200 runs into a match, every one of this console's pads as scripted; a digital pad the same before and
after; offline the fixed disc's screens equal the retail disc's with either pad. Not on a Saturn. That 0x16 is the 3D
pad's analog id rests on the emulator and the other hooks, not on a Sega document.

## Desync audit (D1-D29)

| | Status | Evidence |
|---|---|---|
| D1 | covered | the boot's memory check (The save, above) goes through ls_bup, which answers alike on every console as long as the front end leaves a save block, which it does since 9852c329a. Without one each console asks its own memory: on the v0.1 hook and on this one, one console with a full memory stood at the question while the other played on (Beetle, 2026-12-24: notes/experiments/desync-blast-chamber.md) |
| D2 | safe | no screen advances on CD-DA end: no game exit reads the CD status (the vblank callback's lid check is a leave); the CD library's position words differ per console (named noise) and no game code reads them |
| D3 | safe | loads (LoadFile/LoadView/LoadMap) block; no game state is stepped by load completion |
| D4 | safe | slRandom drawn in slSynch, never read by the game (0 reads of GBR+0x33C) |
| D5 | safe | one slIntFunction (0x06012258): the vblank count, sound timers, the lid check; no RNG, no game state |
| D6 | fixed | arming seeds rand() from the session seed |
| D7 | fixed | the vblank count's game readers: the two frame waits (now by frames), the clock starts, sound deadlines (audio only), a debug print |
| D8 | n/a | SGL: pads parsed into its table, which the game never reads in a session |
| D9 | n/a | no pad-block reset |
| D10 | covered | 7 of 7 table-pointer literals; the data read 0x06041054 has 4 callers, all through them |
| D11 | covered | slSynch 6 sites: 2 runs, 4 loads; 0x06040D0A 5 users: 2 runs (score loops), 3 one-off or inside a frame; 0x06040D24 12 users: the pause loops (runs by their pad read), the rest one-off (match end, pause entry, movie dispatcher); pad spins: 0x0020B0A4 (runs), 0x002107D4's (a pad present: always, in a session) |
| D12 | named | the loads' frames step nothing (no pads read) |
| D13 | fixed | attract demo, score table held off (idle stamp) |
| D14 | safe | loads are by scene, the same files on every console |
| D15 | fixed | the host's save through ls_bup; nothing is decoded from it at boot |
| D18 | arm at the first boot movie | before it the first screens read the pad's type only, from the session's table (Controllers) |
| D19 | fixed | movies: shared skip, SYNC end |
| D20 | covered | every SYS_EXECDMP exit is a leave |
| D21 | covered | players join by pressing A on their own seat's connector; empty seats show no pad |
| D25 | covered | -mhitachi (hook_vbl runs in the interrupt; the game is SHC) |
| D26 | covered | one run per game frame at 20, 30 and 60 Hz: the step count per frame is the same on every console; the A/B proves equal runs across the switches |

## Gates

1. Clock: 320 (slInitSystem(1) at 0x06012C3C; SGL's SYS_CHGSYSCK runs at init only): no 352 phase.
2. Intro vs no-show: the first run is the first boot movie's first poll, 12.5 s after power-on (rig, field 752), however
   long the movies play: far below LS_NO_SHOW_S (90 s), which counts to the first run only.
3. Return path: every leave is ls_sysres (Aether's guard, the Lite mark's reboot, else the stop colour); the hook uses
   no SYSRES of its own and no LS_NO_GUARD.
4. CD state at return: a leave can come mid-load or mid-movie (CD streaming); the guard's return handles a busy drive
   as for every port. Not measured on hardware.
5. Delay: the room's; the helper settled at 3 runs in the one-Beetle run (round trip 163 ms). The match runs at 20 Hz,
   so a run is 50 ms there.
7. GAMES.DB: T-13003H is in build/db/GAMES.DB (offset 36364; T-13003H-50 is the European disc). COVERS.PAK: CardBuilder's
   cover-pack count is the remaining check.

## Tests

- Host (`test_bc`): the local pad (13 records), the game's pad (16 pads), the session table (180 records); source
  rules (the table word-aligned, the seven literals armed and restored, the run after slSynch, the clock by frames,
  arming's clock and seed, no attract, a movie never waits and ends together, resets leave, boot's order, nothing boot
  calls in .text2); against the retail files (the literals, the clock literal, the 1312-byte slack, both layouts build).
- `prove_fail.py`: 44 mutations, 0 survived.
- Two consoles (rig/twocon.py, Beetle; modelled timing, the swapped layout): 6,002 runs with a whole four-player match,
  the winner and stats screens and the memory screen, 1,500 checks, 0 desyncs; the boot movies skipped by seat 1 or by
  seat 2, not skipped at all, and with a bundle lost on each console, a 150 ms CD delay and 90 fields of skew: every
  movie left at one run on both.
- Beetle, the rig (rig/lsharness.py bc, this PC through a Windows kit shim): four seats from the title through a
  match, the WINNER and stats screens, the post-match memory screen and the next round, with the session save (SAV1,
  host own, guest not). A/B (one console on time, one with the CPU cache off, 40% of fields jittered, a 2-bundle
  window, ~800 stalls in 9000 runs): game state equal outside the named noise (BC_NOISE: SMPC and CD status, the CDC
  position, the vblank count, FRT and sound timing, the sound command queue pointer, SGL's raw pad table, the VDP2
  frame count, the CD-DA position words 0x0605A930 and 0x0606AAB0) through 5400 runs: the title, the menus, the
  player select, a four-player match, WINNER, the stats screen, up to the end of the winner's movie. Past a movie
  the two runs stop being comparable by construction: each run's own console sends SYNC from the end of its own
  movie (B, jittered, ends it at an earlier run), so their bundles differ from there; in a session every console
  sees the same bundles and leaves at the run whose bundle is SYNC in every seat (the measured split is exactly that:
  B left the movie one run before A). Two consoles in one session are the check for what follows a movie. The rig
  found the first real split (the clock, run ~1050), the misaligned table (an address error at run 7) and the
  WINNER screen's release wait.
- One Beetle + a local sbhelper (the modem kit's worker bridged to the helper, a one-seat session file): the release
  disc dials, says HELLO, GO, boots through LOADER, FLD_KNL and BCIP.BIN, arms at the title, plays a match with two
  pauses (CONTINUE), 12927 runs, rx errors 0, desyncs 0. Booted without a session (the id not in the session file) it
  shows the game's own Lite rooms (P1-P4 seats). This tier found the release IP's jsr still on the game's entry (a
  SEGA logo forever), GFS's 40-record root, and the pause loop's frameless passes.
- Not yet: two consoles in one session (rig or hardware), Lite from Aether with In Game Reset on and off, a multitap
  plugged in on a real console, MiSTer, real Saturns.
