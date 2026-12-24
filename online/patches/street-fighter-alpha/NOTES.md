# Street Fighter Alpha (USA): two-player versus online

Disc: Street Fighter Alpha - Warriors' Dreams (USA) T-1206H V1.000 (Redump, 50 tracks, Track 01 26,535,264 bytes, md5
bdc3ac318f0b249b07399d7a7c4eeea4). 1STREAD.PRG (the first read, 321,499 bytes at 0x06008000, entry 0x0600D000; Capcom's
own task system over SBL) md5 9c2314abf1266f6143fd9ca5e82b160c; BACKUP.Z (the save overlay, at 0x06070000) md5
a0d267536f3079b2e471e7917aaa34a8. Display name "Street Fighter Alpha (Aether)", disc SBSFA, title STREET FIGHTER
ALPHA, two lockstep seats, 2-byte pads, match id E074E35A. In games.json and Aether's feed (untested, not offered:
not AETHER_READY). That disc predates the put-back of Aether's return stub (The return): every leave on it is a full
console reset. A release rebuilds the disc, which changes its match id, Track 01 md5 and patch (The return, last item).

Verdict: built; host tests, the Beetle rig (one console against the helper's relay, the two-timing A/B, the save
cases) and the release disc's layout. No MiSTer or Saturn session has run.

## Build

```sh
./build.sh                                                            # build/hook.bin (HARNESS=1: build-harness/)
/usr/bin/python3 -m unittest -v test_sfa test_sfa_igr && /usr/bin/python3 prove_fail.py   # host cc
SFA_CUE="SRC.cue" SFA_DISC="OUT/AetherOnlineGames/Street Fighter Alpha (Aether)/Street Fighter Alpha (Aether).cue" \
    /usr/bin/python3 -m unittest -v test_sfa
HARNESS=1 ./build.sh && SFA_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_hook   # rig/lsharness.py sfa (Beetle)
/usr/bin/python3 -I ../../mkonline.py SBSFA "SRC.cue" OUTDIR --lib DIR    # mksfa.py, then mkdisc.py
```

`mksfa.py --plain` keeps the stock boot and layout with SFAIP.BIN as the system IP, the grown 1STREAD.PRG and the
patched BACKUP.Z: an offline probe disc.

## The disc

Root: `0` (LOADER.BIN), SFA/ (the retail root's own sectors, 1STREAD.PRG first for FLD_KNL), FLD_KNL.BIN, SFAINFO/,
SFAIP.BIN, XBAND/, XBMAP.BIN, then the 231 retail records in stock order (ENDING/ among them, its sectors and its
parent SFA/ unchanged): 240 records, inside the game's GFS table of 255 (0x06053EBC). The game opens files by name.
1STREAD.PRG moves to new sectors after the last file with the hook appended at 0x060567E0; BACKUP.Z keeps its sectors
(same size). Track 01 grows; the audio tracks follow. SFAIP.BIN is the retail IP grown from 0x1800 to 0x2000 (a zero
tail holding the mailbox 0x06003FF8) with its jmp literal IP+0xF64 on hook_boot. The boot IP carries the eight area
codes (the retail one is USA only).

## The hook

Code 0x060567E0- (1STREAD.PRG ends 0x060567DB), bss after it, the rig's mailbox 0x06057600 (HARNESS), the shared save
0x06057800-0x06057FFF; GMAIN.Z loads at 0x06058000. 0x06002000-0x06008000 is the game's (BUP_Init's library and work
area, and buffers), so the IP tail cannot hold a hook. The copy of Aether's stub home is in low work RAM,
0x002FF400-0x002FF947 (The return).

- **Boot** (IP+0xF64): zeroes its bss, takes START's and the session's seeds. In a session it checks, then patches
  1STREAD.PRG in RAM: the main loop's literal of its frame wait (0x0600F2CC) points at hook_step and its bsr to the pad
  cook (0x0600F15E) becomes a nop. The staged save moves to 0x06057800, then HWRAM from 0x06058000 and LWRAM are zeroed.
- **Arming**: until the boot task's scene (0x06056630) reaches 8 (the intro, title, menus and play), each console runs
  its own boot (hook_step calls the frame wait and the stock cook). The logo scene runs from the vblank-in and its end,
  and the load that follows, land on different passes on different consoles. At the first scene-8 pass the hook
  zeroes the pass count (0x06036120), seeds the game's random word (0x0603613C) with the session seed, sets both blocks
  to an idle pad's (the boot's own pad cook left this console's pad there) and arms.
