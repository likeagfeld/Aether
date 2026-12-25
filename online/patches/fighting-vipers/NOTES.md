# Fighting Vipers (USA): two-player versus online, with the host's online save

Disc: Fighting Vipers (USA) MK-81041 V2.000 (19961011), NAS `roms/sega/saturn/1_FIGHTING/Fighting Vipers/` (Redump
"(6S)", Track 01 md5 34aa336b0a11b0b29c54ef4e9573c814, 16 CD-DA tracks); AAFV.BIN (the first-read file, 575324 bytes
at 0x06004000) md5 748be22aa0b78ca23ef05ff3da6a93da. Display name "Fighting Vipers (Aether)", disc SBFV, title FIGHTING
VIPERS, match id 0C542E8C. Not in Aether's feed (mkaether.py) yet.

Verdict: feasible, built, not yet run. Everything below is from the disassembly and host tests; no bench run.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh && FV_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_hook    # rig/lsharness.py fv
FV_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_mkfv          # host; prove_fail.py likewise
/usr/bin/python3 -I mkfv.py "SRC.cue" OUT --name SBFV --lib DIR       # the online layout + hook, untouched audio
/usr/bin/python3 -I ../../mkdisc.py OUT/SBFV.cue SB --dial '#199#' --wait '#099#' --mailbox 06003FFC \
    --save FVIPER_ON:002FC000:C10 --zero-unread --game-id 0C542E8C
