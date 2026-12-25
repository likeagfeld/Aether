# Virtua Fighter 2 (USA): two-player versus online, with the host's online save

Disc: Virtua Fighter 2 (USA) MK-81014 V1.005 (19951113), NAS `roms/sega/saturn/1_FIGHTING/Virtua Fighter 2 (USA) (RE)/`
(Redump "(RE)", Track 01 md5 59931fdb3d121315268ca2a6348ad8d6, 34 tracks); AAAVF2.BIN (the first-read file, 671548
bytes at 0x06004000) md5 1acdfa12fb33c818bfcd2f0a6a587323. Display name "Virtua Fighter 2 (Aether)", disc SBVF2, title
VIRTUA FIGHTER 2, match id 6D6A0788. Not in Aether's feed (mkaether.py) yet.

Verdict: feasible, built, run only on the rig's two Beetle consoles (below). The rest is from the disassembly and
host tests; no run on the online layout or on hardware.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh && VF2_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_hook   # rig/lsharness.py vf2
VF2_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_mkvf2         # host; prove_fail.py likewise
/usr/bin/python3 -I mkvf2.py "SRC.cue" OUT --name SBVF2 --lib DIR     # the online layout + hook, untouched audio
/usr/bin/python3 -I ../../mkdisc.py OUT/SBVF2.cue SB --dial '#199#' --wait '#099#' --mailbox 06003FFC \
    --save VFIGHTER_ON:002FC000:2CA8 --zero-unread --game-id 6D6A0788