- **The step**, once a main-loop pass after the frame wait: waits while the music's command flag (0x06055E6C) is set
  (the vblank-out runs the CD-DA and sound queue; the intro and the menus wait on that flag, so without the wait a
  scene ends on whichever pass the drive finished), takes this console's pad (the first port holding a pad in SBL's
  peripheral data), steps, and writes both players' blocks (0x06039498, 0x060394A4: type 0, size 2, port = seat,
  held / before / pressed / released) as the cook writes them.
- An absent seat (FFFE) and the helper's sync (FFFF) read as a connected idle pad. The game never sees A+B+C+Start
  (its own reset, 0x0600F164, would jump to *0x0600026C on one console); the leave is lsnet's and returns through
  Aether's guard (no LS_NO_GUARD), its stub home put back first (The return). A lost call resets the console
  (LS_DROP_RESETS).
- **Check word**: the steps, a sum over 0x06036100-0x060361FF (the random word, the pass count, the round state) and
  the blocks, and both held pads.

## The return

Aether's return stub lives at 0x06002800-0x06002D47 and its guard enters it only while its 0x152 longs sum to the seal
(FFFFFFA5); else the guard resets the console (a slow full reset, the call lost). The game takes that RAM as its own.
Measured on the rig (rig/returncheck.py: the release hook on a --plain disc, the stub planted at the boot, a write
watch on the home; one console and a scripted second seat; title, mode select, versus select, versus matches):

- Without the put-back every leave found the home broken: left at run 842 (sum 21731B08), 2,402 (07A52E90) and 4,942
  (90C784DA), each the guard's plain reset. Broken from field 1,513, before the session arms (field 1,522).
- Writers, in order: the BIOS at 0x00001FE8-0x0000258E in field 1,513 (BUP_Init unpacking its library there: inferred
  from the PCs and BACKUP.Z's call); the CD read's copy loop 0x060270B0 (called from 0x060271EC) from run 13, at every
  file load; the second CPU's unpacker 0x06011734-0x06011788 (its job 0x060116F8, run by its loop at 0x0600FF12) from
  run 141: 653,016 stores in 4,942 runs. Before the leave at run 2,402 the unpacker's last store was 6 fields
  earlier; before the one at run 4,942 the last store was the CD copy's, 16 fields earlier.
- So nothing can keep the home whole in play. hook_boot keeps a copy (sfa_igr.h) in a session, before the game's first
  write there; ls_sysres's LS_GUARD_PREP (igr_put) puts it back right before its jump to the guard, and only a copy
  that still sums to the seal (a damaged copy changes nothing: the guard resets, as before). Burning Rangers does the
  same for its CD buffer (patches/burning-rangers/br_igr.h).
- The second CPU: its loop takes a job from 0x0603E2D0 on the main CPU's trigger and stores 0 there when the job is
  over (0x0600FF28). igr_put first waits for that word to read 0 (cache-through, as the game's own waits at
  0x0601206C and 0x06012256 do), at most 0x200000 reads (an estimated second, not measured), and puts nothing back if
  it never does: a put under a running unpacker would be written over while Aether's stub runs from the home. That
  case was not seen on the rig: the job word read 0 at all 2,403 steps of a run and at its leave (a probe build);
  the game's other stores to the word (0x060121F6, 0x06012582, 0x06013140, 0x0601324A) were not traced.
- Every leave goes through ls_sysres, so through igr_put: A+B+C+Start (ls_leave_watch, in hook_step), the helper's
  RESET and a lost call (both in the step's wait). None runs outside the main loop's step.
- The copy's RAM, 0x002FF400-0x002FF947 (1,352 bytes; the hook's window has 192 left for data): low work RAM above the
  0x002F0000 slot's programs (DEMO.Z, the largest there, ends at 0x002FEC24 and names nothing above 0x002FF0C8; the
  .Z files are plain SH-2 programs). No word of 1STREAD.PRG or the 36 .Z files is an address in
  0x002FF0CC-0x002FFBFF (test_sfa's Retail case). On the rig, reads and writes watched over 0x002FEC00-0x002FFFFF for
  5,000 runs (7,777 fields): after hook_boot's zeroing nothing at or above 0x002FF05C was read or written; with the
  copy kept, 2,460 runs: only hook_boot's own stores in it. It ends 0x6B8 below the top of low work RAM (hook_boot's
  zeroing spares 0x400 under its stack pointer, wherever that is). GMAIN.Z's gap under 0x06070000 is its bss (it
  names 0x0606F6C8-0x0606FFC0): not free, though it read as zeros all run.
- hook_boot reads the home cache-through (0x26002800). The rig plants the stub behind the main CPU's cache, which
  still held a line of the IP (0x06002810-0x0600281F): a cached read kept those 16 bytes of the IP in the copy, the
  copy did not sum to the seal and nothing was put back. RAM is what the launcher stored on a console too.