```

mkonline.py SBFV does the last two. mkfv.py --plain boots the stock IP with the hook in its tail (no modem; the hook
plays as the stock game), for single-console probes. Rooms give FIGHTING VIPERS two lockstep seats, 2-byte pads,
delay 6, and its title waits for START (helper TITLE_START).

## The disc

mkfm.py's layout. The stock root (180 files, 5 sectors) becomes FV/; the new root (6 sectors) lists `0` (LOADER.BIN,
which the BIOS boots), then FLD_KNL.BIN, FV/, FVINFO/, FVIP.BIN, XBAND/, XBMAP.BIN, then the 180 game files again.
The game's GFS (the same code as Megamix's) reads the root: IP+0xCC, which a boot directory would set to 1, is the
title's space; its GFS_Init table holds 256 records (0x06029AD6, table 0x060926F0), 187 used. The library's entries come
first so FV/ is fid 4 for FLD_KNL (in Megamix the order was the other way, for its 12-record GFS table). The game opens
every file by name (tables at 0x06085CAC on, loader 0x06029B44). Nothing on the stock Track 01 lies outside a file
extent (600 sectors of gaps, all zero), so mkdisc.py --zero-unread only clears the library's unread data.

## The hook (FVIP.BIN tail 0x06002E40-0x06003B44, 3332 of 4536 bytes; bss 0x06002270-0x06002334; mailbox 0x06003FF8)

- Boot (the IP's jmp literal 0xE28 -> hook_boot): zeroes S and G, takes START's seed and the session seed from the
  mailbox, zeroes 0x0609D7E4-0x060FFC00 (the game clears only its bss 0x06090760-0x0609D7E4 and 0x060FFC00-), copies
  the staged save from 0x002FC000 to 0x0609E000, zeroes low RAM, and in a session sets the play-time vblank callback
  (0x0603109C) to rts so the save's play time is equal on every console from the first field. Enters 0x06004000.
- Lockstep starts at the title's init (state table entry 1, 0x0605F3B0 -> 0x06028D08). There the hook sets slRandom's
  state (0x060FFF3C, gbr+828, the only RNG: 60 call sites) to the session seed and patches: the title countdown to the
  attract movie (0x06029112 bf -> bra), the soft reset (ABC+Start, 0x060228F0: bra to its "no reset" return 0x06022970),
  slSynch's call to slRandom (0x06057C38: the loader 0x06029B44 calls slSynch until a read completes; hook_pad draws
  once per run instead) and the play-time callback. A dropped call puts them back.
- One run per main-loop pass (0x0602262E): in place of its pad update 0x0602BA24 (literal 0x060226B8) the hook sends
  this console's port-1 pad, waits for the run's bundle and writes both ports into fake SGL records, then calls the
  game's own update. The records: port 1 at 0x06002100, port 2 at 0x06002268 (+0x168); only bytes 0-5 of each are read
  (id, size, data, push; active low). In a session the game's eight literals of SGL's record pointer 0x06058C18 point at
  `fake_per` instead: the pad update 0x0602BA70, the edgeless copy 0x0602BAD8, state 16's raw read 0x0603A138, the two
  "any button" reads 0x0603E054 and 0x0603ECDC, the port-2 counter 0x06042EF4, and SELEPROG.BIN's cursor reads
  0x05C79C24 and 0x05C79DC8. So every reader, raw or not, sees the bundle.
- SGL's vblank count (gbr+34, 0x060FFC22) is read through 19 literal pools: 14 in AAFV.BIN (blink and pacing, and
  0x0602EC4E, which draws slRandom only on runs where the count's low 6 bits are 0) and 5 in SELEPROG.BIN (character
  select). In a session all 19 point at the hook's count, advanced by SGL's fields per frame (gbr+18) once per run.
  Three reads go through gbr itself (0x0602684C, 0x06026944, 0x060269E6): each picks which of two sprites a blink draws
  (0x0602985C / 0x0602988C), nothing else, so they stay.
- SELEPROG.BIN (character select, states 9/10) runs from VDP1 VRAM 0x05C78000; the boot loads it once (0x06022A3A) and
  nothing reloads it, so the title's init patches it with AAFV.BIN.
- VDP1's end-of-frame status: as Megamix. The vblank callback (0x06037A3C) stores EDSR through literal 0x06037A4C; the
  fight camera calls the getter (from the literals at 0x06007AA4 and 0x060190EC), which reads it through 0x06037A58. In
  a session the store goes to the hook, each console sends "not finished" in pad bit 0, and the getter reads "finished"
  only when no seat's pad has it.
- Not needed here (Megamix had them): port types and presence (no such functions: the pad update reads the records
  directly), CD read retries (the loader retries every error itself; -23, an open tray, still leaves via 0x0602B71C).
- Pause: Start on either pad pauses (0x060226D6, from the pad block's edges), so it pauses both consoles alike.
- Built with -mhitachi: functions that multiply save MACL. The entries run from the main loop, the save module and the
  state table; no hook code runs in an interrupt.

## The slave SH-2 (read from the disc's code; not run)

The engine is Megamix' (patches/megamix/NOTES.md has the job list's rules). In a fight the slave does:

| Posted at | Job | Shares with the step |
|---|---|---|
| 0x0600C7DE | 0x0600C80E: player 2's step, beside player 1's | slRandom: its own state now. Waited for |
| 0x06004C32 | 0x06004B34: player 2's hit spheres | no wait: the master does them now (0x06004C26) |
| 0x060087EC | 0x0600880C: half the rows of the hit test's first pass, 0x060E0128 on | no wait: each SH-2 now goes on with its own rows |
| 0x060088DE | 0x060089D0: half of the second pass | rows, depths: waited for at 0x060088E8. Hits by column (0x060E00D0): both write them; the master makes them whole after the wait (0x060040F0) |
| 0x06021926 | 0x06021964: player 2's walls; a wall K.O. on stages 0-6 draws slRandom | no wait: the master does them now (0x0602191A) |
| 0x060167DC, 0x06016E74 | 0x06016904: player 2 in a replay | slRandom: its own state now. Waited for |
| 0x060277BA, 0x060184E6, 0x06017C02, 0x060181B4 | hair, effects, drawing player 2, scenery | nothing the step reads |

- mkfv.py's EDITS change AAFV.BIN itself: no hook bytes. slRandom's part is common/fightcode.py; the slave's state is G.seed, set at
  boot from START on every console. It is not in the state check.
- In a fight only one move draws on the slave: 0xDE, which goes to 0xDF one time in seven at the start of every loop (765 of the 767
  scripts at 0x0606D304 read). It is Honey's standing stance (0x0605DF48, fighter 6). So two Honeys standing still draw on both SH-2s
  in the same step, and a fight without her as player 2 shows no slave read of 0x060FFF3C.
- Caches: player 2's step empties the slave's first (0x0600C814), in place of a wait on 0x060E0017, which is always 0 by then; the
  halves of the hit tests do too (0x06008818, 0x060089DC), and so does slSynch's own job at the end of each step (0x0605B74E).
  The master empties its own at 0x06004C2C, before it reads player 2.
- Both fighters' steps are waited for only at their end (0x0600C7E8). Retail reads some of the other as he is at that moment: his head
  +0xF4 at 0x06013B9A (the pose turns to it, through the pointer at +0x60), +0xDC at 0x0600CF38, his position at 0x0600F374. mkfv.py's
  STEPS (common/apart.py, as Megamix' notes tell it): both are copied just before the steps and each step gets the other's copy. 23
  lines of 16 bytes each: +0 to +0xFF, +0x560, +0x1DB0 to +0x1E0F. No frame number is read live here, so none is counted ahead.
  Written into the other: the position in throws (0x0600F378/7E) stays in the copy, as in Megamix, where his own step
  overwrites it on a retail disc too; here no simulated throw came to that write, so that is by analogy; the speed set to 0 (0x0600F6BA/BC) is carried over.
- The copies and their routines lie in the heap of the developers' menu windows (0x0606A61C-0x0606C61B; its task ends at once while
  0x0606C62C is 0, as in every dump), all but its first 0xF0 bytes.
- The start-up resets that heap (0x0600C260) by its two pointers only and fills nothing, unlike Megamix'. By reading, no fill, copy, DMA or
  load with a known address goes there, in any mode; a new session boots the disc again.
- Checked as Megamix: 48 fights of 400 steps equal at any lateness, the same result as the retail step from the same state in all of
  1,200. About 1,700 cycles a step, 0.4% of a field (that model). The retail steps did not part in 12 fights either.
- Replays (0x060167BC, 0x06016E50) as in Megamix: the pose turns to where the other's head was a step ago. Before that both halves read and
  wrote it at once (0x06013B9A, 0x06013BCA); 30 simulated replays at random lateness were equal even so.
- Left alone: 0x06013454 reads both fighters' +0x74C by their addresses, for a voice; both SH-2s add to the sound queue 0x060E0018, whose
  order can differ. A list of picture work,
  0x06068EE8, is filled by both SH-2s with no lock: an entry can be lost.
- Nothing waits for the end of a CD track, for the drive outside a load, or for a voice; the answers of the loading queue 0x0602AC74
  are ignored.

## The online save (notes/design.md, Online saves)

The game keeps three kinds of file: FVIPER_MAST (comment "FV data", 0xC10 bytes from 0x00200000: options, records,
unlocks), FVIPER_SB<n> and FVIPER_RP<n> (replays, from 0x00200C10 and 0x002F0200), and FV__VWM__GZ (0x4000 bytes from
0x060BC000). BACKUP.BIN (7976 bytes) is loaded to 0x00200000 at boot (0x0602B68C) before any read: its first 0xC10
bytes are the fresh save, the rest is the backup menu's code (states 29/30).

- Its own save: mkfv.py renames the master's name string (0x0603049C) to FVIPER_ON, so the disc never reads or writes
  FVIPER_MAST. The replay names are built from their own strings and keep them.
- Unlocked from the start, in BACKUP.BIN (no hook bytes): +0x80, the fighters' mask (a bit per fighter; select reads
  it & 0x5FF, & 0x85FF in mode 3), 00FF -> 87FF: the four bits the game itself sets: bit 8 Mahler and bit 15 B.M. (an
  arcade clear, B.M. at difficulty +0xB2 == 4, 0x0601DB5E), bit 10 Kumachan (+0x48 >= 50, 0x0601D300), bit 9
  (0x0601D2E4, when 0x060E0027 == 3 and 0x060E0011 == 0x060E0001; what it shows is not known). +0x48 (a count; Kumachan
  at 50, Options entry +0x14E only above 199) 0 -> 200; +0xAF0 (a count, Options entries +0xB9/+0xBA only above 299)
  0 -> 300. The Options entries' names are not known. Aether's CHEATS.PAK (MK-81041: 22 codes) has no unlock code.
- The host's save in a session: the switchboard stages it at 0x002FC000 (where Winter Heat's lives through the same
  boot), hook_boot moves it to 0x0609E000-0x0609EC3C (above the game's bss, below its first buffer 0x060A4000; no
  literal in AAFV.BIN, SELEPROG.BIN or BACKUP.BIN points into 0x0609D7E4-0x060A4000).
- The backup RAM calls: the game calls the BIOS's table directly (*0x06000354, 12 literals, ops 1-10). Those literals
  point at hook_bup_tbl, and BUP_Init's literal (0x06030570) at a wrapper that sets it: the BIOS's table, or in a
  session bup_fake, whose entries reach patches/common/lssave.h's ls_bup through fvsave.h. In a session only FVIPER_ON
  exists: a write of any other file (a replay) answers "full" on every console, GetDate stays the BIOS's.
  After a lost call the shared save lasts to the reset, so a guest's
  saves still answer 0 ("saved") and are kept nowhere; the host's reach its own file.
  Replays are still refused as "full" then, until the reset.
- With no file at boot the game writes the fresh image and shows a message screen (mode 31) before the title: each
  console's own, before lockstep.

## Game facts (stock disc)

- Main loop 0x0602262E: CD status 0x0602B7AC, pad update 0x0602BA24, the state's run function (table 0x0605F3A0, 16
  bytes per state: run, draw, flags at +8; mode 0x06090760) after the soft-reset check 0x060228DA and pause 0x060226D6,
  then 0x06004556 and slSynch 0x06057C32. 0x060E0060 counts down each pass unless paused (bit 5 of 0x060E0058).
- States: 0 boot (0x060229A8), 1/2 title (init sets mode 2 and the countdown 0x280; at 0 it goes to 25, the attract,
  or 3), 9/10 character select (SELEPROG), 19/20 Options, 29/30 the backup menu (BACKUP.BIN), 31/32 the save message.
- Pads: SGL record pointer 0x06058C18 (port 2 at +0x168); game block 0x060943A0, 0x18 per player: type, id, cur, edge,
  prev (active high). Soft reset: either cur == 0x0F00 with a START edge.
- vblank callbacks (list 0x06068EA8, run by 0x0600765C): 0x0600B73E (line-table DMA, counts 0x0606C620, which nothing
  reads) and 0x0603109C (play time in the save image, 0x00200040-0x00200054).
- The boot (0x06022B94) copies the save's play-time words and sets gbr+820 from it, then draws slRandom (+0x58 & 31) + 1
  times: before lockstep, from the save every console shares.
- Overlays with code: SELEPROG.BIN (VDP1 VRAM) and BACKUP.BIN (0x00200000). GAMEBOX, PLAYBACK, TRAINING, TEAM, NAMEENT
  and ADVRANK (low RAM) hold no address of the main program.

## Bench checklist (not run)

1. `HARNESS=1 ./build.sh`, then test_hook.py on the Mac rig (FV_CUE): fast, slow and jittered lines, the shared save,
   no save, offline.
2. Single console, plain disc: boot to the title, START, VS, character select (the cursor moves: SELEPROG's raw reads),
   a fight; Mahler, Kumachan and B.M. at select; Options shows the two count-gated entries.
3. Mac + MiSTer session, delay 6: 0 desyncs over a long VS run with K.O.s, replays and a CPU fight; equal bundle
   digests; both screens held at one run.
4. The session save: peek 0x0609E000 (SAV1) after several fights and a stage load on both consoles; the host's
   FVIPER_ON reaches the guest (fighters' mask), the guest's backup RAM unchanged after, the host's written.
5. No save anywhere: both boots show the save message (mode 31) and reach the title; the host's console then has
   FVIPER_ON.
6. Pause from either pad; a replay save attempt answers "full" alike on both.
7. Real Saturn and the MiSTer: FLD_KNL with a 6-sector root (FV/ at fid 4) boots the game.

## A+B+C+Start during a load (Beetle rig, 2026-12-22)

The step runs once a main-loop pass, and a load makes no pass: 56 to 355 fields with no step (84, 72, 56, 355, 80, 56,
330 in the first 3,000 runs), so a press wholly inside one was never seen. SGL's record stays live there and the
game's vblank list runs every field. `hook_vbl` takes the play-time callback's place in that list (the boot's literal
0x06022B90, the callback's only name on the disc: 176 of 178 files scanned) and gives lsnet's `ls_leave_field` this
console's real record; the step calls `ls_leave_step` (LS_LEAVE_QUIET 20: after 20 fields with no step the fields
count, two held in a row). It touches no SMPC or UART register before the leave.

- Before: a 60-field press 30 fields into the 355-field load, and a 30-field press from its first field: not left.
- After: the same 60-field press leaves 3 fields after it began; presses of 30, 22 and 21 fields from the load's
  first field leave 19 fields after they began (the 20 quiet fields, then two); the 56-field load the same. In play
  (run 300) and at the title (run 60) the leave comes at the run it did before (302, 62). On the guest's seat a
  30-field press 30 fields into a load: 3 fields. The release build on the UART core with the launcher's real stub
  and guard, the same press: 3 fields, the stub whole.
- 3,000 runs with the same pads, this hook against the one before: the random state 0x060FFF3C, the countdown, the
  mode and both pad blocks equal at every run but one sample taken a field early (the next 616 equal); 0 bad pads of
  2,998, 0 stalls, the same number of fields.
- hook_vbl costs 8 instructions a field out of a session and about 35 in one (19 of its own and the record's read).
- A wait on the other console runs no step either: after the 20 fields it counts as quiet and the field's watch
  leaves there too (read from the code; the rig has no partner that goes quiet).
- A backup RAM call is never cut short. In a session the game's table is always bup_fake (with no shared save
  ls_bup passes each call on), and lssave.h's ls_save_real holds the field's leave off around ls_bup's BIOS calls
  (LS_LEAVE_HOLD): a press during one leaves once it is over (host tests; no rig run here). 4 bytes. The boot's two writes of the 3,088-byte file:
  3,456 and 3,460 stores to backup RAM, each inside one rig field (internal memory; the rig has no cartridge).
- Not run: a real console (the record's timing in a load, the guard's return from inside a CD read).

## Open

- Bit 9 of the fighters' mask and the two count-gated Options entries: what they show is not known.
- The gallery flags (+0x100-0x14D, posters) are left as the disc has them.
- 0x0609D7E4-0x060A4000 is unreferenced by address in the code; a buffer computed past its own end would reach it.
  Bench item 4 checks.
- The fake records rely on nothing reading bytes 6-0x167 of the record array through those literals (no reader does).
- Play time freezes from boot in a session, so it never advances in an online game.
