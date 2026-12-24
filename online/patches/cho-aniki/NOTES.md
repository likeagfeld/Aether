# Cho Aniki (Japan): the game's own two-player co-op, online

Disc: Chou Aniki - Kyuukyoku... Otoko no Gyakushuu (Japan) T-2503G V1.000 (Redump, Track 01 283,082,016 bytes, md5
4cfc765d24e06db5872f599c05d7d7bd, 21 audio tracks). 0KRNL.BIN (the first read, 478,618 bytes at 0x06010000, master
stack 0x06010000) md5 86eeb0991304a1682d84820264f4f642. Display name "Cho Aniki (Aether)", disc SBCHO, title CHO
ANIKI, two lockstep seats, 2-byte pads. In games.json and Aether's feed (v0.1, untested, not AETHER_READY).

Verdict: built; host tests, the offline (--plain) disc and the release disc's boot only. No session has run (no rig,
no MiSTer, no Saturn).

## The mode

Title menu item 2 ("アツく、2人で!") starts two-player co-op: Idaten on pad 1, Benten on pad 2, through the whole
game; a player out of lives is offered "参加するかい?" (join again with a credit). Online seat 1 is pad 1 (the host)
and seat 2 pad 2; the host works the menus as on one console, and seat 2 plays Benten.

## Build

```sh
SB_BUILD_IMAGE=switchboard-build:latest ./build.sh                    # build/hook.bin
/usr/bin/python3 -m unittest -v test_cho && /usr/bin/python3 prove_fail.py           # host cc
CHO_CUE="SRC.cue" CHO_DISC="OUT/AetherOnlineGames/SBCHO/SBCHO.cue" /usr/bin/python3 -m unittest -v test_cho
/usr/bin/python3 -I ../../mkonline.py SBCHO "SRC.cue" OUTDIR --lib DIR   # mkcho.py, then mkdisc.py --mailbox 06003FFC
```

`mkcho.py --plain` keeps the stock boot and layout with CHOIP.BIN as the system IP: an offline probe disc.

## The disc

Root: `0` (LOADER.BIN), CHOANIKI/ (the retail root's own two sectors, 0KRNL.BIN first for FLD_KNL), the 64 retail
files in their stock order, then FLD_KNL.BIN, CHOINFO/, CHOIP.BIN, XBAND/, XBMAP.BIN: 73 records, inside the game's
GFS table of 96 (GFS_Init's directory table at 0x060117B8); the game opens its files by name. Every retail file is
byte for byte stock, 0KRNL.BIN included. Track 01 grows (the audio tracks move); the game plays its music by track
number (CDB state: title track 16, select 22, stage 1 tracks 4 and 5, repeat 15), so nothing records a track's FAD.
The boot IP is mkker4.system_ip's (JTUBKAEL, first read the LOADER at 0x00280000). CHOIP.BIN is the retail IP (size
0x1190) grown to 0x2000 with the hook at 0x06003200 and the IP's own jmp literal (IP+0xF64, 0x06002F64) on hook_boot.

hook.bin md5 772768f4c702061468b94e783b0010cf gives match id **11659EE9** and, with switchboard.bin
5611f7ab7d94c7522486b9509911d9b8 (this branch on main 022907f), Track 01 md5 0c46c7c4619318986ef4fcc19fc8a54f
(285,690,384 bytes; the same from two builds). Both move with any hook or switchboard build.

## The hook

CHOIP.BIN tail 0x06003200-0x06003FF0 (3568 of 3576 bytes), mailbox 0x06003FF8, bss 0x0600A000-0x0600A0CC (204 of
4096). No room for LS_LSR_GONE, the bound on a UART that reads 0xFF: it is left out.

- **Boot** (IP+0xF64): zeroes its bss, takes START's seed. In a session it checks, then patches 0KRNL.BIN in RAM:
  the decode 0x06013B18 starts `mov.l @(1,pc),r0; jmp @r0` to hook_pad_entry, and the movie program's two pad readers
  0x0604FB10 / 0x0604FB84 start `rts; nop`. Any word not stock: no patch, the stock game. Then it zeroes HWRAM past
  0KRNL.BIN and LWRAM (not under the stack) and enters 0x06010000. Offline nothing is patched.
- **The step** is the decode, which every scene's pad handler calls once per frame (one bsr at 0x06014462 and six pool
  words). This console's pad is port 1's record as the vblank-out (0x06012A30) copies it to 0x0600BF40 (status, id,
  data active low): status 0 is a pad, sent active high as `R L D U St A C B | R X Y Z L 0 0 0`, the game's own
  layout. The run's pads go to 0x06013AA0 (P1) and 0x06013AA2 (P2) as the decode writes them; bits 0-2 never set (5
  is the game's "no pad"); the stock rule mode 9 / 0x060557AA 14 -> both 5 is kept. The first step arms the line.
- **A+B+C+Start**: the game never sees all four (Start is cleared). A vblank-out chain (ls_vbl.h, re-chained at
  every step) watches port 1's record and the movie's copy (0x06051610); held two fields in a session, the console
  leaves at once through lsnet's ls_sysres (Aether's guard; no guard: it stops on orange). Loads read no pad, so a
  press during one counts once the next scene reads pads. A lost call leaves the same way (LS_DROP_RESETS).