- With it: leaves at runs 842, 2,402 and 4,942 (versus matches), at run 145 (5 fields after the unpacker's first
  store) and at run 15 each entered the stub sealed, the home byte for byte the planted stub and whole for the 30
  fields after (rig/test_returncheck.py runs the 2,402 one, and a build without the put-back that must fail).
- The step does not run during a file load, so neither does the leave watch (as before this change): A+B+C+Start
  held from run 13, the first load, left 293 fields later, at run 15, when the load was over.
- Not covered: a real console and the release disc's boot (the switchboard restores the stub before hook_boot; the
  rig plants it); arcade, training and team mode, the ending and every character but Ryu and Ken (their files may
  use low work RAM the run did not); the second CPU's job in flight at a leave.
- A release: the hook is part of 1STREAD.PRG, so the rebuilt disc has a new match id and Track 01 md5. tools/mkonline.py
  builds it from the Redump image and the boot files and prints the id; its MATCH_IDS row, helper/sbhelper.py's id
  table and games.json take the new id; tools/mkaether.py make (a higher version, its changes line) writes the feed
  entry and the patch; then this file's first paragraph. None of it is done by hand in the feed.

## Saves and unlocks

- BUP name `SF_ALPHA_00` (BACKUP.Z 0x060720C8), comment "ALPHA data", 0x7D4 bytes from 0x06072DF8: the header "Street
  Fighter ZERO", options, button configs, rankings and versus records; +0x7D0/+0x7D1 a byte sum and its complement,
  +0x7D3/+0x7D2 a weighted sum (odd bytes twice) and its complement, the only checks the read makes. The game reads it
  once at boot and writes it from the BACKUP menu.
- Unlocks the save keeps: +76 M. Bison (0x0600CC3C), +77 Akuma (0x0600CC3D), +78 Dan (0x0600CC3E), which SELECT.Z adds
  to the select screen's list (0x002F0CF4), and +79 (0x0600CC35), the mode select's TEAM MODE row (DEMO.Z 0x002F06DE).
  GMAIN.Z sets them in play. BACKUP.Z's no-save defaults (0x0607026A) end in a tail call through 0x060702CC,
  which mksfa.py points at hook_fresh: it sets all four, then makes the call. Offline and online fresh saves alike start
  unlocked; an existing save keeps its own flags.
- Under the online rule: the disc's save is SF_ALPHA_ON (never the retail one); BACKUP.Z's five literals of the BIOS
  BUP table and three of BUP_Init name the hook's (lssave.h), so in a session every console plays the host's save from
  RAM (mkonline `--save SF_ALPHA_ON:002FC000:7D4`), device 1 answers BUP_NON, and only the host's console writes back.

## Gates (emulator tier, Beetle with no cartridge)

- The hook's window: 0x060567DC-0x06057FFF was never written over 24,000 fields of stock play (logos, intro, title,
  menus, fights, pause and config screens, a BACKUP save), and no literal in 1STREAD.PRG or any overlay names it.
- Determinism: rig/lsharness.py's A/B (one console on time, one with cache data_only, 40% of fields stalled) over
  SFA_LOGIC (0x0600B880-0x060567DF, 0x06058000-0x060FFFFF, LWRAM) less SFA_NOISE (vblank flags and counts, the CD
  status, the music and CD-DA state, SMPC results, the sound queue, two bytes of the logo's leftovers): equal at all
  9,000 runs through the intro, the menus, VERSUS MODE, a match's K.O.s and the next match (test_hook).

## Open risks

- The stub copy's RAM is free by the scenes run and the files' words, not by the game's full memory map (The return):
  if a program not run here writes it, that leave is the guard's plain reset again; if one reads it before writing,
  consoles whose launchers differ would read different bytes.
- The music flag wait: if a CD-DA command never completes (a drive fault) the step never ends; the stock game spins
  on the same flag in places (0x06014A18). A long music fade holds the step for its length.
- The vblank-out can pick up a sound command mid-pass, so a task that reads 0x06055E6C in the pass that queued the
  command may see either value; the A/B has not shown it.
- Before arming (about 13 s from boot) the hook reads no FIFO: a RESET or a call drop then is not seen until the intro.
- Not exercised: the hop FLD_KNL -> SFAIP.BIN -> 1STREAD.PRG and the game's GFS over the 240-record root on the
  release disc; arcade mode, training and team mode in a session; the ending (ENDING/); returns on every console as
  host and guest; the Card Manager on Redump and TOSEC images; whether the hidden characters appear on the grid (the
  flags are set and TEAM MODE shows; the grid was not driven to them).