```

mkonline.py SBVF2 does the last two. mkvf2.py --plain boots the stock IP with the hook in its tail (no modem; the hook
plays as the stock game). Rooms give VIRTUA FIGHTER 2 two lockstep seats, 2-byte pads, delay 6, and its title waits for
START (helper TITLE_START).

## The disc

mkfv.py's layout. The stock root (188 files, 4 sectors) becomes VF/; the new root (5 sectors) lists `0`, FLD_KNL.BIN,
VF/, VF2IP.BIN, VFINFO/, XBAND/, XBMAP.BIN, then the 188 game files again; VF/ is fid 4. The game's directory table
holds 200 records (0x06031C88: 0xC8 at 0x060A9CB0); the new root needs 197 with "." and "..". mkvf2.py refuses a root
past 200.

## The hook (VF2IP.BIN tail 0x06002E40-0x06003E88, 4168 of 4536 bytes; bss 0x06002270-0x0600236C; mailbox 0x06003FF8)

- Boot (the IP's jmp literal 0xE28 -> hook_boot): zeroes S and G, takes START's seed and the session seed from the
  mailbox, zeroes 0x060A3F3C-0x060A7F40 and 0x060B1D28-0x060FFC00 (the game clears only 0x060A7F40-0x060B1D28), takes
  the staged save (header to bss, data to 0x060C8000, stage marker cleared), and in a session sets the play-time
  vblank callback (0x06037830) to rts. Zeroes low RAM and enters 0x06004000.
- Lockstep starts at the title's init (state table entry 1, 0x0605D370 -> 0x0602EEF0). There the hook patches the
  session words and literals, sets slRandom's state (0x060FFF34) to the session seed and the table RNG's indexes
  (0x06091D94/95) from it, zeroes the pad block's words (0x060AE9B2-B6, CA-CE), drops the save data and lets the
  host's writes through.
- Session words: the title's countdown to the attract movie (0x0602F18A bf -> bra; hook_pad also holds the countdown
  at 1 in mode 2, since START is taken only while it is 1..0x100), the soft reset (ABC+Start, 0x06004344: bra to its
  "no reset" return 0x060043CA), slSynch's bsr to slRandom (0x0604D2C8: the loaders call slSynch until a read
  finishes; hook_pad draws once a run instead), the play-time callback and the draw's FRT time of each task
  (0x06004898 sts mach,r0 -> mov #0,r0; the hair/spark update 0x0602E052 skips when two tasks' times pass 0xF00).
- One run per main-loop pass (0x0600406E): in place of its pad update 0x0603385C (literal 0x0600410C) the hook sends
  this console's port-1 pad, waits for the run's bundle and writes both ports into fake SGL records (port 1 at
  0x06002100, port 2 at +0x168; bytes 0-5 each), then calls the game's own update.
- Session literals: the 12 game literal pools of SGL's record pointer variable 0x060F9C5C point at `fake_per`; the 16
  of slSynch's call count 0x060FFC22 and the one of its low byte (0x0603DF48) at the hook's count, one a run; state
  33's two reads of SGL's per-port device counts (0x060F9C62/63) at a 1.
- slRandom on both SH-2s. The draw task 0x06017A78 posts player 2's draw (0x06017AF8) to the slave SH-2 through
  SGL's command list (0x30, function, at the GBR+72 pointer) and draws player 1 itself; both reach the hair update
  0x0602E052, whose call at 0x0602E14A draws slRandom per hair node: about 9 master and 8 slave calls a fight step, at
  the same time, each an unlocked load (0x0604D3A2) and store (0x0604D3AE) of the one state. Draws are lost when the
  two overlap, and which ones depends on when the slave picks its command up, so two consoles end a step one draw
  apart and the fight splits. In a session's boot (rand_split, before the game starts the slave, never put back)
  slRandom's second instruction becomes jmp @r1 and its multiplier literal 0x0604D560 (one reader) the hook's
  vf2_rand: the master draws as before, the slave (BCR1 bit 15, read as the BIOS's reset entry reads it) draws the
  same generator on its own state vf2_slave_rng (bss, reached past the cache from both SH-2s, set to ~seed at the
  title's init). r0 and r1 change and MACL is put back, as in slRandom. About 9 cycles more a call on the master and
  11 on the slave (some 130 and 90 a fight step). The slave's state is not in the state check (the master would read
  it mid-draw); it feeds only what the slave draws: the hair, and player 2's choice below.
  The slave also runs player 2's step (0x06008224, 0x06007DFC at a fight's start) beside player 1's. It is a second
  caller: the move scripts' random branch (op 11, 0x0600DC90, its call at 0x0600DC9C). Of the 1,359 scripts at 0x06068F64
  three have it, 0x20D and 0x3E6 with no chance to branch, and 0x283, which picks one of seven moves on its first step: a
  fighter's standing stance (0x0607CDAC; whose is not known). So a fight's trace shows only the hair unless that fighter is
  player 2. vf2_rand covers it.
- Not needed (FV had them): VDP1 end status (no reader), a character-select overlay (none).
- Pause: Start on either pad (0x0600412A, from the pad block's edges), so it pauses both consoles alike.
- Built with -mhitachi. The entries run from the main loop, the save module and the state table; no hook code runs in
  an interrupt.

## The online save

One file: VFIGHTER2_X (name at 0x0609F898), comment "VF2 data", 0x2CA8 bytes from 0x0023C000 (options, records, play
statistics). BACKUP.BIN, loaded to 0x0023C000 at boot, is the fresh image (its first 0x2CA8 bytes; text after). Read
three times, all in the one pass of state 0: BUP_Init 0x06036F18 (lib 0x060C2000, work 0x060C6000), Stat per device, a
probe Read into 0x060C8000 per device, the Read 0x06037194 into 0x0023C000, then BUP_Init and that Read again, unless
two devices hold the save (then state 35 asks which). With none, the probe loads BACKUP.BIN and writes it. When the last
Read fails, 0x060372FC deletes the save, loads BACKUP.BIN, writes it and shows the save message (state 31). No Read
comes after the title but state 36's, which needs two devices, and the debug menu's (0x0603F160).

- Its own save: mkvf2.py renames VFIGHTER2_X to VFIGHTER_ON.
- The host's save in a session: staged at 0x002FC000; hook_boot keeps the header in bss and the data at 0x060C8000,
  the boot's own probe buffer, to the title's init. Nothing else writes 0x060C8000-0x060CACA8 before that: the BIOS's
  library writes 0x060C2000-0x060C583B and 0x060C6000-0x060C638B, and no code state 0, the vblank list or the draw
  tasks reach holds an address between 0x060C8000 and 0x060CC000 but the probe's (the fight loader's 0x060CA000 and
  the title's work area 0x060C0000 come later).
- Who writes backup RAM: the host only, from the title's init on, and not after a failed Read into 0x0023C000, nor
  with a save of another size than 0x2CA8. Before the title only a host that shared no save writes, once, with
  BUP_Write's overwrite check on; if that finds a file (one the switchboard could not read) or fails, the host writes
  nothing that session. A guest never writes, the session's end included: its image is the host's until the reset.
- The backup RAM calls: *0x06000354 through 10 literals (ops 1-10, SetDate from the RTC on every write) and BUP_Init's
  literal 0x06036F44, as FV. A write of any other file (the debug menu's) answers "full" alike.
- Unlocks: none. Dural is a select-screen button code (CHEATS.PAK MK-81014 "Play As Dural" pokes 0x0609836E and
  0x060A9BD6); the save holds no unlock flag. BACKUP.BIN is left as it is.

## Game facts (stock disc)

- Main loop 0x0600406E: CD status 0x0603375C, pad update 0x0603385C, soft-reset check 0x0600432E, pause 0x0600412A,
  the state's run (table 0x0605D360, 16 bytes a state; mode 0x060A7F40), draw 0x06004842, slSynch 0x0604D2C2.
  0x060E0034 counts down each pass unless paused (bit 5 of 0x060E002C).
- States: 0 boot, 1/2 title (countdown 0x140 - x; START -> 19, 0 -> 5/3), 5/6 interlude (-> 25 movie only from the
  title's attract path, else -> 1), 19/20 mode select, 25/26 the movie (MOVIE.BIN at 0x060B2000), 31/32 the save
  message, 35/36 device choice (internal and cartridge both hold the save).
- Pads: game block 0x060AE9B0, 0x18 a player: type, cur, edge, prev (active high). Soft reset: either cur == 0x0F00
  with a START edge.
- slRandom 0x0604D3A0 (x * 0x41C64E6D + 0x3039); slSynch increments gbr+34 itself; the table RNG 0x06024CD0 reads
  0x06091D98 by the indexes at 0x06091D94/95, drawn at boot.
- Overlays with code: MOVIE.BIN only (the attract path loads it; it reads the record pointer once).

## Bench checklist (not run)

1. `HARNESS=1 ./build.sh`, then test_hook.py on the Mac rig (VF2_CUE): fast, slow and jittered lines, the shared
   save, no save, offline.
2. Single console, plain disc: boot to the title, START, VS mode, character select, a fight; Options and records;
   the title sits at START (no attract) only in a session, so check the stock attract still runs offline.
3. Mac + MiSTer session, delay 6: 0 desyncs over a long VS run with K.O.s, ring-outs and rematches; equal bundle
   digests; both screens held at one run.
4. The session save: an option changed in the host's VFIGHTER_ON shows on both consoles; the guest's backup RAM is
   unchanged after; the host's file unchanged at the title, written after an option change.
5. No save anywhere: both boots reach the title with no save message (mode 31); the host's console then has
   VFIGHTER_ON.
6. Pause from either pad.
7. Real Saturn and the MiSTer: FLD_KNL with a 5-sector, 197-record root (VF/ at fid 4) boots the game.

## Two consoles on the rig (rig/twocon.py, two Beetle consoles, the plain harness disc; not the online layout)

The same scripted match (to a fight at run 174), 1,500 runs and 375 state checks a session, ten sessions: slow frames
on one console (two seeds), a slower CD, a smaller CPU cache and a clock offset, each on seat 0 and on seat 1.
Before vf2_rand: 10 of 10 sessions split (first failed check at run 180 to 952). With no timing difference between
the consoles: 0 splits in 7,006 runs. Read watch on 0x060FFF34 over those 7,006 runs: the slave SH-2 has one caller of
slRandom (return address 0x0602E14E, 44,599 loads), the master 26. One match, two characters, one stage.
With vf2_rand: 0 of 10 split, 3,750 checks, 15,016 runs compared (13,313 in the fight), slRandom's state and the
slave's own equal on both consoles at each (seven sessions show one 3-field step read mid-step on one console: the two
readings are 10 draws apart on one sequence and equal again a run later). Watches in a session with slow frames:
loads of 0x060FFF34 by the slave SH-2 0 of 6,194; stores to its own state 3,144, all by the slave SH-2.
Through a K.O. (slow frames on one console, a shot every 200 runs): arcade, Pai against the CPU's Lau, 2,600 runs,
K.O. near run 1400, the replay, round 2 to its end; and versus (seat 2 joins at run 400), Pai against Shun on his
stage, 3,200 runs, K.O. near run 2900, to SET 2's start. Before vf2_rand 3 of 3 sessions split, each in the first
round (first failed check at run 468, 624, 708; 1,500 of 2,100 checks failed). With it 0 of 5, 3,550 checks.
A fourth match, Jeffry against Shun in versus (3,400 runs, K.O., replay, the next round), did not split without
vf2_rand, though the slave draws there too: 4,008 of 5,543 loads of 0x060FFF34 over 500 runs, the master 1,535
(about 3 a run, against 12 with Pai and Lau). With vf2_rand: 0 of 850 checks. So a session with no split does not
show there is no race; the read watch by CPU does. Characters so far: Pai, Jeffry, Lau, Shun; two stages.
The rig hook is the harness build over rig/twocon.py's tree; vf2_rand's 72 bytes are the release build's. Not run:
the online layout, a MiSTer, a real Saturn (where the two SH-2s' real timing and caches decide).

## A+B+C+Start during a load (Beetle rig, 2026-12-22)

As Fighting Vipers: the step runs once a main-loop pass, a load makes none (29 to 364 fields with no step; a step
every 17 fields at most in play), SGL's record stays live and the vblank list runs every field. `hook_vbl` takes the
play-time callback's place in that list (its two registrations, the pool words 0x0600457C and 0x06029C34: no other
on the disc, 176 of 178 files scanned; one call a field measured) and gives lsnet's `ls_leave_field` this console's
real record; the step calls `ls_leave_step` (LS_LEAVE_QUIET 20). No SMPC or UART access before the leave.

- Before: a 60-field press 30 fields into the 364-field load: not left.
- After: 60 fields (30 in) and 30 fields (120 in): the guard 3 fields after the press began; a press from the load's
  third field: 21 fields after; on the guest's seat, a 30-field press with a step right after it began: 22. In play
  (run 400) as before: run 402. The release build on the UART core with the launcher's real stub and guard (30
  fields, 60 in): 3 fields, the stub whole.
- 2,000 runs against the hook before, the same pads: 0 bad pads of 1,998, 3,022 fields against 3,023, and the random
  state's sample (0x060FFF34), the countdown and the mode equal at every run. (Before the slave's own random state,
  the sample differed from run 520 on: the callback's place moved, and the state followed each console's timing.)
  On time against 563 stalled fields: this hook and the one before equal in the random sample at 1,972 of 1,972
  runs, one countdown sample apart (run 323).
- A wait on the other console runs no step either: after the 20 fields it counts as quiet and the field's watch
  leaves there too (read from the code; the rig has no partner that goes quiet).
- A backup RAM call is never cut short. In a session the game's table is always bup_fake (with no shared save
  ls_bup passes each call on), and lssave.h's ls_save_real holds the field's leave off around ls_bup's BIOS calls
  (LS_LEAVE_HOLD); GetDate alone goes straight to the BIOS (vf2_bup), outside it. 4 bytes. The boot's write of the
  11,432-byte file: 12,672 stores to backup RAM over two rig fields (12,569 and 103; internal memory, the rig has no
  cartridge). The BIOS's library (8 KB at 0x060C2000) has no instruction that touches SR; the game's own calls
  around a write (0x060572D4 with 12 before, 11 after) are SGL's SMPC request, by its numbering the reset button
  off and on. So nothing found masks the vblank in a write; a vblank inside one was not caught in the act.
  A forced long write with no shared save (rig --bup-slow 600:80: 80 spins in the held call, then the BIOS's write
  of the image; test_hook.py's test, its checks made by hand on this run) with A+B+C+Start held from 9 fields in:
  the call over by its 59th field, the guard entered one field later (the step's watch or the field's: not told
  apart), the file in backup RAM the image whole. With the hold taken out: the guard 12 fields after the press
  began, inside the call, nothing written. The host's write-back with a shared save staged: host tests only.
- Room: code 4,168 of 4,536 bytes (368 free).

## Open

- A host's save staged (Beetle, this hook and AO's alike): the boot reads the save into its image twice (0x06004522
  and 0x0600460C, both through 0x06037194); vf2save.h drops the data at the first good Read, so the second answers
  5, and the game shows "The Virtua Fighter 2 game data could not be read correctly. New data will be created." and
  waits for Start (the result word 0x0609F888: 0 at field 1045, 5 at field 1050; never armed). Not fixed here.
- vf2_rand is checked on one match (Akira and Lion, one stage). Other slave callers of slRandom would also take the
  slave's state, by the entry patch; the one move whose script draws (0x283) was not run.
- Other state both SH-2s use, read and not run: none that differs per console was found. 0x06025244 (the move a guard gives,
  0x060268C8) is written in both fighters' steps, but only by one who guards (states 10, 11, 14) against one who attacks
  (his +0x638, set from +0x124 bit 0x100, which no guard move has), so never by both in a step; the master's own use, for hits,
  comes after both. 0x0600DCEA (script op 12) writes the other fighter's flags: no script has op 12. The spheres of both
  fighters and the walls are the master's.
- The hit test (read, tested on the host's SH-2 with the disc's own code, not run on a console). The first pass (0x06026B0C)
  gives rows 10-0 of 0x060E00F8 to the slave and retail waits for nothing before the master reads them: in the second pass
  (0x06026BBC) from row 9 on, or, with a fighter in state bit 0x40000, at once in 0x06025660. The work between the two makes
  a late slave unlikely, not impossible. mkvf2.py's EDITS, on the disc's file and so offline too, make the first pass end when
  the slave's list is empty (0x060046F0). In the second pass both SH-2s or hits into 0x260E00A0 (read 0x06026E44, written
  0x06026E4E) with no lock; after the wait at 0x06026BDE the master sets every bit again (0x06004718).
- Both fighters' steps run at once (0x06008260: the master player 1's, the slave player 2's; waited for only at the end,
  0x060081F2), and retail reads the other as he is at that moment. That split on the rig with nothing but an uneven line: his frame
  number +0x12E at 0x06008D20 (crouching while he attacks), and his head +0x190 at 0x060117F6 (the pose turns the head to him,
  through the pointer at +0xFD8; the hit spheres move with it). mkvf2.py's APART copies both fighters just before the steps, and
  each step gets the other's copy, as r13 and as that pointer, so every read is of one moment. Not the
  whole of both (544 lines of 16 bytes) but 88 lines, +0 to +0x19F and +0x620 to +0x73F, which hold every offset found: 0 to 0x1A, 0x11C to 0x135, 0x178 to
  0x198, 0x620 to 0x638, 0x6EC to 0x731. Player 2 sees player 1's frame number already counted, as on a retail disc: the
  formulas add the other's player number to it (0x06008D2C).
  The only write to the other, script op 12 (0x0600DCEA), stands in no script; it would now change the copy only.
- A round's first step (0x06007D54): the game's work on both fighters (0x060083E0) did not wait for the slave's set-up of player 2
  (0x06007E2C). It does now (0x26068A80).
- Replays (0x06024434) give each SH-2 a fighter too (0x06024524), and his pose turned to the other's head as it was at that moment: on the
  rig heads and look targets (+0xCE, +0x75E) differed for a step in replays. It did not reach play: with a head put elsewhere in
  the last steps of a simulated replay all was equal again within five steps, 380 before the next round. Now it turns to where the
  head was a step ago (REPLAY). The other replay code (0x0602BA4E, its slave half 0x0602BAD0) is left as it was: picture only.
- The copies, their routines and that word lie in the upper half of the heap of the text windows (0x06066B04-0x06068B03, a developers' menu,
  handed out from below at 0x06006894; its top 0x06066AFC was still at the start in the rig's dumps of fights).
- The start-up resets that heap (0x06006878) by its two pointers only and fills nothing, unlike Megamix'. By reading, no fill, copy, DMA
  or load with a known address goes there, in any mode; a new session boots the disc again.
- Checked with two host SH-2s, caches and all, running the fight's own tasks from the rig's memory dumps, with made-up pads and
  either processor held up at random by up to 6,000 cycles: 100 fights of 400 steps equal, throws among them; without the edits
  9 of 12 part. No instruction of either step touched the other fighter himself. Against the retail step from the same state (0 to
  300 cycles late, either side also by 1,500): the same result in 2,790 of 2,800 steps, in the other ten a change the
  other made in that very step is seen one step later (where it was traced). About 3,000 cycles a step, 0.6% of a field (estimated, that model). Not on a console.
- Nothing waits for the end of a CD track: its status (0x06031BDC) is asked only in the options (0x0603855A), for the blinking of
  the music's name. The movie (state 26) runs inside one step, so a session sends nothing while it plays.
- Arcade mode in a session: game over goes to state 6 then the title, not the movie; the ending sequence after a
  clear is untraced.