- **Movies** (25 CPK; the opening, the prologue, stage clears, continue, game over, ending) play in their own program
  0x0604FBEC. Online its first pad reader 0x0604FB10 jumps to hook_movie_pad and the second is `rts`: at most one
  run a field, only when its bundle is in (never a wait: ls_ask, which has a lost bundle sent again), and both seats' reads (cho_movie_seat, the game's
  0x0604F8C0 / 0x0604F9F4 rules) run on the bundle's pads, so either player's Start (or B in movie 5) skips on every
  console at the same run. The program's one call (pool word 0x06010C28) goes to hook_movie, which then steps with
  LS_PAD_SYNC until a bundle where every seat is SYNC: every console leaves the movie at one run, and a skip a seat
  pressed while this console's movie had already ended is still applied here. Movie 5 is the "press Start" screen
  after the playable prologue (Botei alone, one sprite): with no Start there the game goes back to the title.
- **Title**: 0x060557B0 (frames idle) is held at 0 while the mode 0x060557A4 is 1, so no attract movie starts.
- **Check word**: the mode, the sub-mode 0x060557A6, and each player's score and x: long +0x20 (a digit a byte) and long
  +0 (16.16) of the players' records 0x06016E10 and 0x06016E50. No pad word: the bundle's are the same on both consoles.

## Gates (measured before the build, Mednafen 1.32.1 and static; emulator tier)

Clock 320 in nine states (title, menu, select, prologue, cutscene, stage 1, boss, game over, continue): no 352 mode,
no SYS_CHGSYSCK on the return. The title is up ~20 s after power-on, the first step is there: well under
LS_NO_SHOW_S. Hook home: no PC-relative load of 0KRNL.BIN points into 0x06002000-0x0600BEFF (the pad copy is
0x0600BF00-0x0600BF47); a canary over 0x06003200-0x0600FC00 stayed whole through the title, two players, the
prologue, stage 1, its boss, a game over and the continue movie; the stack reached 0x0600FD00. No load of 0x06000354
/ 0x06000358: the game keeps no save. The game's own exits (lid open, A+B+C+Start at the title) go through
*0x0600026C, Aether's guard. Delay: the room's (not measured).

## Tests

- Host (`test_cho`, 30 with the disc): the local pad against a model of the decode (15 records), the game's pad word
  (16 pads), START's seed, the check word; Start and the leave are the helper's; source rules (offline untouched,
  every word checked before any write, the patch table, the step's order, the addresses, the entry keeps PR, r1-r7,
  MACH and MACL, lsnet knobs, no multiply in the compiled hook, the hook home clear of Aether's stub and guard);
  against the retail files (stock words, the decode's seven callers, no save, the IP); the builder and mkonline entry;
  the built disc (CHOIP.BIN = the retail IP + hook + jmp + size, the boot IP, every game file stock in both
  directories, audio untouched, the helper reads CHO ANIKI with 2 seats).
- `prove_fail.py`: 55 mutations, 0 survived.
- Mednafen 1.32.1 (ss.cart none, per-run override config): the --plain disc boots through CHOIP's code and hook_boot
  to the title, two players, the prologue and stage 1 with Benten scoring; 0KRNL.BIN unpatched in RAM offline. The
  release disc boots the LOADER into the switchboard ("No helper answered").
- Rig, two consoles (rig/twocon.py, Beetle; modelled timing): the prologue's movies, skipped by either seat, also with
  a bundle lost on each console, a 150 ms CD delay and 90 fields of skew: every movie left at one run on both. 4,203 runs
  with about 2,600 of stage 1 played by both: 1,050 checks, 0 desyncs, and, since the check word then held little of the game,
  the two screens compared every 100 runs: 43 of 43 pairs equal.
- The same rig, `--hold`, one CD 150 ms slower (2026-12-23): 3,301 runs held, stage 1 played by both from run 1,950,
  CHO_LOGIC (2,048 KB less CHO_NOISE) equal at every step on both; 825 checks, 0 desyncs. CHO_NOISE is what differed in
  whole dumps, each by its writer: the vblank's screen fade (the glow behind the clouds is a field or two apart), and the
  CD, stream, movie and sound libraries' state and buffers; the movie's buffers count again in a stage. A planted split
  (0x100 on one console's copy of the first player's score at run 2,300) is a desync from 2,304 on, at all 49 checks.
- Not yet: MiSTer, two Saturns; a continue, a movie at two speeds, a boss, stages 2-6, the ending; returns on every console as host and guest; the Card Manager on Redump and TOSEC images.

Also not exercised: the release layout's hop FLD_KNL -> CHOIP.BIN -> 0KRNL.BIN and the game's GFS over the 73-record
root (the emulator stops at the switchboard menu with no helper), and hook_boot's patch of 0KRNL.BIN (offline never
calls it). The rig's first session is their gate.

## Open risks

- The check word sees the two players only: a fork in the enemies or the shots shows when it reaches a score, a position
  or the mode. Six bits of it go up with each check, so one check in 64 misses a difference.
- cho_local differs from the decode on records no pad sends (status not 0: the decode passes the raw word; data
  0x0000: the decode writes 0): this console's pad only, never a split.

- The game's RNG was not located (no known LCG constant, no read of a free-running counter, the RTC copy 0x0600BF20
  unread): the two-console A/B is the check.
- Two frame loops tick without the decode (0x06010A78, 0x06010D76): no step there; they are assumed to run the same
  number of frames on both consoles.
- Movies are silence on the line for their whole length (no keepalive, as Guardian Heroes and Oasis); the ending runs
  minutes.
- The divider is used at four game sites (0x06038A7A, 0x06040DA4, 0x06044CA2, 0x060459A4) with no zero test checked
  (D29).
- The step runs inside each scene's pad handler, after the frame tick: a frame that takes two vblanks still steps
  once.
