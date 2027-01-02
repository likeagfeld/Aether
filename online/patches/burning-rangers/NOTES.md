# Burning Rangers (USA): two Saturns, co-op online, each console's camera on its own player

LOCAL ONLY (user, 2026-12-16): nothing here is pushed until the user says.

## Credits

- **Bo Bayles** (Rings of Saturn): the restored co-op patch this port is built on (segaxtreme resource 326; writeup
  32bits.substack.com/p/burning-rangers-co-op-mod), the smooth camera fix (32bits.substack.com/p/nights-camera-action;
  privateye tested it) and the Burning Rangers hacking guide with its memory map (bbayles.com/index/burning-rangers/
  br-hacking-guide). Bo approved use of his work on 2026-12-16. His co-op writeup thanks Double Dime and Retrospectors
  for testing.
- The Jan 3, 1998 prototype (Hidden Palace) is reference only: read for the original two-player/VS code, never a
  player input and nothing from it ships.

## Source disc

Burning Rangers (USA), MK-81803 V1.001 (19980506), 1 data track + 1 CD-DA track.

- Card copy: `G:\SATIATOR BACKUP\Burning Rangers (USA)\Burning Rangers (USA).cue` (read-only), one merged .bin of
  375,388,608 B. Split with `mkdisc.split_cue` into Track 1 (373,121,280 B) + Track 2 (2,267,328 B); sum 375,388,608 B.
- **The card copy is region-freed, not vanilla** (measured this session): its Track 1 md5 is
  bc2442b3f9a4ca693e94aa7ce1bba176, not the DAT's. Root cause: every one of the track's 158,640 sectors has a good sync
  and header; only sectors 0 and 1 fail EDC. Their user data has the IP's area code (0x40) blanked to spaces and the
  USA area block's text (0xE08-0xE16, "USA and CANADA") blanked, with EDC/ECC left as they were. 14 bytes differ in
  all; nothing past sector 1.
- **Vanilla Track 1 reconstructed** by writing back area code `U` at 0x40 and Sega's USA block
  `A00E0009 "For USA and CANADA."` at 0xE00 (the text mk3dd.py's AREAS carries), then regenerating sectors 0-1 with
  `omsat.mode1.mode1_sector`. The result matches the libretro Redump DAT
  (`build/thirdparty/libretro-saturn-redump.dat`, "Burning Rangers (USA)") on all four fields (measured this session):
  size 373,121,280, CRC 221D4E21, md5 5342ca09437538bcbabf224df5a856d4, sha1
  47890d8237c0c0f02f8944b0e4cc1fc055b9c3db. All work below reads this vanilla track.
- Track 2 (CD-DA): md5 60f322c80faa1a2303a0e7e66fbf6119, CRC 8CB8B559. Not verified: that DAT lists Track 1 only for
  this game (0 of 1 audio tracks have a reference there).
- Consequence for players (open): a Satiator user whose image was region-freed the same way does not hold the vanilla
  Track 01 the feed's BPS starts from.
- **From Task 3 on, the only source is the user's clean copy** (user, 2026-12-16): `scratchpad\br\usa\Burning Rangers
  (USA).cue` (split Track 1 + Track 2). Its Track 1 md5 is 5342ca09437538bcbabf224df5a856d4, the Redump DAT's
  (measured this session); the reconstructed region-freed copy above is no longer used. test_br.py's stock-word test
  (every word of Bo's table and of the hook's tables against that Track 1's 0.BIN) was re-run against it: green.

## The program (Task 1 map)

Provenance for this whole section, unless a line says otherwise: **static, measured this session** (Ghidra 12 headless
over the vanilla track's files, plus byte scans of every program image). Nothing here has run in an emulator or on a
Saturn yet. "0.BIN" is the first read; "overlay" means a PRS-compressed program loaded at 0x06078000.

- **Images.** IP.BIN (IP size 0x1800, first read 0x06004000). 0.BIN 429,216 B, md5 7f7021fb11e0d5e6a7cc13f1f7101f07,
  at 0x06004000-0x0606CC9F; entry 0x06004000. Ghidra found 1,722 functions inside 0.BIN (entry, SH-2 prologues
  reached from pool literals, and the scene table's 10 stubs).
- **No stock SGL or SBL.** The Saturn FLIRT signatures (D:\ghidra\saturn_sigs: SGL 2.0a, 2.1, 3.00, 3.02j; SBL 6.0,
  6.01) name 1 function in 0.BIN (`_SYSUB_SetStackptr` at 0x060603A4). Positive control: the same scripts name 71-80
  SGL functions in Blast Chamber's 1STPROG.BIN. The game has its own SMPC parser, frame pacing and a GFS-like CD
  library.
- **Overlays are PRS** (Sonic Team's LZ77; decompressor 0x060061E8, reading through 0x06002000). A Python PRS
  decompressor consumed exactly every byte of all 15 program overlays and all 24 round data/model files tried.
  Unpacked sizes: MOV 41,392 (to 0x060821AF), PRGTTL 29,308, MAIL 84,903 (to 0x0608CBA6), BSHIP 67,460, PRGSTF
  14,852, PRG11-43 6,130-31,728, PRGTR 19,636. Loader: 0x06005C70(name, dest).
- **GBR = 0x060FFC00** for the whole game (entry 0x0600401C). The hacking guide's offsets are GBR offsets: FFC14
  round, FFC15 next round, FFC19/FFC1A characters, FFC1F players (2 = two players, 4 = BGM mode), FFC30/31 the debug
  word (entry stores the word literal at 0x06004166, stock 0x0200; bit 0x0002 = PLAYER-2). FFC00 is the scene index.
- **Scenes**: the entry ends in `for(;;) table[FFC00]()`, table 0x06004208, 34 entries. Scene 7 = the mission frame
  0x0601DF10; 6 = round advance 0x0601C8E8; 0x0A = mission load 0x0604859C; 0x0F/0x10 = MOV.BIN (movies); 0x0E, 0x11,
  0x14, 0x1D = MAIL.BIN; 0x16 = BSHIP.BIN; 0x1C = PRGSTF.BIN; PRGTTL.BIN (title, menus) for 0x00, 0x02, 0x03, 0x09,
  0x0B, 0x0C, 0x12, 0x13, 0x15, 0x1A, 0x1F; 1, 4, 0x20 = 0x06047C7A; 0x1B = 0x060042C8 (to the library exit);
  0x1E = 0x06004294.

### The 10 items

1. **Pad reads.** VBlank-In 0x0600652C runs the pad step 0x06006C26 when the frame countdown 0x060FFC03 is 0
   (0x060065D6); the alternate VBlank-In 0x06006920 runs it when FFC42 == 3 (0x0600696A); MOV.BIN calls it itself
   (literal 0x06078638). The pad step calls the SMPC parser 0x060071CC (reads OREG 0x20100021.. directly), then maps
   the first connected pad to P1 (held GBR+0x64, edge +0x66, analog record 0x060F8442) and the second to P2 (+0x68,
   +0x6A, 0x060F8422). **The input step** is 0x0601E0A8 (mission frame): P1 -> game words GBR+0x5C (held)/+0x5E
   (edge), P2 -> GBR+0x60/+0x62, or the attract demo's stream (0x06081F80-0x06081FFC) when 0x060FEF58 = 0xFF;
   0x0601E09C is the plain copy for six other frame loops. Per player, 0x0602AE00 copies its seat's words into the
   control block (obj[1]+0x0E held, +0x10 edge, +6 type, +7/+8 analog): P1's words, or P2's when ctrl+2 has 0x80
   (0x06029B22 sets 0x80 for the partner). ctrl+0x0C != 0 takes the AI path (0x0602AFCE).
2. **Frame loop and its wait per phase.** Frame wait 0x060068A4: spins until FFC03 < 0, then FFC03 = FFC02. FFC02 is
   written once, at boot (0x0600640C via 0x060043D6(2, 3): FFC02 = 2), so **a game frame is 3 fields: 20 Hz
   nominal** (static; a frame that overruns runs on at once while FFC03 keeps counting down). Wait sites: the mission
   frame (literal 0x0601DF5C), scenes 1/4/0x20 0x06047C7A (0x06047CF4), the round-advance load (0x0601CCE4), the
   "press A" pages 0x06032FC0 (0x06033054, 0x060330A0), 0x06008588 (two waits before a movie, 0x060085FC), 0x06008604
   (0x06008668); PRGTTL (0x060780D0, 0x060781A8, 0x06078F44), BSHIP (0x06078068, 0x06080AB4), PRGSTF (0x06078120).
   MOV, MAIL, PRGTR and the round programs never call it (0 literals in each of the other 11 overlays). The round load
   swaps interrupt sets: 0x060064C8 (alternate, literal 0x0601CAB8) then 0x060064A4 (normal, 0x0601CCE8).
   Unmeasured: the real rate in play (Task 2 measures it in Beetle).
3. **Camera.** Follow: 0x06023BE8 (callers 0x06023A76, 0x06023F78). Its target is `**table[camera byte +3]`, table
   0x06023CAC: slot 0 0x060FB064 (P1), 1 0x060FB0AC, 2 0x060FB0B4, 3 0x060FB0A4, **4 0x060FB068 (P2)**, 5
   0x060FB06C, 6 0x060FB070. It trails the target with a +-4.0 dead zone per axis into GBR+0xC8/0xCC/0xD0 and copies
   the target's yaw into GBR+0xD4. First it calls 0x0601A5BE (per round, table 0x0601A5DC: 0x0601A62C for 19 rounds,
   0x0607ADBC for round 0x0C) with the target's position: a point-in-geometry query on the map grid 0x060CA008 whose
   listing stores only to the stack; the follow ignores its result. Controller: 0x06024A40 (all seven smooth-camera
   words), one caller (0x06024352); it reads P1's object directly (literals 0x06024B58, 0x06024B88, 0x06024BB0,
   0x06024D0C). Rotation on L/R edges (Y held: pitch): 0x06025CCC, positioned from 0x060FB0AC. Approach A would set
   console 2's camera byte +3 to slot 4; whether any of this feeds the simulation is Task 2's probe. 0x060FB064 (P1's
   object) is read at **214 literal sites** in 0.BIN (logic as well as view), 0x060FB068 at 20: the P1 pointer itself
   is not view-only. In two-player mode 0x0602A288 swaps 0x060FB064 to the current player around 0x0602FFFC.
4. **HUD local-player reads.** 0x060218C0: P1's object (0x060FB064 +0x10), P1's stats block 0x060FFE50 (+0x18, the
   count drawn), and when players == 2 also P2's block 0x060FFE80 (stride 0x30); else the team block 0x060FFEB0 (+6,
   +8); then the timer GBR+0x10. Drawn through 0x0601327E. Two-player HUD branches new in retail: 0x06021876
   (0x06021858), 0x06021900 (0x060218C0), 0x06021DAE (0x06021D3E). The P1-only calls in the per-player update
   (0x0602CD9C, 0x0602CE60) are the debug position screens (byte 0x0601E45C), not the HUD.
5. **Navigation voice.** 0x0601D4A4: on P1's edge of Z or X (high byte & 0x05) it takes P1's object (0x060FB064) as the
   origin, routes (0x06049C40) and plays the navigator's line (0x0604BD14) for P1's character. Reads only P1's pad.
6. **RNG.** 0x06024334, state 0x06023720, x = 5x + 0x3537 (32-bit). Called by **VBlank-In every field** (literal
   0x0600657C) and from 0x06023EF8, 0x060240FC, 0x06024168 (4 literal sites in 0.BIN; 0 in the 15 overlays). Its
   state therefore depends on how many fields have passed (load times differ per console): it has to be seeded and
   stepped per game frame in a session.
7. **Field-counter readers.** VBlank-In increments GBR+0x228 and GBR+0x30C (0x06006556-0x06006560). Outside the
   handlers: GBR+0x228 read at 0x0601D686 (divided by 23; a HUD blink through 0x0601327E) and once in PRGTTL; reset at
   0x0601CC16. GBR+0x30C read at 0x0601E1CA (ends the attract demo's playback per character) and 0x06038B5C (BGM mode
   only); reset at 0x0601CD62. GBR+0x22 (VBlank-Out's field byte) read only inside the handlers and once in BSHIP.
   Denominator: the mov.l/mov.b @(disp,GBR) opcodes for these three offsets over 0.BIN and the 15 unpacked overlays.
8. **Movie program and its pad readers.** MOV.BIN (unpacked to 0x06078000-0x060821AF; entries 0x06078008 for scene
   0x0F and 0x06078120 for 0x10). It reads only the game words GBR+0x5C/0x5E, all in 0x060781E8 (held & 0x70 =
   A+B+C; edges Start, A, Up, Down), and polls pads itself through the pad step (0x06078638). It calls the
   disc-change exit at 3 sites (0x06078210, 0x0607892C, 0x06078A24) and never the frame wait.
9. **SYS_EXECDMP exits** (0x0600026C is SYS_EXECDMP's cell, as the repo cites SEGA_SYS.H, e.g. menu/launcher/igr.h).
   0.BIN literal sites: 5 (0x060045BC, 0x06005E28, 0x06006054, 0x06060A7C, 0x06060B8C); 0 in the 15 overlays.
   Wrappers: 0x060044D0 (jmp; bsr from 0x06004514, 0x0600456C, 0x060045FC, 0x06004660, 0x060046A4; literals
   0x06005E18, 0x06006034, 0x060061BC; MOV.BIN 3), 0x060044D8 (jsr; literal 0x0604BCF4). Triggers: CD status bit 0x20
   (disc change: the lid) in the loaders and the stream poller, file-system init failure (0x06004508), stream status
   3 (0x06005F98), the library's own exit paths 0x060609D8 and 0x06060B26, and scene 0x1B (0x060042C8 ->
   0x06060990).
10. **BUP calls.** 0x06000354 is BUP_VECTOR_ADDRESS (per Sega's backup-memory library header (SEGA_BUP.H lines 26-27) and
    117-203). Wrappers: Format 0x06061506 (+0x08), Stat 0x06061530 (+0x0C), Write 0x06061562 (+0x10), Read 0x06061598
    (+0x14), Dir 0x060615F8 (+0x1C), SetDate 0x06061688 (+0x28). Callers: the boot check 0x060076C6 (entry), the
    boot load 0x06007D64 -> 0x06007BF6 (internal memory or cartridge), the save 0x060079CA (0.BIN 0x06048254; PRGTTL
    4 sites, MAIL 1, BSHIP 2, PRGSTF 1), the cartridge check 0x06061380. File "B_RANGERS__" (0x060560EC). No overlay
    calls a BUP wrapper directly (0 of 15).

### Bo's addresses: retail counterparts and stock words

Bo's addresses are USA retail addresses: each lands on an instruction or data word that fits his description in the
vanilla 0.BIN (counterpart = the same address).

| Address | Stock | Bo | What the stock code is |
|---|---|---|---|
| 06004166 | 0200 | 0202 | debug-word literal stored to FFC30 (0x0202 adds PLAYER-2) |
| 06029B54 | E003 | E000 | partner init 0x06029B22: AI control mode 3 into ctrl+0x0C unless players == 2 |
| 0601C8EA..F8 | 880E 8B06 C41F 8804 8B03 E000 C000 000B | 8803 8B01 E000 C015 880E 8B02 E00A C015 | round-advance head (retail only): round 0E in BGM mode ends; Bo: round 03 -> 00, 0E -> 0A |
| 0601D170..82 | 0003 00FC FC00 / 0000 0200 0000 FC00 0000 FD00 (D176 untouched) | 0303 03FC FCFF / FFFF 0202 0200 FCFF FFFF FFFF | character selection table |
| 0603B018 | C41F | E004 | `mov.b @(0x1F,GBR),r0` before `cmp/eq #4`: Mission 1 cutscene's BGM-mode test |
| 0601F998 | C41F | E004 | the same, Mission 2 cutscene |
| 060162E8/EC/F0 | 0B40 02C0 0700 | 0641 02BA 08A0 | Mission 3 door teleport data |
| 0601DE9C | C02D | 0009 | Mission 4 NPC logic |
| 060166FE | 400B | 0009 | Mission 4 NPC logic (a jsr) |
| 0601E5BC | C531 | C530 | P2 teleport: `mov.w @(0x62,GBR)` (P2 edge) -> `@(0x60,GBR)` (P2 held) |
| 06024A4A | C443 | E001 | camera controller 0x06024A40 |
| 06024BC8 | C45C | E002 | P1 held high byte (Y) -> constant |
| 06024BD4 | 6030 | E003 | |
| 06024C82 | C52E | C45C | `mov.w @(0x5C,GBR)` -> `mov.b` (high byte) |
| 06024C84 | C804 | C810 | tst Left -> tst L |
| 06024CB0 | 2000 | 4000 | rotation step data |
| 06024C90 | E000 | C000 | rotation step data |
| 06024C52 | 9001 | E000 | not Bo's (NO_TILT): Up's pitch target `mov.w 0xE000` -> `mov #0` |
| 06024C60 | 9015 | E000 | not Bo's (NO_TILT): Down's pitch target `mov.w 0x2000` -> `mov #0` |

Hacking-guide extras: 0x06028062 holds 0x7000 (the guide's Versus P1-position fix writes 0x6F to its first byte);
0x0601E45D holds 0x00 (debug screen select).

### Controls (the game word, per SMPC Manual Table 3.10 and the parser 0x060071CC)

Bits: 0 Up, 1 Down, 2 Left, 3 Right, 4 B, 5 C, 6 A, 7 Start, 8 Z, 9 Y, 10 X, 11 R, 12 L (13-15 unused). Direct tests
of the game words (mov.w/mov.b at GBR+0x5C..0x63 followed by tst/and: 60 reads in 0.BIN, 46 decoded): A, B, C,
Start, X, Y (held: camera), Z, R and L (camera rotation, 0x06025CCC and 0x06024A40), the D-pad; X or Z edge: the
navigation request (0x0601D4A4); A+B+C+Start: the game's own reset (0x0601E246); Start edge: pause (GBR+0x52). Player
actions go through the control block (0x0602AE00) and are tested by register, so this census does not list them all
(14 of the 60 reads are of that kind; all 31 of the training overlay's are).

**Proposed teleport combo: L+R held together for 30 game frames (1.5 s), with the hook clearing L and R from the
game's words while both are down**, so the camera never sees them. In the code examined L and R are only camera
controls; every button has some use, so the hook's masking is what makes it safe. To be confirmed by a scripted test
on both pad types; the user chooses.

### Prototype (Jan 3, 1998) vs retail, for co-op and VS

Prototype 0.BIN 413,468 B, md5 8b2e046552e7b9cd3385e49016cd4505, at 0x06004000, debug word 0x2200, 1,617 functions,
31 scenes (table 0x060041EC). Matching (instruction words with PC-relative displacements masked, unique hash, at least
6 words): 955 of 1,722 retail functions have an exact prototype counterpart.

- Players byte FFC1F: retail reads it at 24 sites (15 `== 2`, 9 `== 4`), the prototype at 9 (all `== 2`). BGM mode is
  retail only; retail added two-player branches (at least 0x06021876, 0x06021900, 0x06021DAE, 0x06022C20 have no
  prototype counterpart). At Bo's Mission 2 cutscene site the prototype tests `== 2` where retail tests `== 4`.
- The PLAYER-2 debug bit is tested at the same two places in both (retail 0x0601CE5A, 0x0601E5B6; prototype 0x0601C0AC,
  0x0601D3C6), and only the debug menu (retail 0x06009F5C, prototype 0x06008EC0) writes FFC1F/FFC31.
- Versus (round 04): no code compares a round byte with 4 in either build (0 of 178 retail, 0 of 117 prototype reads);
  rounds dispatch through tables. TAISEN1.* (the arena) is in both; the data differ (TAISEN1.LTX 42,212 B retail,
  15,734 B prototype).
- Bo's sites mapped: P2 init 0x06029B54 -> 0x06028564 (16 of 16 words), character table 0x0601D170 -> 0x0601C36C
  (14/16), Mission 2 cutscene 0x0601F998 -> 0x0601E9AC and Mission 3 door 0x060162E8 -> 0x060155D0 (whole function
  matched), teleport 0x0601E5BC -> 0x0601D3CC (15/16), camera 0x06024A4A/0x06024BD4/0x06024CB0 ->
  0x06024276/0x060243E6/0x06024480 (12-16/16). No confident counterpart: the round-advance head 0x0601C8EA (retail
  only), the Mission 1 cutscene 0x0603B018 (8/16), Mission 4 0x0601DE9C (5/16).

## Code space (static ledger: rule M1 only)

Placement is not proven by this: M2-M9 (runtime ledger on the unpatched game, canary, coverage) are still to do.
Denominators: Ghidra-typed pool pointers of 0.BIN's 1,722 functions, aligned literals of 0.BIN and the 15 unpacked
overlays (16 images), unpacked extents of 14 round code files and 24 round data/model files.

| Span | Owner / status |
|---|---|
| 0x06000000-0x06001FFF | BIOS work and the master stack (SP 0x06002000 at entry); never placed into |
| 0x06002000-0x06003FFF | **not free**: every file load reads 0x2000-byte chunks into 0x06002000 (0x06005EEE) and decompresses from there (0x060061E8). Usable only for code that runs before the first load |
| 0x06004000-0x0606CC9F | 0.BIN |
| 0x0606CCA0-0x0606D3FF | **candidate, 1,888 B**: 0 pointers into it over the 16 images. 0.BIN's last sector has 864 B of slack, which loads into its start |
| 0x0606D400-0x06077FFF | the two character models (table 0x0603146C; unpacked BR01-06MDL 21,256-21,952 B; slot tails 64 B) |
| 0x06078000-0x0608CBA6 | overlays (largest MAIL); round programs up to 0x0607FBEF |
| 0x06080000-0x06081FFF | the attract demo's stream (inside the overlay window for MOV, MAIL and BSHIP) |
| 0x06082000-0x060A766F | per-round code (R21.BIN .. RD3.BIN; largest 153,200 B) |
| 0x060A7670-0x060ABFFF | claimed (13 typed pointers: the 0x060AA000/0x060AB000 buffers, round tables; PRG41/PRG43 data) |
| 0x060AC000-0x060CBFFF | round object data, the map grid 0x060CA008, the save buffer 0x060AD000, tables 0x060BC000 |
| 0x060DC000-0x060FFFFF | cleared at boot (0x9000 longs): the game's work area, GBR block 0x060FFC00 |
| holes in 0x060D0000-0x060FFFFF | pointer-free spans of 4-48 KB (largest 0x060E2400-0x060EDFFF), each above a live base (0x060E2000 used by VBlank-In and the video init; 0x060EE970/0x060EEFC0 save buffers; 0x060F2800/0x060F3000 render tables): not free until a runtime ledger bounds those buffers |
| 0x00200000-0x002FFFFF | round data from 0x00200000 (up to 418,044 B unpacked), models from 0x002D0000/0x002D4000 (up to 192,912 B, to 0x002FF190), pointers on most 4 KB pages: no free span found |

**First size estimate**: Blast Chamber's hook fills about 4.2 KB (the IP tail 0x06003480-0x06003FF8 plus 1,312 B of
.text2, about 50 B free in each, per blast-chamber/NOTES.md). This port adds Bo's table (37 words with stock
checks), two cameras' view writes, the team rules, the teleport, the partner arrow, the movie sync and Lite: estimate
7 KB. **Target: 11 KB or more** (4 KB headroom).

**Proposal**: no statically free span reaches 11 KB, and the IP area is the game's CD buffer. Measure the runtime
ledger (M2) for the two largest pointer-free holes in the cleared work area, 0x060E2400-0x060EDFFF (48 KB) and
0x060D8800-0x060DBFFF (14 KB), over the title, every mission, the base ship, mail, movies and Versus. If the
0x060E2000 buffer's high-water stays below 0x060EA000, place the resident hook at **0x060EA000-0x060EDFFF (16 KB)**:
the 11 KB target plus margin, with the canary below it. One-shot boot code can use 0x06002000-0x06003FFF (dead until
the first load), and 0x0606CCA0-0x0606D3FF (1,888 B) is a small static candidate. Fallback if both holes are live: a
carve agreed with the user (for example the attract demo's buffer, unused online).

## Pre-flight checklist (Blast Chamber's release-only faults)

| Fault | Burning Rangers |
|---|---|
| The system IP's own last jsr | IP+0x0F48 (0x06002F48) `jsr @r3`, r3 loaded at IP+0x0F46 from IP+0x0F78 = 0x06004000. The online-disc layout must send that literal to LOADER, as Blast Chamber's fix did at its IP+0xFE0 |
| GFS's 40-record root | Not this library: the file-system init 0x06004508 gives 0x060616B8 a directory table of 0x21C = **540 records** of 24 B at 0x06057A30-0x0605ACCF; the root has **490** ('.' and '..' included): 50 spare for the online-disc records. Lookup 0x06064FAA compares 12-byte names. To confirm on the built disc |
| Timers reading the field count | GBR+0x228 (HUD blink, PRGTTL), GBR+0x30C (attract demo end, BGM mode), GBR+0x22 (the handlers, BSHIP): item 7 |
| Loops that pass without a frame | Every pad-polling loop examined waits a frame (mission frame, 0x06047C7A, 0x06032FC0, PRGTTL, BSHIP, PRGSTF). Not yet examined: MOV.BIN's loop (no frame wait: paced by the movie), MAIL.BIN, PRGTR, the round programs, the pause path inside the mission frame (GBR+0x52) |
| SYS_EXECDMP exits | item 9: 5 cell sites, 2 wrappers, triggers listed |
| Movie pad readers | item 8: 0x060781E8 (MOV.BIN), pad poll at 0x06078638 |
| BUP save calls | item 10: one save routine 0x060079CA, 9 call sites over 0.BIN and 4 overlays |

## Open questions (Task 1)

- The card copy of the game is region-freed; players with such a copy will not match the feed's source Track 01.
- The teleport combo needs the user's choice.
- The real frame rate in play (20 Hz nominal) and whether the camera's per-round query, or anything else, reads view
  state: Task 2.
- The RNG is stepped every field by VBlank-In: Task 4 has to make it per frame and seeded.
- Code space needs the runtime ledger before any placement is final.

## Gate 1: the camera probe (Task 2)

**Verdict: approach A with the two-camera addendum the plan specified, not approach A as it stands. The camera's yaw is simulation input (camera-relative controls), so a
per-console camera desyncs unless both consoles simulate both players' cameras.** Measured this session in Beetle
(the Windows kit's mednafen_saturn_libretro, in process through patches/bomberman/beetle.py), one console, emulator
tier only.

### Setup

- Disc: `mkbr.py --plain`: the vanilla Track 1 with Bo's 27 co-op words (each stock word checked; `test_br`), stock
  boot, no hook. Track 1 md5 1c66593367d51ee3e01f8b28b958859f. Booted with two pads: the debug word reads 0x0202,
  the training round (03) is skipped to round 00 by Bo's round-advance words, P2's control block has the seat bit
  (0x80) and AI mode 0 (all measured this session).
- Clock: the Sonic Team logo is captured at 704x448 and Mission 1 play at 352x224 (measured): the 352 clock in both
  phases (the boot calls SYS_CHGSYSCK with 0x01 from 0x060550D2), so the return needs `SYS_CHGSYSCK(0)` (port gate 1).
- Frame rate in play: the frame counter GBR+0xC advances 50 per 150 fields in the mission (measured): 20 Hz when the
  frame fits 3 fields; frames that overrun take more (below).
- Runs: from one savestate in Mission 1 (frame counter 220, scene 7), 2,400 game frames. Both pads are scripted as a
  function of the game's own frame counter (walk directions, A, B; never Start, L, R), so input per game frame is the
  same whatever the field timing. Run B writes 4 (P2, table 0x06023CAC) into the main camera's byte +3 (camera object
  `*0x060FB09C`, 0x060D85B0 here) before every field; run A does not. Per game frame: 4 KB block hashes of both work
  RAMs, the field the frame began on, and a value vector (RNG, both positions, both camera-yaw copies, the three
  stats blocks, the pad words); full RAM at chosen frames.
- **Control: run A twice: 0 differing blocks over 120 frames x 512 blocks, timing equal** (the instrument is
  deterministic). Pads equal in A and B on all 700 logged frames.
- Probe tooling (clone): `mkbr.py`, `test_br.py` (5 tests, the stock-word test shown red on a mutated word),
  `probe/drv.py`, `probe/ab.py`, `probe/abdiff.py`, `probe/addrdiff.py`, `probe/mkstart.py`, `probe/boot1.py`,
  `probe/boot2.py`.

### What differs, in order

| Frame | What | Evidence |
|---|---|---|
| 0 | the camera (object 0x060D85B3.., focus copies 0x060237AC, 0x06023CC8, GBR+0xC0..0xD1), matrices and render buffers (0x06008D6C.., 0x060090CC.., 0x0603491C.., 0x06035A64..), the stack | expected: the write itself and the view |
| 0/1 | each player's camera-yaw copy, obj[0]+0x16 (P1 0x06027BC6, P2 0x06027CEA): A constant 0xE874, B ramping 0x666 per frame toward the new view | the per-player update 0x0602A396-0x0602A3A2 turns obj[0]+0x16 toward GBR+0xC2 (the camera's yaw, copied there by 0x06023A6C) with 0x06020C44, then fetches the player's input (0x0602AE00) |
| 0.. | a long at 0x060FFECC (+0x1C of the third 0x30-byte block after P1's 0x060FFE50 and P2's 0x060FFE80) grows each frame at a camera-dependent rate | **writer not identified**: not reached through a 0x060FFEB0 literal (0 of 25 functions holding it) nor GBR+0x2CC (only the debug menu, 2 sites). It changed no other logged value before frame 226 |
| 225 | besides the yaw copies, only camera/render data and 8 bytes at 0x060264E0 (A (-0x4F8, +0x6B3), B (0, +0x858)) | 0x060264E0 is part of a block 0x060264D8 that 0x060263CE fills and adds to an object's +0x30/+0x38 and +0x16/+0x18; which object is not identified, so it is not called P1's movement |
| 226 | **P1's position** (0x060D88E0) and P1's whole state block 0x06027BB0..; P2's position at 246 | RNG still equal here; pads equal |
| 288 | the first timing difference (A's frame starts one field later) and, at the same frame, the RNG 0x06023720 | VBlank-In steps the RNG every field: a different view changes the render time, the fields per frame, and so the RNG |
| 300 | the LIMIT gauge (0x060FFEB8, team +8; capped 0x640000 by 0x06021FE0) | downstream of the movement split |
| 2,400 | A took 7,861 fields, B 7,249 | rendering cost differs by view: per-console field counts will always differ |

Screens at frame 600 (run A vs B): timer 00'19"40 and 3 crystals in both, LIMIT 10% vs 14%, players elsewhere.

### The causal check (intervention)

A second probe disc: the same 27 words plus one, 0x0602A396 `mov.w @(0xC2,GBR),r0` (C561) -> `mov #0,r0` (E000), so
the players' turn word no longer follows the camera's yaw (Track 1 md5 6bb5c8fc00e4a42c2cb963803da58856; booted
fresh by the same scripted presses to the same point: frame 220 at field count 794, the word reads E000 in RAM).
A (camera on P1) vs B (camera on P2), 700 frames, measured this session:
- both positions, both turn words, all three stats blocks except the accumulator, and the pads: **equal on all 700
  frames**, while P1 does move (x 0x16000000 -> 0x15500238);
- low work RAM: 0 differing blocks through frame 699 (the first A/B differed there by frame 1000);
- still different: the RNG from frame 216, the same frame the timing first differs (one field); the accumulator
  0x060FFECC from frame 0; camera, render and object-pool blocks in high RAM (to classify address by address in the
  next task).

So the camera reaches the simulation through **the players' turn read at 0x0602A396** (measured: removing it removes
the movement split) and through **render time -> fields per frame -> the RNG** (VBlank-In). 0x0602A396 is the only
read of GBR+0xC2 in the per-player update; it is not the only reader of the camera block (below).

### The camera block's readers (static census, the next task's checklist)

Reads of GBR+0xB0..0xBD and 0xC0..0xD7 (mov.b/mov.w/mov.l @(disp,GBR)) over 0.BIN and the 15 unpacked overlays: 207
(GBR+0xBE, 38 reads, is a separate variable the round advance sets). Outside the camera module
(0x06023000-0x06026FFF) and the debug menu, 25 functions or overlays read it; each has to be classified as
view-only or simulation before the two-camera build:

| Reader | Offsets |
|---|---|
| 0x060099C4 | C0 C2 |
| 0x06015610 | C8 CC D0 |
| 0x06021BB0 | BC |
| 0x06029DEC | C2 |
| 0x0602A288 (players; 0x0602A396 is the turn) | C0 C2 |
| 0x0602AB30 | C2 |
| 0x0602C79E | C0 |
| 0x06037690 | B0 B4 B8 |
| 0x06038044 | B0 |
| 0x0603D90C | C8 D0 |
| 0x0603F310 | C0 C2 C4 |
| 0x06041500 | C0 C2 C4 |
| 0x060443CA | C2 |
| 0x06047DF8 | C8 |
| 0x0604C108 | C0 |
| overlays: BSHIP, MAIL, PRG11, PRG21, PRG23, PRG33, PRG41, PRG43, PRGTR, PRGTTL | B0..D6 (see the census script) |

### The accumulator 0x060FFECC

Per-frame increments 9,026-94,802 (A) and 6,908-77,887 (B) at a constant 3 fields per frame, and different from the
first frame (A 0xE1F7, B 0x12A59) while the game state was equal: not a field counter; view-dependent, consistent
with a per-frame render-cost tally. Writer and readers not identified (searches above). It changed nothing logged in
700 frames of either A/B; it stays open until its readers are known.

### Numbers for the next tasks

- Game frame: 3 fields, 20 Hz nominal (measured in Mission 1), longer when a frame overruns. 3 s = **60 game
  frames** (`BR_RESPAWN_STEPS`; the plan assumed 90 at 30 Hz).
- Field counts never agree across views: 7,861 fields (A) vs 7,249 (B) for 2,400 frames. The RNG (stepped per field
  by VBlank-In) and the field counters GBR+0x228/0x30C must move per game frame in a session.
- The proposed teleport combo (L+R held) collides with Bo's smooth camera, which moves rotation onto L and R: the
  hook's masking of L+R while both are down is what keeps the camera from turning. The user chooses.

### What this means for the design

- **Camera-relative controls (answer to "does the camera angle drive movement"): yes.** Each player's movement is
  rotated by obj[0]+0x16, which follows the one camera's yaw (GBR+0xC2). In Bo's co-op both players steer relative to
  P1's camera. With a camera per console, P2 must steer relative to P2's camera on both consoles: **both cameras have
  to be simulated on both consoles** (the plan's "two cameras in the simulation"): camera follow 0x06023BE8 and
  controller 0x06024A40 run for each player's camera, each player's +0x16 turns toward its own camera's yaw, and only
  the rendering (GBR+0xB0..0xD4, the matrices, 0x060237AC) takes the local console's camera, once the 25 other
  readers of that block (census above) are each shown view-only or given their player's camera.
- The 0x060FFECC accumulator must be identified (watchpoint in a debugger, or a third run that freezes it) before
  calling anything else view-only. Until then it is an open camera-to-state path.
- Render time changes field counts: the RNG (and the field counters, Task 1 item 7) must move per game frame, not
  per field, before any two consoles can agree (Task 4).
- Not yet probed: the camera's per-round query (0x0601A5BE) on round 0x0C, other missions, cutscenes, Versus.

### Not done in this task, and why

- No lockstep hook, Makefile, build.sh, hook.ld or lsharness entry: the probe needs equal input per game frame, which
  the frame-counter-keyed driver gives on one Beetle without a hook. The Blast Chamber pattern does not transfer as
  is: its hook home (the IP tail) and the harness mailbox (0x06002800) are inside this game's CD buffer
  0x06002000-0x06003FFF, the boot clears 0x060DC000-0x060FFFFF, and the object pool lives in 0x060D8xxx (P1
  0x060D88B0, P2 0x060D8730, camera 0x060D85B0 in this run), so the static ledger's 0x060D8800-0x060DBFFF hole is
  **live** (measured). The hook's home needs the runtime ledger first.
- `--plain` only (no online-disc layout): a single-console probe never dials, and the online-disc layout needs the hook's home.

## Code space: the runtime census and the hook's home (Tasks 3-4)

Run A's finding stands (static): the IP tail and the 0x06002800 mailbox are in the game's CD buffer
0x06002000-0x06003FFF, and 0x060D8800-0x060DBFFF holds live objects. So the home was measured before any hook code
(stub-and-memory M2-M8), on Bo's words with no hook (`mkbr.py --probe --smooth` from the clean source, Track 1 md5
c42f68f0353546a4b99f963015435454), in Beetle (`probe/census.py`), measured this session:

- **Passive** (census1-3): every 30 fields, the 256-byte blocks of 0x060C0000-0x060FFC00 holding a non-zero byte, with
  the phase that first did. Phases: boot (logos, intro movie), title and menus, Mission 1 played 3000 fields with both
  pads, then rounds 01, 02, 04 (Versus), 05-09 (Mission 2), 0A-0C (Mission 3) and 0F-11 (Mission 4) entered through the
  game's own round advance (scene 6 with GBR+0x15 = the round), 1500 fields each with both pads walking.
- **Canary** (census4-5): 0x060CF400-0x060D37FF filled at the title with an address pattern, read back at the end of
  every phase: **0 of 4,352 words changed** over title, Mission 1, rounds 01, 02, 04, 05-09, 0A-0C, 0F-13 (positive
  control: the frame counter and the field counter moved in every phase; the canary's write path is the same peek/poke
  that read it back equal at laying).
- **Run A's candidate is live**: 0x060D3800-0x060E72FF and 0x060E8000-0x060EDEFF are written in boot, Mission 1 and the
  title, so the planned 0x060EA000 home was not free. Other pointer-free holes: 0x060EE900-0x060EFFFF (5,888 B),
  0x060F8800-0x060F8FFF (2 KB): too small.
- **Not reached (M6)**: round 0D (Mission 2's outro: forcing it hung the game, the crash Bo skips), rounds 12-13 (the
  game went to its menus from them), mail, base ship, staff roll and the movies by scene index (each forced scene index
  hung at once: the field counter stopped; those phases are excluded). The intro movie and logos at boot were reached.
  Blind spots (M7): the passive scan misses zero writes and writes undone within 30 fields; the canary misses nothing it
  covers after the title and sees nothing before it.
- **Stack**: the lowest non-zero long under 0x06002000 is 0x06001030 in every run, so Blast Chamber's rig mailbox
  0x06001400 would sit in the stack; this port's rig mailbox is in the home.

**Correction (found by the A/B, measured this session): the "canary-clean" span is the map's polygon pool.** The first
home (0x060CF800-0x060D33FF) was overwritten in two seat-1 runs: the console stopped stepping (run 1507 after the L+R
teleport, run 2022 in the slowed run). Root cause, from the stuck dumps and a Beetle savestate: the master SH-2 sat in
the BIOS's exception loop (PC 0x06000956, SR 0xF0); the stacked PC was 0x060CF802, inside hook_wait_entry, whose first
32 bytes (290 in the other run) held 0x18-byte map polygon entries (link to the previous bucket entry, a low-RAM model
pointer, screen coordinates). The map renderer 0x06037690 keeps its draw entries in a pool from 0x060CB800 (literal
0x06037800, reset each frame at 0x060376CC/0x0603776C; 64 depth buckets at 0x060CB700) and bumps it at two sites
(0x0603787A, 0x060379C0) **with no bound**: 0 compares against the pointer in 0x06037690-0x06037A40. Its reach depends
on the view: the census's P1 views never passed 0x060CF3FF, seat 0 in the A/B reached 0x060CF7D8 (40 bytes short of
the hook), the seat-1 camera close to geometry after a teleport passed 0x060CF920. The pool's only stock bound is the
next live region (0x060D3800), so the whole 0x060CF400-0x060D37FF was pool slack, not free (stub-and-memory M2: a
variable buffer with no measured bound).

**The fix (a carve: needs the user's go before any release):** both bump sites jump to a copy of their stock
instructions that adds an entry only if it ends at or below 0x060CFFFF (POOL_LAST 0x060CFFE8: 768 entries from
0x060CB800), else skips it as the game skips a hidden one;
the bucket literals 0x06037930/0x06037A9C (sole loaders 0x06037870/0x060379B6) carry the thunks. Drawing only: the pool
is rebuilt each frame and read only by the bucket walks to VDP1 (0x06034A3C, 0x06035184). Visible side effect: in an
extreme close-up past 768 map polygons the farthest pieces of the map are not drawn that frame (the stock game would
instead have written past its pool). The hook moved to 0x060D0000, above the cap.

**Ledger (the home):**

| Span | Owner |
|---|---|
| 0x06003800-0x06003FEF | hook_boot (BRIP.BIN's tail, past the IP's 0x1800 bytes; dead once the game's first load runs) |
| 0x06003FF8-0x06003FFF | START's mailbox (session seed, START seed), consumed by hook_boot before any load |
| 0x060CB700-0x060CFFFF | the map's polygon pool (buckets + entries), capped by the hook at 0x060CFFFF |
| 0x060D0000-0x060D33FF | the resident hook: code, data, bss (13,312 B) |
| 0x060D3400-0x060D35FF | the rig's mailbox (HARNESS builds only; 0x060D3480-0x060D35FF since 2026-12-18) |
| 0x060D3600-0x060D37FF | margin (512 B, canary-clean); since 2026-12-18 part of Aether's stub copy (In-game reset, below) |

Size now (`build.sh`): code+data 5,768 B and bss 1,068 B in the 13,312 B home: **6,476 B free** (4 KB headroom kept).
M9 (the patched game over the same coverage): the A/B below checks the home's bytes against build-harness/text2.bin at
every dump (`probe/homecheck.py`).

## The hook (Task 4)

`hook.c` (resident in the home) and `hook_boot` (BRIP.BIN's tail). Every patch is a table entry with its stock word,
checked as a whole before any word is written (`apply16`, `apply32`: on a mismatch nothing is written, G.bad is set).

- **Bo's words** (`bo[]`): his 27 co-op words and 7 smooth-camera words, then our 2 NO_TILT words, the same as
  mkbr.py's (test_br checks that they agree and match retail).
- **Boot**: BRIP.BIN = the retail IP at 0x2000 bytes, hook_boot in its tail and the IP's last jsr literal (IP+0xF78)
  through it. The online-disc layout (mkbc.py's): a new root with `0` = LOADER.BIN, BR/ (the old root, 0.BIN first),
  BRINFO/, BRIP.BIN, FLD_KNL.BIN, XBAND/, XBMAP.BIN; the IP's first read and jsr literal go to LOADER (0x00280000).
  The game's file system takes 540 records (Task 1): no 40-record trap. CAUTION.DA points into the CD-DA track and
  moves with it. Both layouts build in test_br (the online-disc one with the boot library).
- **Steps**: the frame wait 0x060068A4 is entered through its own head (its push of r0, then a literal to
  hook_wait_entry); the hook does the stock wait and then steps only for the frame loops' callers, by return address:
  the mission frame 0x0601DF18, scenes 1/4/0x20 0x06047C88, the "press A" pages 0x06033002/0x06033086, PRGTTL
  0x06078054/0x0607810A/0x06078EA0, BSHIP 0x06078016/0x06080A8C, PRGSTF 0x06078012 (an overlay's by its entry table's
  first words). The loads' waits (0x0601CBDE, 0x060085D8/DE, 0x06008650/56) never step. Census: 7 literals and 9 calls
  in 0.BIN, all classified (test_br), plus 3 + 2 + 1 in the overlays (opcode scan of the unpacked PRGTTL, BSHIP,
  PRGSTF; MAIL, MOV, PRGTR and the round programs have none). Every phase is 3 fields a frame (FFC02 is written once):
  one step per game frame everywhere (D26).
- **Arming** at the intro movie's first frame, or the title's (PRGTTL's wait) if none played; before it each console
  boots on its own (logos).
  Arming seeds the RNG, zeroes the frame count GBR+0xC and the field counts GBR+0x228/0x30C (each console booted in
  its own time: the frame count was the A/B's second split), restarts the second generator, seeds the third and sets
  the session's clock (below).
- **Seat**: the switchboard's START seed carries the seat count only, so each console finds its own seat: for the first
  32 runs (past any helper delay) it sends a probe value (never 0, SYNC, ABSENT or a leave) and the game sees no pad;
  its seat is the one bundle slot holding its value alone (br_probe_seat). Never found: seat 0's view (the simulation is
  the same either way). No protocol change. Measured: the rig as seat 1 finds seat 1, as seat 0 finds seat 0.
- **Pads**: the parser call (literal 0x06006C5C) runs the stock parser, takes this console's word (the first pad on
  port 1, as the game takes P1) and its A+B+C+Start leave, then in a session writes the run's words over the parser's
  tables (connectors 0 and 1 digital, the rest none), so the pad step maps seat 0 to P1 and seat 1 to P2; each step
  also writes GBR+0x64..0x6B and both pad records (digital) itself. A bundle's A+B+C+Start drops Start (no reset, no
  pause). The wire pad is the Saturn layout; its spare bits 0-1 carry the voice bits (below).
- **Teleport** (user's choice): L+R held 30 game frames (1.5 s at 20 Hz) moves that seat's ranger to its partner, as
  the game's own debug teleport does (0x0601E5C2: position copy, control state 0); L and R never reach the game while
  both are down, so Bo's smooth camera (which rotates on L/R) never sees the combo. Bo's A-held teleport (his
  0x0601E5BC word) is turned off in a session only. Training is skipped for both, by Bo's round-advance words.
- **Team rules**: br_logic.h (prep, unchanged) is built in (`BR_STEPS_PER_S 20`); its rules are not yet wired to the
  game's down/crystal state (open, below).

### Two cameras (run A's finding 2)

Both players' cameras are simulated on both consoles; each console draws with its own.

- The camera object's handler (literal 0x0602390C, set at its creation) is hook_cam. In a session, once the seat is
  known, it runs the stock handler twice a frame in a fixed order, seat 0 then seat 1, each from its own copy of the
  camera's state: target slot 0 (P1) or 4 (P2), and for P2's pass P1's object pointer and pad words swapped with P2's
  (the controller 0x06024A40 reads P1's directly; the game's own two-player code swaps 0x060FB064 the same way at
  0x0602A306). Then this console's copy is left in place for the frame's drawing.
- **The state** (measured, `probe/camw.py`: what the handler writes over 12 frames walking, turning on L/R and with Y
  held, less what interrupts write in one field): the camera object (+0x00-0x4F), GBR+0xB0-0xBD and 0xC0-0xD7,
  GBR+0x2E, 0x0602370C-0x0602371F (not the RNG at 0x06023720), 0x060237AC-0x060237C7, 0x06023CC8-0x06023CDF (both
  trails), 0x060245B8-0x060245CB, 0x06026420-0x06026433 (shake), 0x060264D8-0x060264E7, 0x060FB0C8-0x060FB0DF, and the
  view matrix at the matrix stack's top 0x06008D6C-0x06008DCF. The handler leaves the stack pointer as it found it.
- **The game's own writes** into the camera between frames (a mode, a shake, a cutscene's target) go into both copies
  where the two agree, so every console takes them alike; where they differ (each camera's own motion) neither takes
  them, on every console alike. The target slot is kept apart: the game's own value, or 0/4 for the players.
- **Each player's update reads its own camera**: the player handler (literals 0x06029F68, 0x0602AA44) runs with the
  camera block GBR+0xB0-0xD7 set to its own camera's copy (the seat from its control block's byte 2, bit 0x80), then
  this console's again. That covers the turn toward the camera's yaw (0x0602A396), the camera-relative moves
  (0x0602AB64), the heading reset (0x06029E58) and the pitch read (0x0602A47E) when the update reaches them.
- **The 25 other readers** (run A's census), re-decoded from the opcodes over 0.BIN: 6 of the 15 in 0.BIN are data,
  not code (0x06015694, 0x06021BFA, 0x0603845A, 0x0603F382/0x0603F40E, 0x060481D2, 0x0604C34A: tables and literal
  pools). The code: 0x060099C4 (a world-to-view rotation, 14 callers), 0x06029DEC/0x0602A288/0x0602AB30/0x0602C79E
  (the players: their own camera, above), 0x06037690 (the camera's map cell for drawing, 0x06032E54), 0x0603D90C (an
  object's angle to the camera), 0x06041500 and 0x060443CA (matrix set-up for drawing), the debug menu 0x06009F5C.
  Classified by measurement: the seat-swap A/B (below) keeps the game state equal with the two consoles' cameras on
  different players, so none of them reaches the simulation over Mission 1. The overlays' readers (BSHIP, MAIL,
  PRG11-43, PRGTR, PRGTTL) are covered only where the A/B ran (PRGTTL, Mission 1's round code): open elsewhere.
- **The accumulator 0x060FFECC** differs by view from the first frame (as in run A); nothing in the A/B's game state
  follows it: named noise, its writer still not identified.

### Generators, the clock and the field counts (run A's finding 3)

- **RNG 0x06023720** (x = 5x + 0x3537): VBlank-In's per-field call (literal 0x0600657C) points at an `rts` in a session;
  each step calls it once; arming seeds it from the session seed.
- **Two more generators**, found this run (static): 0x06008A96 (state 0x060FFEE4/E8, 53 literals, called by the scene
  loops each frame, none in the interrupt handlers 0x0600652C-0x06006C25) and 0x0604A2D0/0x0604A300 (state 0x0604A340,
  45 literals). Each round's start seeds the second from **SMPC's clock** (0x0601CC92 reads 0x0605BD34, the parser's
  copy of the RTC bytes 0x0605BD30-36, written at 0x06007200) and the third from the second (0x0601CD80); 0x0604A32C
  seeds the third from the clock too. Two consoles' clocks differ, so their rounds would. In a session the hook writes
  a clock made from the session seed after every parse, restarts the second generator and seeds the third at arming.
- **Field counts**: VBlank-In's increments of GBR+0x228 and +0x30C (0x06006558, 0x0600655E) become `add #0` in a
  session and each step adds the frame's fields (FFC02+1). Readers (opcode census over 0.BIN and the 14 unpacked
  overlays): 0x228 at 0x0601D686 (a HUD blink), 0x30C at 0x0601E1CA (the attract demo's end) and 0x06038B5C (BGM mode);
  the PRGTTL (0x0607DAE2) and BSHIP (0x06085ACE) hits are data. GBR+0x22 (VBlank-Out's field byte) is read only in the
  interrupt handlers (0x06006580, 0x06006778, 0x06006798, 0x06006AFA: frame swap pacing): no step reads it.

### Voice lines (found by the A/B)

The character select waits for the announcer's line to end ("has the voice line ended?" 0x0604BDE2: the CD stream's
status 0x06060338 is 0 or 5). The line streams from each console's own CD, so it ends at a different step on each: the
A/B's first split (the select ended 3 runs earlier on the slowed console, measured). In a session the poll answers
"ended" only at the run whose bundle says every seat's own line has ended: each console counts the lines started (seen
at the steps), and its pad's spare bits carry "ended" and that count's parity, so a bundle from before the line
started never counts (br_voice_bits, br_voice_done). Movies keep the console's own answer. The other poll of that
stream, 0x0604BE0C (the line's position, 2 literals), is not synced (open). The rig's partner models a slower console:
it ends each line 200 runs after this console started it.

### Return path and clock (port gates 1, 3)

Gameplay runs at the 352 clock (run A's measurement): a leave goes through lsnet's ls_sysres (Aether's guard, or the
Lite mark's stub); SYS_CHGSYSCK(0) before SYSRES on the Lite path is Task 7's to check.

### The named noise (rig/games/burning_rangers.py BR_NOISE)

The A/B hashes 0x06004000-0x060CFFFF, 0x060D3800-0x060FFFFF and low RAM 0x00200000-0x002FFFFF at every run, less these
ranges. Each was found differing in the A/B dumps; its writers are the code whose literals or GBR offsets reach it
(opcode and literal census over 0.BIN, measured static), and the reason no step reads it. "Seat" = differs between the
seat-swap pair (A vs C, same timing); "timing" = differs between the timing pair (A vs B) only.

| Range | Kind | Writers / readers | Why no step reads it |
|---|---|---|---|
| 0x06000000-0x06001FFF | timing | BIOS work, the stack (lowest use 0x06001030) | stack slots and BIOS state |
| 0x06008D6C-0x060091FF | seat | the matrix stack (0x0600948C and its users: the camera's view matrix, then each object's) | the drawing's transforms; the camera copies are per seat (hook_cam) |
| 0x06013B80-0x06014BFF | seat | the drawing code 0x06013C78 and 0x06014946 patch their own instructions for the view (literals 0x06013FC0, 0x06014920, 0x06014A34) and copy matrices | drawing code and its copies |
| 0x06032E54-0x06032E5F | seat | 0x06037690 (the map renderer) writes the camera's map cell from GBR+0xB0-0xB8 | read by 0x06034A24 and the map renderer only |
| 0x06009A80-0x06009B7F | seat | the projection's scratch (0x06009B40-0x06009B7F: Mission 2's boss fight, write watch w13c, 5,216 stores over runs 2901-3064, every one PC 0x06009F14 / PR 0x06031EB4): the view rotation 0x060099C4 (the camera's angles) and the vertex transforms 0x06009EA0/0x06009F5C (GBR+0x94's matrix) write it | read by the model draws 0x060314F8, 0x06033C94, 0x060346F8, 0x0603477C (16 literals, 9 functions, all on the drawing's path) |
| 0x0603491C-0x0603494F | seat | the map draw 0x060348CC copies 12 longs of GBR+0x94's matrix (the view) to 0x0603491C; the bucket walk's scratch (0x060349xx) | read by 0x06037690 only (5 literals: 0x060348CC, 0x06037690) |
| 0x0600F17C-0x0600F57B | seat | the sound slots (0x200 words, cleared by 0x0600F57C): 0x0600F6CE's volume is the distance to the local camera (0x0600F782) | sound only: none of the 98 calls of 0x0600F6CE (91) and 0x0600F7FC (7) reads the result (each pops r0 or overwrites it before a read: probe of every call site) |
| 0x06033C14-0x06033C3F | seat | the model draw's scratch: 0x06033C20 = the drawn object's +0x40 (0x060341E0), 0x06033C14/34/3C (0x06033660, 0x060337A4, 0x06033954) | read by 0x060336B8, 0x0603440C and the writers: the model draws |
| 0x06036100-0x0603634B | seat | the rest of the map's cell grid 0x0603574C (0x40 bytes a row): 0x06037690 clears and fills it each frame from the local camera | read by 0x060349F0 and 0x06035644, whose one call (the drawing's 0x06014CC6) takes only its T flag |
| 0x06035000-0x060360FF | seat | the drawing only: 0x06014CC6, 0x06032F56, 0x060349F0, 0x06034FAE, 0x06035188, 0x06035644, 0x06037690 | 7 of 7 referencing functions draw |
| 0x0605B000-0x0605BD2F, 0x0605BD40-0x0605EFFF | timing | the CD and file system library (0x06004508, 0x060059B8, 0x06005CF8, 0x06005EEE, 0x0600619C) and its sector buffer | loads are synchronous; the stream status is read only through the voice polls the hook decides (0x0605BD30-3F, the clock's copy, is the session's and stays in the hash) |
| 0x0606A000-0x0606C1FF | timing | the sound driver's state (the 68K's mailbox traffic) | sound only |
| 0x060A5000-0x060A9FFF, 0x060B0000-0x060C6FFF | timing | gouraud/colour tables (RGB555 words, bit 15 set) written through computed pointers (0 literals into 0x060C2000-0x060C6FFF) | differ only with timing, never with the seat; no reader found (open: the writer is not identified) |
| 0x060AA000-0x060ABFFF | seat | the drawing's double-buffered lists (0x06011E14, literals 0x06011EA4-0x06012230) | drawing |
| 0x060C7000-0x060C8FFF | seat | the drawing's command lists (0x06011E14, 0x0601207C) | VDP1 command staging |
| 0x060CB700-0x060CFFFF | seat | the map's polygon pool (0x06037690), rebuilt each frame from the local camera, capped by the hook | read only by the bucket walks to VDP1 (0x06034A3C, 0x06035184) |
| 0x060E2000-0x060F2FFF | seat, timing | VBlank-In's and the drawing's buffers (125 literals in 28 functions: VBlank-In, the frame's drawing setup 0x0601266A, 0x06012E38, 0x060138A2...) | not yet shown function by function (open: 28 functions) |
| 0x060F8000-0x060F800F | timing | VBlank-In 0x0600652C and the interrupt set-up 0x060064F0 | per-field interrupt state |
| 0x060F9000-0x060F9FFF | seat | the frame's drawing setup and list swap (0x06011E14, 0x06011F9C, 0x0601213C, 0x060121FA) | drawing lists |
| 0x060FE900-0x060FEEFF | seat, timing | the sound commands (3D positions relative to the local camera) and their 32-entry queue to the 68K (0x0600EDE0, 0x060FEAF8) | sound only |
| 0x060F8510-0x060F851F | seat | the checkpoint record's camera part (0x060232C8 copies *0x060FB09C's position at area triggers 0x06016638-0x06016790, 0x0601D45C) | restored only into the camera object (0x060233E0), where each camera keeps its own motion; the player's part (0x060F8500-0F) stays in the hash |
| 0x060FEFC2-0x060FEFE5 | seat | the parser's raw pad words (this console's pads) | read by the parser (0x060071CC) and the pad table set-up (0x06007148-0x06007150) only; the session's words go to 0x060FEF92/0x060FEFAA |
| GBR+0x03, +0x22 | timing | the frame countdown (frame wait, VBlank) and VBlank-Out's field byte | pacing; +0x22 read only in the handlers (4 sites) |
| GBR+0x2E | seat | the mission frame zeroes it, the camera handler writes it | kept per seat with the camera's state |
| GBR+0x44-0x46 | timing | the sound queue's indices (0x0600ED8C, 0x0600EDE0) | sound only |
| GBR+0x84-0x87, +0x2EC-0x2F7 | seat | the drawing's counters and state (0x0601327E, 0x060136B0, 0x060138A2, 0x06014CC6, 0x06014E90) | drawing |
| GBR+0x150-0x157 and the sky object's +0x18-0x3B (handler 0x060102F0) | seat | the sky follows the camera object (*0x060FB0A0) and writes its scroll; +0x18 is its copy of the camera's angle | drawing (rig br_dyn_noise finds the object by its handler, for the A/B's hash and logicdiff.py alike) |
| GBR+0x54-0x57, +0x72-0x83, +0x93, +0x328-0x32F | seat, timing | the drawing's list pointers and counts (0x06011E14, 0x06012158, 0x060121FA, VBlank-Out) | drawing only |
| GBR+0xB0-0xBD, +0xC0-0xD7 | seat | the camera block: this console's camera after hook_cam | every player update reads its own camera's copy (hook_player); the 9 other code readers in 0.BIN: above |
| 0x060FFECC-0x060FFECF | seat | **writer not identified** (not the camera handler: camw.py; not GBR-addressed: 2 GBR+0x2CC stores, both in the debug menu) | **open**: no reader found and nothing in the A/B's game state follows it, which is a measurement over Mission 1 only, not a proof |
| the camera object (0x060D85B0 in Mission 1, +0x00-0x4F) and the module's statics (Two cameras above) | seat | the camera handler | per seat by design; masked by rig br_dyn_noise (the object by *0x060FB09C) in the A/B's hash and in logicdiff.py |

## Gate 2: the two-console replay A/B (Task 5)

Three rig runs (`rig/lsharness.py br`, Beetle in process through this PC's Windows kit, emulator tier only), measured
this session, all from power on with the HARNESS hook disc (`mkbr.py --plain`, build-harness), the same scripted
bundles by run (`--scripted`: seat 0 takes the title, menus, NEW GAME and the character select with Start every 50
runs to run 500; from there both rangers walk their own ways, jump and fire; never Start, L or R, except seat 1 holding
L+R for 40 runs from run 1500, the teleport) and the same round advances (`--br-rounds 2500:1,4000:2`: the game's own
round advance to Mission 1's rounds 01 and 02 at those runs):

- **A**: this console is seat 0 (P1's camera), full CPU cache, no jitter.
- **B**: seat 1 (P2's camera), the CPU cache off (`--cache fast`), 40% of fields with nothing from the helper, a
  2-bundle window.
- **C**: seat 1 at A's timing (the seat-swap control).

Each run holds the hook at every run and hashes the game state (rig BR_LOGIC less BR_NOISE), keeps 4 KB block hashes
of all work RAM per run (`--snap`) and full RAM at 8 runs; logicdiff.py compares the dumps.

**Result (5,500 runs each: the title, the menus, the character select, Mission 1's round 00 from run 802, round 01 from
2501, round 02 from 4001; the teleport at 1529; no run stopped):**

| Pair | 1000 | 1490 | 1560 | 2490 | 2700 | 3990 | 4200 | 5490 |
|---|---|---|---|---|---|---|---|---|
| B vs C (timing only) | - | - | - | - | - | - | - | **0 bytes** |
| A vs B (seat + timing) | 0 | 1 B | 1 B | = A vs C | = A vs C | = A vs C | = A vs C | = A vs C |
| A vs C (seat only) | 0 | 0 | 0 | 480 B view* | 342 B view* | 598 B view* | 1,378 B view* | **19,041 B: split** |

\* 0x06009AAC-0x06009B2D and 0x06036100-0x06036210 (RGB-like bytes beside the shade table) and 0x0600F281.. (the sound
slots 0x0600F17C), 0x06033C24-2B: seat-driven, not yet named (open: writers not identified); nothing in the object
pool, the players, the generators or GBR's game words differs through run 4200.

- **Timing**: equal at 5490 between the slowed seat-1 run and the seat-1 run at A's timing. One timing-only byte at
  1490 and 1560 (0x060D9EDF, a zone object, handler 0x06022A34, data +0x0F; set up by 0x060229F8 -> 0x0603DE8C, which
  walks the geometry query 0x0603D468) was gone by 2490: open (lead: a geometry section streamed at a different time).
- **Seat (gate 2's red)**: the game state is equal through run 4200; between runs 4201 and 4564 the seat-swap pair
  splits in the simulation: per-run block hashes (A vs C) first differ in low RAM 0x0024E000 at 4202, 0x06018000 at
  4561, the object pool 0x060DA000 at 4564, 0x060D4000 at 4645, 0x060D5000-0x060D7000 at 4758-4813, low RAM
  0x00200000 at 5085. **Not root-caused in this run.** The next step: the A/C pair again to run 4570 with a dump every
  10 runs from 4195, the first differing address, its writer, and whether it reads a camera field outside hook_cam's
  copies (the round 02 code PRG11's camera readers are the first suspects: the overlays' readers are unclassified).
- **The lead for the split (static, measured this session): the camera object is read directly far outside the camera
  module.** hook_player swaps only the camera block GBR+0xB0-0xD7; the camera object itself (`*0x060FB09C`, twin
  pointer 0x060FB0A0) holds this console's camera during every handler. 0x060FB09C is a literal 44 times in 0.BIN, 33
  of them outside the camera module, in 30 functions (0x0600F782 a sound query; 0x06015610; the area triggers
  0x06016846, 0x060168F4; 0x06018614 0x06018xxx; 0x06019A52; 0x0601F3FC; 0x0602A5BA on the player path (literal
  0x0602AA3C); 0x0603A788-0x0603E03A, a run of 18 functions; 0x06044CF0-0x060455A4, 6); 0x060FB0A0 twice (the sky
  0x060102F0, 0x06034A64). Round 02's live code (0x06078000-0x060A766F in A's run-4200 dump) holds 21 more 0x060FB09C
  literals and 17 GBR camera-block reads (0x0607CA4A ... 0x060A47AE). None of these was in run A's census (GBR offsets
  only) and none is redirected: each reads the local seat's camera. The next step is their classification (view or
  simulation) and, for the simulation ones, the player's or a both-console rule (approach B), with the A/C pair dumped
  every 10 runs from 4195 to name the first one that fires.
- The sound slot table 0x0600F17C differs by seat from run 1560 (3D sounds placed against the local camera);
  0x0600F782, one of the "is this sound done" queries, holds the camera literal: whether any of their 5 callers in 0.BIN
  steers a step is open (none ruled out yet).
- **The hook's home (M9)** is intact in all 24 dumps; the polygon pool's highest entry: A 0x060CF7C0, B 0x060CF910,
  C 0x060CF808, all under the cap 0x060CFFE8 (`probe/homecheck.py`).
- **Reach**: Mission 1's three rounds through the game's round advance at fixed runs, not by finishing their
  objectives: no rescue count, boss, mission end, results, mail or movie between missions was reached.

**Per-console screenshot pair** (gate 6's evidence, if kept): A's and C's run 2000 (`br/run/mA/run002000.png`,
`br/run/mC/run002000.png`): the same timer 00'38"30, 3 crystals and LIMIT 10% on both, A's camera behind Shou (P1),
C's behind P2; the game state at the neighbouring dumps (1560, 2490) equal outside the named noise.

**Training skip**: all three runs went from the character select (scene 0x0C) through the round advance (6) to
Mission 1's round 00 (scene 7) at run 802 with GBR+0x14 = 0: Bo's round-advance words skip training (03) on every
seat alike (watch log, scene changes at equal runs in A, B and C).

**Digital pad up/down** (Bo's smooth camera's known side effect, `probe/updown.py`, offline, Bo's words with and
without the smooth camera, from the clean source): holding Down on a digital pad raises the camera's pitch
(GBR+0xC0 0x0ACA -> 0x1F54 over 90 fields) with the smooth camera and the pitch relaxes to 0 when released; without it
the pitch holds 0x0A88. The players' positions are the same in both.
**Fixed (2026-12-18, the user's choice: keep Bo's smooth camera, no Up/Down tilt).** Cause (0.BIN disassembly at
0x06024A40): Bo's 06024A4A/06024BC8/06024BD4 make the controller's look block (0x06024BC2-0x06024CAC; retail: only while
Y is held) run every frame, and in it the held word's bit 0 (Up) loads the pitch target 0xE000 (0x06024C52 `mov.w`,
9001) and bit 1 (Down) 0x2000 (0x06024C60, 9015), stored at 0x06024C7C (+0x16) and eased toward. Fix: both loads become
`mov #0` (E000): hook.c bo[] after Bo's 7 (stock-checked at boot) and mkbr.py NO_TILT (--probe --smooth). L/R's smooth
turn and the easing stay. Tests: test_br (the words in the table and in the built online disc's BRIP.BIN) 94 OK with
test_br_logic/test_br_vs; prove_fail 171 (4 new), prove_fail_vs 14, 0 survived. Rig (Linux Beetle, brrig, HARNESS discs
cam0 = a50f5cc, cam1 = the fix; pairw's Mission 1 route to 2295, dumps every 6 runs; br/campitch.py over dumps in play
with camera mode 0 and GBR+0x2D 0, by the scripted pad): seat 0 Up held: GBR+0xC0 below -0x1000 in 28 of 30 dumps before
(min -8588), 0 of 30 after (-487..577); Down held: above 0x1000 in 9 of 13 before (max 8168), 0 of 13 after. Seat 1: Up
22 of 39 before, 0 of 39 after; Down 4 of 7, 0 of 7. Map cells drawn (acdump.cells) with Up held: seat 0 min 70 / median
79 before, 161 / 183 after; seat 1 69 / 81 before, 172 / 179 after; 0-cell dumps 0 of 76 on each run. Seat pair (cam1 as
seat 0 and seat 1): firstdiff 0 of 2,282 runs differ (cam0's pair also 0 of 2,282). Before vs after at one seat differ
from run 1 by design (the two words are inside BR_LOGIC's code range) and from run 1270 in camera-fed state (the camera
is part of the agreed simulation: each console runs both cameras in hook_cam), the rangers' positions from run 1666: a
game change, the same on every console. Online disc (mkonline, the clean Redump source, the boot library): Track 01 md5
bf9e760b... -> 13efaa23031e7bf455c3f24dc7d2013d (the before build reproduced games.json's bf9e760b exactly), match id
F1B4D0BA unchanged. games.json not updated (release, mkaether). Emulator tier; the floor/wall flicker on hardware is not
judged here.

## Gate 2, continued (this session)

Same three runs as above (A seat 0; B seat 1 with the CPU cache off, 40% jitter, a 2-bundle window; C seat 1 at A's
timing), from power on, 8,000 runs each (the title and menus to run 804, Mission 1's round 00, 01 from 2501, 02 from
4001), the harness disc built from the clean source each time. The A/B hash now masks what logicdiff.py masks
(rig br_dyn_noise: the camera object, the sky, the camera's statics) and takes work RAM in the guest's byte order
(Beetle holds byte-swapped words, so a noise range with an odd bound used to mask its neighbour: the timing pair's
per-run hashes differed at runs whose dumps were equal). `probe/firstdiff.py` compares two runs' per-run hashes.

**Causes found and fixed (each: root cause from the dumps, a source test, mutations):**

| Split | Root cause | Fix |
|---|---|---|
| seat, round 02 from 4561 (particles 0x060D3800, blocks 0x06018000, 0x060DA000) | the area window 0x060185F8 centres the active cells on the camera object once GBR+0x2D >= 1 or GBR+0x43 != 0 (both set in round 02 by run 4600) | hook_ref: the reference is P1's camera copy in a session (the same on both) |
| timing, 1490-2700 (a zone object 0x06022A34, its box +0x0E) | the room box scan 0x0603DE8C walks down from y = 0 by `dt` to 0, so it underflows and reads cells below the map (0x060AC020 - k x 2592) = the drawing's colour tables, which differ with timing (-18 on one console, -5 on the other) | cell_q: an index outside the map (W x D x H, GBR+0x32/0x36/0x34) is a wall on every console |
| seat and timing, 4800-5000 (object 0x06039038: +0x00, +0x16, +0x2E) | its keys (0x06038B38) follow the voice stream's play position 0x0604BEE0: each console's own CD | hook_voice_now: in a session the position is the game's own no-CD clock, GBR+0x30C fields x 0x170 (its GBR+0x1F == 4 path), which the session steps by the frame |

**Result (final runs tA, tB, tC; logicdiff at 13 dumps each, then 12 targeted dumps at differing runs, uA-uC):**

- Timing pair (B vs C): **equal at every dump**; the per-run hash differences (runs 1-804 in the title, then single
  runs) are VBlank's "drawing handed to VDP1" flag GBR+0x41 and a stack top 0x060FE8F8 (named below; equal after
  naming at all 12 targeted dumps). The title program's RAM (0x0608xxxx, PRGTTL's data) differs with timing before
  the mission (run 40); the mission starts equal (run 1000 and every later dump).
- Seat pair (A vs C): equal in the simulation at every dump through run 8000 (rounds 00-02: objects, players, the
  generators, GBR's game words) **except low-RAM texture bytes** (0x0024AB.., 0x0024D06C-0x0024D1AC, 0x0024E003..,
  0x0024EB3A-0x0024EBA7: palette indices that blink by +-1 for 4 runs at a time, at different runs on each seat; e.g.
  0x0024D06C toggles at 2615/2619/2683/... on seat 0 and 2539/2543/2547/... on seat 1, `--watch 0024D06C`). They are
  in the block that the transfer list at 0x06048550 copies (0x0024CE44, 0x2B00 bytes). **Writer not identified** (no
  write watch in the rig; no literal into the block in 0.BIN); kept red, outside BR_NOISE. They are a seat-driven read
  that the census below has to name.
- The hook's home intact in all 33 dumps of the s-runs; the polygon pool's highest entry 0x060CF910 (under the cap).

### The camera readers: census (coordinator's pattern check)

Every split so far is the game's one camera reaching the simulation. The census below is every direct read of the
camera object (literals 0x060FB09C, 0x060FB0A0) and of the camera block (GBR+0xB0-0xBD, +0xC0-0xD7, by
mov.b/w/l @(disp,GBR)) in 0.BIN and the 15 unpacked overlays (br/camcensus.py), by function, outside the camera
module (0x06023000-0x06026FFF): **168 functions, 44 in 0.BIN, 124 in the overlays (PRG21 alone 32); 13 classified**.
The rest is unclassified: classifying 155 functions by reading each is the size of the remaining work, and a missed
simulation reader is a desync. See "Open" for the proposed inversion.

| Image | Function | Reads | Class |
|---|---|---|---|
| 0.BIN | 060099C4 | C0 C2 | view: the projection's view rotation |
| 0.BIN | 06009F5C | B0 B9 C0 C3 CC D4 D6 | view: vertex transforms (Ghidra's bounds span the debug menu's data) |
| 0.BIN | 0600F782 | obj | view (sound): a 3D sound's volume; its result is never read (98 calls) |
| 0.BIN | 060102F0 | obj2 | view: the sky |
| 0.BIN | 06015610 | C8 CC D0 obj | unclassified |
| 0.BIN | 06016846 | obj | unclassified |
| 0.BIN | 060168F4 | obj | unclassified |
| 0.BIN | 060185F8 | obj | agreed camera: the area window's reference = P1's camera copy (hook_ref) |
| 0.BIN | 06019A52 | obj | either player: "near the camera?" (near_a/near_b) |
| 0.BIN | 0601F3FC | obj | unclassified |
| 0.BIN | 06021BB0 | BC | unclassified |
| 0.BIN | 06029DEC | C2 | simulation: player (hook_player: each player its own camera copy) |
| 0.BIN | 0602A288 | C0 C2 | simulation: player update (hook_player) |
| 0.BIN | 0602A5BA | obj | simulation: player path (hook_player) |
| 0.BIN | 0602AB30 | C2 | simulation: player (hook_player) |
| 0.BIN | 0602C79E | C0 | unclassified |
| 0.BIN | 06034A64 | obj2 | view: the map draw |
| 0.BIN | 06037690 | B0 B4 B8 | view: the map's polygon pool |
| 0.BIN | 06038044 | B0 | unclassified |
| 0.BIN | 0603A788 | obj | unclassified |
| 0.BIN | 0603A870 | obj | unclassified |
| 0.BIN | 0603A92C | obj | unclassified |
| 0.BIN | 0603AB42 | obj | unclassified |
| 0.BIN | 0603B6C4 | obj | unclassified |
| 0.BIN | 0603B9F8 | obj | unclassified |
| 0.BIN | 0603BA54 | obj | unclassified |
| 0.BIN | 0603C032 | obj | unclassified |
| 0.BIN | 0603D4B4 | obj | either player: line of sight (los_a) |
| 0.BIN | 0603D90C | C8 D0 obj | unclassified |
| 0.BIN | 0603DB90 | obj | unclassified |
| 0.BIN | 0603DC28 | obj | unclassified |
| 0.BIN | 0603DD24 | obj | unclassified |
| 0.BIN | 0603DFCE | obj | unclassified |
| 0.BIN | 0603E03A | obj | unclassified |
| 0.BIN | 0603F310 | C0 C2 C4 | unclassified |
| 0.BIN | 06041500 | C0 C2 C4 | unclassified |
| 0.BIN | 060443CA | C2 | unclassified |
| 0.BIN | 06044CF0 | obj | unclassified |
| 0.BIN | 0604510C | obj | unclassified |
| 0.BIN | 060451E4 | obj | unclassified |
| 0.BIN | 06045360 | obj | unclassified |
| 0.BIN | 060455A4 | obj | unclassified |
| 0.BIN | 06047DF8 | C8 | unclassified |
| 0.BIN | 0604C108 | C0 | unclassified |
| BSHIP | 060782E0 | B0 B4 B8 C0 C2 C4 | unclassified |
| BSHIP | 06081598 | obj | unclassified |
| BSHIP | 06081604 | obj | unclassified |
| BSHIP | 060817F0 | C2 | unclassified |
| BSHIP | 06081CC6 | C4 | unclassified |
| MAIL | 06079800 | C0 | unclassified |
| PRG11 | 0607AA82 | obj | unclassified |
| PRG11 | 0607AB54 | obj | unclassified |
| PRG11 | 0607AC66 | obj | unclassified |
| PRG11 | 0607AEE6 | obj | unclassified |
| PRG11 | 0607B182 | obj | unclassified |
| PRG11 | 0607B268 | obj | unclassified |
| PRG11 | 0607B55A | obj | unclassified |
| PRG11 | 0607B5C0 | obj | unclassified |
| PRG11 | 0607B68E | obj | unclassified |
| PRG11 | 0607B8B0 | obj | unclassified |
| PRG11 | 0607C67E | obj | unclassified |
| PRG11 | 0607C7B0 | obj | unclassified |
| PRG11 | 0607C8B0 | obj | unclassified |
| PRG11 | 0607C8F0 | obj | unclassified |
| PRG11 | 0607C9C8 | D0 | unclassified |
| PRG13 | 060795DE | obj | unclassified |
| PRG13 | 06079EFA | obj | unclassified |
| PRG13 | 06079FB0 | obj | unclassified |
| PRG13 | 0607A05A | obj | unclassified |
| PRG13 | 0607A186 | obj | unclassified |
| PRG13 | 0607A20C | obj | unclassified |
| PRG21 | 06078EBC | C2 | unclassified |
| PRG21 | 06078FC0 | C2 | unclassified |
| PRG21 | 0607C670 | C2 | unclassified |
| PRG21 | 0607C7BC | C2 | unclassified |
| PRG21 | 0607D358 | obj | unclassified |
| PRG21 | 0607D496 | obj | unclassified |
| PRG21 | 0607D604 | obj | unclassified |
| PRG21 | 0607D6A0 | obj | unclassified |
| PRG21 | 0607D708 | D4 | unclassified |
| PRG21 | 0607D8EC | obj | unclassified |
| PRG21 | 0607D96E | obj | unclassified |
| PRG21 | 0607DA1C | obj | unclassified |
| PRG21 | 0607DB44 | obj | unclassified |
| PRG21 | 0607DBC6 | obj | unclassified |
| PRG21 | 0607DC44 | obj | unclassified |
| PRG21 | 0607DCBE | obj | unclassified |
| PRG21 | 0607DDFA | obj | unclassified |
| PRG21 | 0607DEC8 | obj | unclassified |
| PRG21 | 0607DF28 | obj | unclassified |
| PRG21 | 0607DF90 | obj | unclassified |
| PRG21 | 0607DFF0 | obj | unclassified |
| PRG21 | 0607E044 | obj | unclassified |
| PRG21 | 0607E0C8 | obj | unclassified |
| PRG21 | 0607E160 | obj | unclassified |
| PRG21 | 0607E2D2 | obj | unclassified |
| PRG21 | 0607E386 | obj | unclassified |
| PRG21 | 0607E408 | D4 obj | unclassified |
| PRG21 | 0607E4F4 | obj | unclassified |
| PRG21 | 0607E62A | obj | unclassified |
| PRG21 | 0607E66C | obj | unclassified |
| PRG21 | 0607E7B8 | obj | unclassified |
| PRG21 | 0607E838 | D4 obj | unclassified |
| PRG23 | 0607917C | C2 | unclassified |
| PRG23 | 0607A53C | obj | unclassified |
| PRG23 | 0607ABD0 | obj | unclassified |
| PRG23 | 0607AD18 | obj | unclassified |
| PRG23 | 0607ADA0 | obj | unclassified |
| PRG23 | 0607AE14 | obj | unclassified |
| PRG23 | 0607AF0C | obj | unclassified |
| PRG23 | 0607B150 | obj | unclassified |
| PRG2E | 06078470 | obj | unclassified |
| PRG2E | 06078580 | obj | unclassified |
| PRG2E | 06078AF4 | obj | unclassified |
| PRG2E | 06078D38 | obj | unclassified |
| PRG31 | 0607A7BC | obj | unclassified |
| PRG31 | 0607AC58 | obj | unclassified |
| PRG31 | 0607AEA0 | obj | unclassified |
| PRG31 | 0607B160 | obj | unclassified |
| PRG31 | 0607B224 | obj | unclassified |
| PRG31 | 0607B2CE | obj | unclassified |
| PRG31 | 0607B4D2 | obj | unclassified |
| PRG31 | 0607B6A8 | obj | unclassified |
| PRG31 | 0607B71C | obj | unclassified |
| PRG31 | 0607B806 | obj | unclassified |
| PRG31 | 0607BA68 | obj | unclassified |
| PRG33 | 06079D6E | C0 C2 C4 | unclassified |
| PRG33 | 06079E3A | C0 C2 C4 | unclassified |
| PRG33 | 0607AFAA | obj | unclassified |
| PRG33 | 0607C104 | B4 | unclassified |
| PRG33 | 0607E35C | obj | unclassified |
| PRG33 | 0607E3BC | obj | unclassified |
| PRG41 | 06078090 | obj | unclassified |
| PRG41 | 0607816C | obj | unclassified |
| PRG41 | 06078480 | obj | unclassified |
| PRG41 | 06078598 | obj | unclassified |
| PRG41 | 060791C8 | obj | unclassified |
| PRG41 | 060792D8 | obj | unclassified |
| PRG41 | 060794EC | obj | unclassified |
| PRG41 | 0607B9D2 | obj | unclassified |
| PRG41 | 0607BCC4 | B0 B8 C0 C2 | unclassified |
| PRG41 | 0607BDC8 | B4 | unclassified |
| PRG41 | 0607E054 | obj | unclassified |
| PRG41 | 0607E08C | obj | unclassified |
| PRG41 | 0607E888 | obj | unclassified |
| PRG43 | 060782D0 | obj | unclassified |
| PRG43 | 0607837C | obj | unclassified |
| PRG43 | 060783BA | obj | unclassified |
| PRG43 | 06078464 | obj | unclassified |
| PRG43 | 06078FE0 | obj | unclassified |
| PRG43 | 0607A10C | obj | unclassified |
| PRG43 | 0607A250 | obj | unclassified |
| PRG43 | 0607A318 | obj | unclassified |
| PRG43 | 0607A408 | obj | unclassified |
| PRG43 | 0607A5A4 | obj | unclassified |
| PRG43 | 0607D2E4 | obj | unclassified |
| PRG43 | 0607E252 | C0 C2 C4 | unclassified |
| PRG43 | 0607E944 | obj | unclassified |
| PRGTR | 060783E4 | obj | unclassified |
| PRGTR | 060785CE | obj | unclassified |
| PRGTR | 0607983C | obj | unclassified |
| PRGTR | 060798A4 | obj | unclassified |
| PRGTR | 0607A2FC | C0 C2 | unclassified |
| PRGTTL | 0607980C | D4 D6 | unclassified |
| PRGTTL | 0607A48C | obj | unclassified |
| PRGTTL | 0607A4D4 | B0 B4 B8 C0 C2 C4 | unclassified |
| PRGTTL | 0607A740 | obj | unclassified |
| PRGTTL | 0607C5D4 | C4 | unclassified |

## The agreed camera, the pits, rescues, the texture bytes, the home (this session, after the census)

Each item: symptom, cause, proof, fix, test (systematic-debugging; host tests + prove_fail; rig runs named).

**1. One camera reaches the simulation (the pattern behind five seat splits).** Cause: the game has one camera object
(*0x060FB09C) and camera block (GBR+0xB0-0xD7); before this, the live copy was this console's camera and only
enumerated simulation readers were redirected, so every unclassified reader (155 of 168) was a desync risk. Fix
(coordinator-approved inversion): after both cameras run (hook_cam: each player's own camera, smooth camera included;
each player's moves relative to its own camera through hook_player), cam_leave() leaves the agreed camera (seat 0's
copy, the same on every console) in the object and block for every reader, and gives the view readers this console's
camera:

| Reader | Camera | How |
|---|---|---|
| the view matrix (matrix stack top 0x06008D6C, from which every draw pushes) | own | view_matrix() after the agreed load |
| the projection 0x060099C4 (C2 at 0x06009A00, C0 at 0x06009A36) | own | its GBR reads patched to spare GBR words VIEW_C0 (GBR+0x174) |
| billboards 0x06041500 (C4, C2, C0), 0x060443CA (C2), 0x0603F374 (C4, C0, C2, C4-C7; not in Ghidra's functions) | own | VIEW_C0, VIEW_C4 (GBR+0x1C4) |
| the map's polygon pool 0x06037690 (B0, B4, B8) | own | VIEW_B0 (GBR+0x364) |
| the map draw 0x06034A64, the sky 0x060102F0 (literal 0x060FB0A0), a 3D sound's volume 0x0600F782 (0x060FB09C) | own | their literals -> &view_ptr (this console's camera image) |
| the players' updates 0x0602A288, 0x06029DEC, 0x0602AB30 (and 0x0602C79E, called inside them) | each player's own | hook_player (unchanged) |
| wake 0x06019A4C/0x06019A52, line of sight 0x0603D4B4 | either player's | near_a/near_b, los_a (unchanged) |
| the area window 0x060185F8 | agreed (P1's copy) | hook_ref (unchanged) |
| every other direct reader: 0.BIN's scripted-camera and event objects 0x06016846, 0x060168F4, 0x0601F3FC, 0x0603A788-0x0603C032, 0x0603D90C-0x0603E03A, 0x06045002-0x06045546; all 124 overlay readers | agreed | the default |

The spare GBR words: no opcode or literal in 0.BIN or the 15 unpacked overlays reaches them and they are 0 in every
dump (about 100 dumps); they are BR_NOISE. They are written only in a session (sess16/sess32), from the live camera
when no camera object ran (title, menus, the probe). Tests: test_the_view_readers_take_this_consoles_camera,
test_the_simulation_keeps_the_agreed_camera (+5 mutations). Proof (runs vA, vB, vC from power on, 10,000 runs, the
round advance to 01, 02, 04, 05, 06: Mission 1's three rounds, the Versus arena (round 04, Bo's round table) and Mission 2's rounds 05 and 06): logicdiff equal outside the named
noise at all 14 dumps for both pairs; the screenshot pair at run 9500 (vA, vC: the same timer 00'49"85 and crystals,
each console's camera on its own ranger) is gate 6's. Two moments look alike on both screens (5000, and 7000-7500:
the game's scripted camera targets), as they did before the inversion.

**2. The flickering low-RAM bytes (gate 2's last red).** Symptom: palette indices 0xC0-0xCF in 0x0024AB..-0x0024EBA7
blink +-1 for 4 runs at different runs per seat. Cause, found with a write watch (a Beetle core built from
libretro/beetle-saturn-libretro with probe/beetle-watch.patch, `lsharness.py --watch-write`): every store into
0x0024CE44-0x0024F944 over round 01 is the model draw's shading (PC 0x060346B2 in 0x06034696, 0x060346D8-E4 in
0x060346C8, 0x060348B0), into the drawn object's shading table at its +0x40 (0x060341E0 makes it the low-RAM
allocator 0x00200004 for the draw), from the projection's per-vertex light terms 0x06009AA0 (view-dependent); the
same blinks at the same runs as on the Windows core (2615/2619 seat 0, 2539/2543 seat 1). Readers: the draws only
(the allocator's literals: round set-up 0x0600FFF0-0x060101CC and the draws 0x060341E0, 0x0603440C, 0x0603451E,
0x060345DC). A destroyed object's table stays as stale memory above the allocator's top until a new owner's draw
rewrites it before reading it. Fix: named noise, masked dynamically in the A/B hash (rig br_dyn_noise: each live
object's table, the allocator's free space); logicdiff now equal at every dump that showed them (1520, 2539, 2700,
3990, 4025, 5490).

**3. The pits (a fall, a pit box) were P1's only.** Cause: the fall test 0x0601DE04 (the handler of round 0x11's fall
object, set up by 0x0601DD78) and the pit box 0x0603D1D4 (its type's handler entry 0x060196DC) test *0x060FB064 only
and call the scene change 0x0601E246 with the game over. Fix: both scene literals -> hook_death_entry (a seat that
falls is down: it respawns at its partner after 60 steps for 10 crystals; both down, or a down with the pool at 0
(2026-12-18, below: The LIMIT bar), is the game's own game over), and
each test runs once per seat that is not down (P2 as P1, as the game's player update does). Test:
test_a_pit_downs_either_seat (+4 mutations). Proof (round 0x11, runs pF2-pF4): P2 falls -> down[1] with no game
over (run 1100); P1 in the pit with P2 up -> down[0] (1027), respawned at P2 at about 1087; both down -> the game's
game over (1149, 1405).

**4. Rescues were P1's only.** Cause: a survivor's handler 0x060389A0 calls the rescue test 0x06039274, which tests
*0x060FB064 only (near it, state 0, 5 crystals; the game's one rescue count *0x06039448 and its list; the crystals
spent from P1's block, which the team pool mirrors). Fix: its head jumps (through its own sole literal 0x06039308) to
hook_rescue, which runs the stock test once per seat that is not down while the survivor is not rescued (P2 as P1),
and credits that seat (br_rescue: the team's count, each seat's part). Test:
test_either_seat_rescues_and_the_team_counts_it (+3 mutations). Proof (round 00, runs pR5 and pR7, Linux core): P1
rescues survivor 0x060DA640 -> the game's count 1, team 1, parts {1, 0}, crystals 25 -> 15 on both counts; P2 held
at the same survivor with P1 far away -> the game's count 1, team 1, parts {0, 1}, crystals 25 -> 15. A type-0x1B
survivor (0x060D9CE0) was rescued by neither seat in these runs (open: its rule). P2's ranger is inactive (state
0x1D, not moving) from the round's start until its first teleport in every rig run: a P2 parity item for run D.

**5. The home split: stopped, as ordered.** Low-RAM canaries (census9, census10: from the title, Mission 1, rounds
01-0D and 0F-13 by the game's round advance, the mail, base-ship and staff scenes): 0x002FF200-0x002FFFFF (3.5 KB)
unchanged in every phase; 0x0029DA00-0x0029EFFF **failed**: 136 longs 0x0029DA00-0x0029DC1F written between the
title and Mission 1's start; the rest (0x0029DC20-0x0029EFFF, 5,088 B) unchanged. Not covered: the boot before the
title (the canary is laid at the title; the hook loads earlier), and close-ups and teleports on a hook disc (census.py
runs the no-hook probe disc). Meanwhile the hook grew (the inversion, the pits, rescues): text2 8,248 B release plus
about 1.1 KB bss, so **the home gate (>= 4 KB headroom at 0x060D0000) is red: 3,972 B free**. The 768-entry cap is
still in.

**6. The home split (option A): stopped at the boot gap, as ordered.** A CANARY=1 HARNESS hook (make CANARY=1)
lays the address pattern in the four chosen ranges from hook_boot itself, before the game's first instruction;
probe/canarycheck.py reads it back from rig dumps. Run cny (Linux core, the hook installed, from power on; round
advances every 1,000 runs through 01-13, teleports at +150/+400/+700 in each round): both work-RAM-high ranges,
0x060EE900-0x060EFFFF and 0x060F8800-0x060F8FFF, **are all zeros by run 5** (every long). Cause (write watch,
br/bootwatch.py, from power on): the game's own entry clears 0x060DC000-0x060FFFFF (0x0600402C-0x06004038: 0x9000
longs from the literal 0x060DC000) at field 714, right after hook_boot (field 690); then the game's start-up init
(0x06007F84, 0x06008124-0x0600813C, called from 0x06004144) writes zeros into 0x060EE900-0x060EEFFF at field 955: an
array of 0x210-byte records at 0x060EE990, 0x060EEBA0, 0x060EEDB0 ... that the game initialises. So both ranges are
game memory that the boot clears, the earlier census (canary laid at the title) could not see it, and the first holds
game structures. A hook loaded by hook_boot cannot live there. The low-RAM ranges 0x0029DC20-0x0029EFFF and
0x002FF200-0x002FFFFF are clean from hook_boot through every dump so far (runs 5-3799: the boot, title, Mission 1
rounds 00-02 with teleports; the run continues through round 13).

The split build itself was done and passed the host tests (sections .cold/.hot/.fast/.slow, hook_boot copying each,
no pool cap, the mailbox at 0x002FFE00; headroom 6.7 KB in total); it is kept as br/home-split-attempt.patch and is
not in the tree. The tree keeps the home at 0x060D0000 with the 768-entry cap (3,972 B free: the 4 KB gate red).

Options for a decision (not built): (a) a second-stage copy after the game's clear: hook_boot copies .cold/.slow, and
patches the entry's `bsr 0x06004330` (0x0600403A, right after the clear, before any load) to a copier in .cold that
copies .hot/.fast from 0.BIN's own load image (past its end, untouched at that point) and then calls 0x06004330; this
still leaves 0x060EE900 holding the game's records (it would need proof that nothing reads them after init); (b) the
low-RAM ranges only (8,672 B) for code and tables plus the bss in the old home below the clear (0x060D0000-...),
which keeps the cap question for that part; (c) keep the single home with the cap.

## Run D (this session)

**Home (user decision 2026-12-16, option 2).** The single home at 0x060D0000 with the 768-entry cap stays
(test_the_hook_fits_its_home: the cap is in, the home above it). The cold code and the patch tables moved to the
low-RAM ranges hook.ld names (.cold 0x0029DC20, .slow 0x002FF200; hook_boot copies each section from past 0.BIN's end,
hook.bin is laid out by load address): the home now has 6,848 B free (release; 6,660 HARNESS). The low-RAM ranges:
the CANARY=1 boot canary (laid from hook_boot) is clean in all 15 dumps of run cny (Linux core, the hook in, from the
boot through rounds 00-0C by the round advance, three teleports a round); the run stopped (no step for 6,000 fields)
right after the advance to round 0D, Mission 2's outro: the known two-player hang, a run D item. br/home-split-attempt.patch stays as reference only.

**The Linux core (beetle-watch build) for the A/B.** A seat pair on it split from run 32 (jA/jC) where the Windows kit's
pair recovered after run 38 (xA/xC): both were the probe's nonce leak below. With it fixed, the Linux pair (lA/lC,
1,800 runs) is equal at every run, as the Windows pair (yA/yC) is; the Linux core runs about four times as fast.

**P2 waits for the intro (the frozen P2).** Symptom: P2 does nothing until its first teleport. Cause (write watch on
P2's state byte, round 00): both players' state byte is set to 0x1D (wait) at the round's set-up (0x06029EC8); the
round program's intro (PRG11 0x0607AC40 places P1, 0x0607AC66 sets 0x0B, the drop-in; the update then 0x0C, 0x0D,
0x00) moves P1 only; nothing ends P2's wait (FFC1F = 02 poked before the round changes nothing: the next write is the
hook's teleport). In one player the partner is never in the field. Fix: when P1 is in the drop-in and P2 still waits,
P2 drops in at P1's drop point (drop_in: its state 0x0B, the game's own landing follows); a round whose intro has no
drop-in joins P2 at P1 once P1 has landed (br_p1_landed). In round 00 P2 also comes beside P1 when P1 has landed: the
intro shuts the entrance door on P2 by its own count (0x0607AF10), and a jump inside it went to the roof. Not played: round
00 again after a game over. Match ids with it: F174B014, for both modems A20FF819. Tests: test_p2_joins_when_p1_has_landed,
test_p1_has_landed_once_out_of_the_waits_and_the_drop_in (+4 mutations), test_p2_comes_beside_p1_after_the_drop_in (+6). Proof (yA/yC, Windows core): both in 0x0B at
run 975 at the drop point, both 0x0D at 1100, both in play at 1150; P2 moves on its own after.

**A warp left P2 behind.** Symptom: after the landing P1 was at x 0x16000000 and P2 stayed at the drop point. Cause
(write watch on P1's x): the area trigger's warp 0x06016846 (by an offset; 0x060168F4: to a point) moves P1 and the
camera; its two-player branch (FFC1F == 2) puts P2 at P1 instead of moving the camera. Fix: both warps' heads jump
through their own P1 literals to warp_a/warp_b: the stock, then P2 (not down) at P1's new place and each camera copy
moved by its own player's move (the stock's camera write lands in the agreed copy only). Test:
test_a_warp_takes_p2_along_and_moves_both_cameras (+3 mutations). Proof: yA at 1150, both at x 0x16000000.

**The probe's nonces reached the game (a split from run 32).** Symptom: the seat pair differed from run 32 (and from
32 to 38 in every earlier A/B). Cause: each console sent its nonce for all 32 probe runs; the ones sent in the last
runs arrive the helper's delay later, after the probe, as game words (0x0366 as P1's buttons in the menus; the rig's
bot sends no nonce, so it split the pair; between two real consoles they would be the same random presses on both).
Fix: the nonce stops going up when the seat is found (the same bundle on every console), and the game sees 0 while
this console's own seat still carries its nonce (at most BR_DRAIN_RUNS = 64, the helper's largest delay 60 + 4). Test:
test_no_nonce_reaches_the_game_after_the_probe (+2 mutations). Proof: yA/yC (Windows core, 1,800 runs, the title to
Mission 1 round 00 with the drop-in and the warp): **0 of 1,799 runs differ**, logicdiff equal at all 5 dumps.

**P2 parity: the game's two-player tests.** Symptom (Bo's limits): P2 does not collect crystals, open doors or land on
some platforms. Cause: the game's touch test 0x060199EE (86 calls in 0.BIN and the round programs: crystals, doors,
pickups) loops over the players from GBR+0x18 down to 0 (*0x060FB064 + 4 x index); GBR+0x18 is 0 in a mission and
only the Versus arena's set-up 0x0601D868 sets 1; the area triggers 0x06016BAC and the area window 0x06018620 also take
P2 only when it is 1. Fix: in a session, in play, GBR+0x18 = 1 each step. The touching player's pickup lands in its own
block 0x28 apart (0x0603C902: P2's crystals at 0x060FFE90, block 0x060FFE78), not the hit's P2 block 0x060FFE80, so the
team pool reads P2's pickup count from that block when it moved and mirrors the pool to all three counts. Tests:
test_the_game_knows_two_players_in_play (+2 mutations). Proof (round 01, P2 held on a crystal for 9 runs while P1 is
three crystal radii away): the crystal's handler goes to the pickup 0x0603C8D4 at run 2692 (write watch: the touch
index +0x1E = 1), the team pool 0 -> 2 on all three counts (p14). Seat pair (qA/qC, Linux core, 3,000 runs to round 01):
0 of 2,999 runs differ. Doors and platforms: not yet shown one by one (open).

**The rig's "never armed".** A disc whose hook is not the build-harness the rig reads (the hook's S and mailbox) never
arms: the rig now says so and takes --bdir for another build; on the write-watch core it also samples both CPUs' PC.

**The survivor of model 0x1B: it ran near the cameras only.** Symptom: P1 rescues it (s1c), P2 alone at it never
does: its object is never written (write watch over its node). Cause: its handler 0x060389A0 runs only when the object
is "near the camera" (0x06019A4C, radius 0x0400; the hook's near_a: near either camera); in that part of round 01 the
camera is a room camera (mode 3: anchored at 0x15A6/0x6DC0/0x6EA0, both copies at x 0x15A99EB5 while P2 stands at x
0x1A20), so neither camera is near the survivor beside P2 (s1g dumps). The other survivor, near the room, rescues for
P2 (pR7). Rejected first hypothesis: the area window's second pass for P2 (the survivor's object never ran either way).
Fix: near_a's test is "near either camera or either player" (near_cell[2..3] = P1's and P2's objects). Test:
test_objects_run_near_either_players_camera (+1 mutation). Proof: P2 alone at it with 25 crystals rescues it (s1h:
the game's count 1, crystals 25 -> 15); seat pair rA/rC (3,300 runs to round 01): 0 of 3,299 runs differ.

**Doors and platforms (not yet proven).** No coloured door (type 0x51 in Bo's list at 0x060B1390) is in the rounds
reached (that list's type byte over rounds 00-0C and 11: no 0x51); the map-array write watch over rounds 00-06 (wd)
names the code that changes map cells (0x06017A78, a falling object's; 0x0603B328, 0x0603BEF6), none of them a door
touched by a player. Next: a route to a door and to a moving platform (Mission 2's elevators, PRG21), then a P2-alone
run at each.

**Movies (design, not built).** In a movie (scene 0x10) the game's main loop calls the movie's frame function
0x06078120 each frame (PC samples during the intro movie: 0x0607815E, its wait for VDP's vblank): it steps the frame
count GBR+0x0C, runs the three object lists (0x0600EA58 on 0x060FFFA0/A8/B0) and the stream (0x06078A70, whose 0 ends
the movie). So a movie is simulation: a console that skips or ends its stream at another frame than its partner has a
different frame count and object state after it. Plan (Cho Aniki's recipe): in a session, each movie frame is a run
(a step at 0x06078120's call), the skip is either seat's Start from that run's bundle, and the movie ends at the run
whose bundle says every seat's stream has ended (a pad bit, as the voice lines do).

## Run E (2026-12-17)

All rig runs below: the Linux Beetle core (kitlx, brrig image), HARNESS discs from the clean source, emulator tier.
"Seat pair" = this console as seat 0 (A) and as seat 1 (C) with the same scripted partner; `firstdiff.py` compares
their per-run logic hashes (BR_LOGIC less BR_NOISE and br_dyn_noise) at every held run.

### Movies: the design revised by measurement

**The movie's frame is not a frame (measured this session, `movrate.py`, the stock disc offline, boot intro):** the
scene loop called 0x06078120 27,573 times over 1,244 fields (1 to 252 calls a field); GBR+0xC went 275 -> 15,612 in
the 90 fields before the stream started. Cause (static, MOV.BIN at 0x06078000): 0x06078152 `tst r0,r0 / bt` returns at
once when the stream step 0x06078A70 has no new picture, and the start task 0x060782C0 counts a word of 0x3C00 per
call. "Each movie frame is a lockstep run" would be thousands of runs and still timing-dependent, so the recipe is Cho
Aniki's (the skill's synced-skip recipe):
- scene 0x10's stub literal 0x06048EB8 (its sole literal; MOV.BIN's entry word 0x06078004) -> hook_movie (sess32);
- at most one run a field (the field counted in hook_parse, which the movie's own VBlank 0x060785AC reaches through
  the pad step), only when its bundle is in, never a wait; the run's word reaches ONE call: Start alone from either
  seat's new press (br_movie_word), as P1's word the skip test 0x060781E8 reads; the next spins see none;
- the frame count by the run (0x0607812A `add #1` -> `add #0` each time MOV.BIN loads, stock-checked; +1 per run);
- a console whose movie is over (its teardown 0x0607840C set the next scene) steps on with SYNC up until the run
  whose bundle has every seat SYNC or ABSENT (br_movie_over), so every console leaves at one run;
- the stock frame is called through cam_call: it writes r8-r10 and saves none (0x06078156, 0x0607816C, 0x06078174).
  The first build called it directly and lost S and G's registers: a disarm right after the movie (write watch on
  S.seats: the store from disarm at run 3445; fixed, test + mutation).
- The movie's buffer overwrote the hook's cold code: movdiff.py (stock, offline, the whole intro movie, 5,141 fields)
  low RAM changes 0x00200000-0x002A65FF (2,662 of 4,096 blocks; equal-value writes unseen); the cold code then at
  0x0029DC20 was 957 of 1,556 bytes changed at the crash (mn0: master in the BIOS exception loop 0x06000956, PR
  0x060D0F34 = hook_parse's call of rtc()). The cold code moved after the tables at 0x002FF608 (hook.ld); the top
  range 0x002A6600-0x002FFFFF was unchanged over the intro movie, and 0x002FF200-0x002FFFFF over movie 1 and Mission
  2's start (k00 1499 vs 1800: 0 bytes).

**The attract held:** RED first: a session idling at the title (run idle0, `--idle`) went to scene 6/7 (the attract
demo) at run 653. Cause (write watch on GBR+0x49 and GBR+0): PRGTTL's "press Start" task 0x06079AAC counts 572
frames, then `mov #-1,r8; bra 0x06079B30` (0x060FEF58 = 0xFF, the demo's round, scene 6). Fix: its `bf` at 0x06079AB2
(8B02) becomes `bra` (A002) at every title wait in a session (stock-checked; its delay slot's r8 = -1 is read only on
the demo path). Retail check: MOV.BIN's and PRGTTL.BIN's entry words and stock words against the clean disc's PRS
overlays (test_every_overlay_stock_word_matches_retail).

**Proofs (seat pairs, the rig's movie = Mission 1's end as PRG13 0x060786D8 does it: round 05, Mission 2 next, movie
1, scene 0x0F; HARNESS MB+0x171):**
- k00/k01: seat 0 presses Start at run 1700 inside the movie: both left it at run 1729; **0 of 1,857 runs differ (runs
  1-2042)**; logicdiff at 1800 (Mission 2, after the movie) 0 bytes.
- a0/a1 (campaign A): the movie played to its natural end; both left at run 3946; **0 of 2,056 runs differ (runs
  1-3958)**. Caveat found after: the rig's partner was a bench seat, which the helper relay (sbhelper LsRelay.emit:
  "a console waits at a sync point: every port with no console ... is there too") makes SYNC with the console, so each
  run's partner ended with that console; both consoles' natural ends fell on the same run here. n0/n1 (no skip, the
  same model) left at 3441 and 3438 and differed from 3448; k10/k11 (seat 1's skip) at 1729 and 1730 (63 runs
  differ): the model, not the hook (k3's bundle trace: both pads SYNC at 1735, the partner's forced by the relay).
  The rig now makes the partner a console (`--br-movie-end` sets relay.consoles {0, 1}, as Radiant Silvergun's attract
  test does) and it sends SYNC from the given run.
- **k40/k41 (seat 1 presses Start at run 1700; the partner a console whose movie is over from run 1760):** each
  console's movie ended on its own (scene 0A at 1729 and 1730), both left the movie at run 1761 together; **0 of 1,589
  runs differ (1-1799)**; logicdiff at 1780 0 bytes.
- After the rig's trigger the game showed a screen whose task 0x06047D38 takes B (the bot fires) as "back to the
  title" (scene 0 at run 3512 in m3/n runs, write watch: the delayed scene task 0x060488B4 created there): the rig's
  route (the real path goes through the mail and base ship), the same on both seats.
- a0/a1 stopped at run 3959 (both, the same run): the master in the BIOS exception loop, PR 0x060346CE (the model
  shading). That route started Mission 2 from round 0A (after the outro skip), which the game never does; open, not
  root-caused.

### The home

- hook.ld: `.slow` 0x002FF200, then `.cold` (0x002FF608-0x002FFF84 now, incl. ls_bup, hook_bup_init, vs_hurt); the
  first cold home 0x0029DC20 is in the movies' buffer (above).
- The rig's mailbox 0x060D3400-0x060D35FF is reserved only in HARNESS builds (`.mbox`); release `_bss_max` 0x060D3600,
  then 512 B of margin to the object pool. Release headroom **4,416 B** (test_the_hook_fits_its_home >= 4,096),
  met by a gate change: to the old ceiling 0x060D3400 it is 3,904 B (red); the span 0x060D3400-0x060D35FF is
  canary-clean and only HARNESS builds use it.
- homecheck.py now checks the low-RAM sections too: intact in all a0/a1 dumps (6), the pool's last entry 0x060CE4D0.

### Doors and the lift (P2 parity)

Static root causes (0.BIN, measured this session):
- A door (init 0x06039EAC, 13 type entries; handler 0x06039F8C, state table 0x0603B22C by row) opens in state 0
  through 0x0603B376: the touch test 0x060199EE (both players since GBR+0x18 = 1) leaves the touching player's object
  in r9, then the facing check read **P1's** heading (`mov.l 0x0603B3F0 (=0x060FB064),r4; mov.l @r4,r4`): P2 alone at
  0x80-0xC0 from the door opened it only if P1 happened to face it. Fix: `mov r9,r4; nop` (always-on: in one player
  r9 is P1, as stock). It is in bo[] (always on, offline single player included), unproven dynamically.
- Its second kind (word +0x16 != 0) tests P1 alone with the box test 0x0603C192 (literal 0x0603B434): box_either tests
  P2 too in a session.
- The lift (row 3's ride step 0x0603A92C, its state table word 0x0603B298) moves itself, P1 and the camera by a step a
  call (to round 02 at its end): lift_a takes P2 along as the warps do.
- Coloured doors (row 2, first state 0x0603A9C4) open on a colour flag, no player test.
Dynamic proof: **not done.** Door objects found in the 520 play dumps on disk (rounds 00-0C, 11): 2, both coloured
(round 02 at 15E0/6FE0/6FA0 and round 0B, colour 8); no plain door or lift was near any scripted route, and no route
to one was found within this run. Gate open: the tests are source checks + mutations only.

### Mission 2's outro (the plan's "round 0D")

- The outro is **round 0E**: PRG23 0x0607B698 sets round 0x0E at Mission 2's end (then scene 6). No code stores 0x0D
  (round writers: 0.BIN 0x060040D2 (0), 0x0601C994 (the checkpoint's), 0x0601C9EA (copy), 0x0603A938 (2), 0x06047D22
  (the demo table); overlays: PRG13 05, PRG23 0E, PRG33 0F, PRG41 12, PRG43 00, PRGTR 00, BSHIP and PRGTTL from
  tables); the census's 0D was the rig forcing a round the game never enters.
- Reproduced **without the hook**: the probe disc (Bo's words in 0.BIN, no hook) with 0E not skipped, two pads, the
  game's round advance to 0E (outro_off.py): the master entered the BIOS exception loop at field 3281 as the outro
  ended (round byte already 0A), PR 0x06012696; with the hook offline the same at field 3282, PR 0x06031EB4; in a
  session (o0e) at run 2137, stacked PC 0x06012620 (`mac.l @r8+,@r3+` in the transform 0x06012610 called by the
  model draw 0x0601266A <- 0x06031F26). The dolphin ride itself plays (o0e/stuck.png). Cause beyond the draw of a
  model with a bad vertex pointer at the outro's end: not found.
- Decision: **skipped on both** as Bo does (0E -> 0A, his words in bo[]). Proof: campaign A, the round advance to 0E
  at run 1200: both seats to scene 6 at 1200 and 7 at 1201 in round 0A, 0 differing runs.

### Exits, the Lite path's clock

- Every SYS_EXECDMP site (5 literals in 0.BIN, 0 in the 15 overlays) -> &exit_vec -> ls_sysres in a session (sess32).
- lsnet.h: LS_LITE_PREP() before the Lite stub (opt-in, shared tests + prove_fail updated, 0 survived); BR defines it
  as SYS_CHGSYSCK(0) (*0x06000320, as Aether's launcher does, menu/launcher/lmain.c:306, relaunch.h:46).

### Versus

- **Entry (the game's own):** scene 0x18's stub 0x060490C8 runs PRGTTL's entry word 6 (0x0607A2AE): FFC1F = 2, scene
  5 (PRGTTL's two-player setup); the character select's end 0x0607A95E then takes round 04 (the arena) when FFC1F ==
  2. Nothing in retail sets scene 0x18 (the scene-change callers' r7 census: no 0x18). Run vx (the rig's scene 0x18 at
  the title, HARNESS MB+0x172): "CHOOSE YOUR PLAYER" (Shou), then the arena with the game's own two-player HUD
  (PLAYER1 / TIME / PLAYER2, 3 crystals each).
- **Hits:** the arena's shots go through the second hurt 0x0602FFFC (vx2 write watch: P2's crystals 3 -> 0 at run 565
  and P1's at 829 from 0x0602FF62, PR 0x0603002A); both hurts' heads jump to a thunk that counts a hit on the hurt
  player's seat (its control byte 2 bit 0x80) unless the stock returns at once (state 0x11/0x12, a scene change).
  br_vs.h (unchanged) counts, decides the winner (3-3 on one step goes to the next hit), shows it 3 s (60 steps), then
  every console leaves (ls_sysres) at the same run. No team rules and no game over in the arena.
- **Winner text:** the game has none (0 of WIN/LOSE/VICTORY/VERSUS in 0.BIN and the 15 overlays); "PLAYER 1 WINS!" /
  "PLAYER 2 WINS!" printed with the game's own text print 0x0600F87C (the debug screens' and the game over's).
- **Campaign B (seat pair b20/b21, the host's save on both, scene 0x18 at the title, the arena from run 484, the rig's
  test hits on seat 1 at 600 and 700 through the game's own hurt plus the arena's own shots):** "PLAYER 1 WINS!" on
  both screens from run ~702 (screenshots b0/b1 runs 710-760), then both consoles left at run 762 (the rig's stop
  screen, no guard planted); **0 of 761 runs differ (1-761)**; logicdiff at 140, 590, 720: 0 bytes. (The first pair
  b0/b1 differed only in two bytes now named: the save's "own" 0x060F8806 and the BIOS BUP library's work
  0x060AD000-0x060AD7FF, which only the host's write-back touches; 3 literals, the next user 0x060AD800.)
- The arena's camera: both screens show the arena's own fixed view (the game's two-player mode); no per-console camera
  in Versus (closest existing behaviour: the game's own).
- Open (decision for the user): how players pick Versus online. Retail never enters scene 0x18; the rig used its
  HARNESS trigger. A real entry needs a choice (a title-screen combo, or the room) and R11 if it touches the room.

### The host's save

- ls_bup (lssave.h) through the BUP wrappers' one literal 0x060616B4 (BUP_VECTOR) and BUP_Init's 0x06061494, as Blast
  Chamber's; the save B_RANGERS__ (0x740 bytes, 0x060079CA). The switchboard leaves it at 0x060FE000 (`--save
  B_RANGERS__:060FE000:76C`); the game's entry clears 0x060DC000-0x060FFFFF after hook_boot, so hook_boot stages it at
  0x060CF000 (the polygon pool's top, rebuilt only in play) and the first BUP init moves it to 0x060F8800-0x060F8F6B
  (all zero and unchanged across movie 1 and Mission 2's start, k00 1499 vs 1800; census8's canary over the title and
  10 rounds).
- Campaign B: the host's image (SAV1 + BupDir + the 1,856 bytes the game itself wrote in run k00's backup RAM) on seat
  0 (own 1) and seat 1 (own 0): at run 140 both consoles' save buffer 0x060EE230 equals the save's data (1,856 of
  1,856 bytes); LS_SAVE at 0x060F8800 holds SAV1, len 1,856; the pair equal (above).
- **Everything open in a fresh save (2026-12-26).** 0.BIN's 0x06007F76 empties a slot (528 bytes; the working copy at
  0x060EE000, three in the save), at the start and at DELETE. mkbr.py rewrites it in place (FRESH_SLOT): it empties the slot
  and stores 0x05000100 at +0x1F4: byte +0x1F4 = 5, all missions done, which the staff roll stores (PRGSTF 0x06078028), and
  +0x1F6 = 1, the sub-game, which a mail opens (MAIL 0x06078B1C). MODE SELECT then has STORY MODE, OPTIONS, MAIL, SUB-GAME
  and VS MODE, the mission menu the training, Missions 1-4 and the password, OPTIONS every piece of music. As after the
  credits, a mission's roster is drawn anew each time (0x0600869C, a generator seeded by the session). MAIL without a mail
  says NO MAIL. A save made before keeps what it has. Emulator, two consoles without a save: Mission 2 from the menu, 3,700
  steps, and the sub-game, 2,300, equal. The next disc's match id is C0392131.
- **Its own online save (v0.5, Rudger's finding on #15).** The disc used the retail file name, so a session read
  the host's B_RANGERS__ and wrote it back. mkbr.py now renames 0.BIN's one BUP name (0x060560EC, `B_RANGERS__` ->
  `BRANGERS_ON`, onlinesave.rename; its 4 literals 0x0600782C/0x06007920/0x06007A48/0x06007C74 are all in 0.BIN's save
  routines; 0 in the 15 unpacked overlays and every other file of the disc) in every hook build, and the switchboard
  stages the host's BRANGERS_ON (`--save BRANGERS_ON:060FE000:740`). A session never reads or writes B_RANGERS__; the
  host's save at results goes to its BRANGERS_ON, a seat's backup RAM is never written; a host with no BRANGERS_ON
  starts a fresh save (first game Mission 1, above). The disc keeps its own save offline too.
  Tests: test_br Save,
  Retail (the hook build's 0.BIN differs from retail only in those 11 bytes); prove_fail SAVE_MUTATIONS.
  Rig (emulator tier, kitpc core, seat pair rl0/rl1, 3,652 runs: Mission 1, its end and results' save, MODE SELECT,
  VS MODE, the arena, a test hit, A+B+C+Start): the host (own 1) and seat (own 0) given BRANGERS_ON images and backup
  RAM holding a retail B_RANGERS__ and a BRANGERS_ON each. Host: BRANGERS_ON rewritten by the game's save (data md5
  3b03d41a -> ec095a5b), its B_RANGERS__ unchanged (ee08ee29); seat: backup RAM byte for byte as before (md5
  ba0bcc72). Logic hashes equal at 3,535 of 3,535 runs.
- **The release layout's pair (Rudger's request on 6c4f4f1).** The rig build rl is the HARNESS hook with the
  release's POOL_CAP 0x060CFBE8 and .hbss 0x060CFC00-0x060CFED7 (igr_h, S at 0x060CFD98, as the release hook.sym), the
  rig's mailbox moved to 0x06001400-0x0600157F (zero in all 155 dumps of 29 earlier rig runs; LS_MB from the hook's
  own `_ls_rig_mb`); the home's other addresses move with the rig's code as in every HARNESS build. Run rl0/rl1
  (above): 0 of 3,535 runs differ; pool thunks 321,524 / 335,398 entries tried, 0 dropped; the highest entry end tried
  0x060CE080 (seat 0) / 0x060CDFA8 (seat 1), 7 KB under the cap; pads_checked 3,650, up_bad 0, naks 0 on both.

### Leaves and the three launches (single runs, seat 0)

| Run | Scene at the leave | What sits at 0x060003C0 | Result |
|---|---|---|---|
| Lt | title (A+B+C+Start at 120) | the Lite mark + the switchboard's stub (sb/igrkeep.c, 56 B) | the console restarted (S.run 121 -> 0): SYS_CHGSYSCK(0), then the stub's SYSRES rebooted the disc |
| Lg | Mission 1 play (1000) | an Aether guard stand-in (SYS_EXECDMP's cell at it) | the guard ran ("GUAR" at 0x060003F8), steps stopped at 1002 |
| Lm | the movie (1600) | the guard stand-in | the guard ran, steps stopped at 1601 (the movie's VBlank reaches hook_parse) |
| Lv | Versus (600) | the guard stand-in | the guard ran, steps stopped at 602 |

In Game Reset on and off are the same launch for the hook (lsnet checks SYS_EXECDMP's cell, then the Lite mark; the
seal is Aether's). Not reached in the rig: cutscene, mail and results scenes (no mission completed); the room and seat
after the reboot (the helper's side; hardware with the user).

### Release disc and proof (Task 3, in this clone only)

- Wiring (the clone; the main session publishes from RECIPE.md): mkaether DISPLAY_NAMES/AETHER_READY/AETHER_LITE
  SBBR; mkonline GAMES SBBR (`--mailbox 06003FFC --save B_RANGERS__:060FE000:740`), TITLES "BURNING RANGERS",
  MATCH_IDS pinned; sbhelper ROOM_GAMES ("BURNING RANGERS", 2, K_LOCKSTEP, 2, 6) and ROOM_GAME_IDS; games.json's entry
  from mkmanifest.read (the whole-release manifest needs every disc); the feed entry by `mkaether make` (untested,
  v0.1, "Initial Release"), `ready`, `check`: OK.
- **Match id F1B4D0BA; target Track 01 md5 c3bd4c40a2314ced6213613df3bdb0e3** (hook as of commit 56476d17; this
  clone's switchboard build, sb/build.sh with scratchpad/saturn-libs: its linktest disc fails its RAM check (0x06070048
  past 0x06070000), the switchboard image builds; a different switchboard build gives a different md5 and id, read
  them off the published build).
- release-proof.sh (a copy, br/release-proof-docker.sh, with four fixes to the script, not the port): tests and
  mutations in the py312cc container (the host has no cc: 42 tests skip, the cc mutations "survive"); a `ls` under
  pipefail for the Track 01 name; vmcm published from the clone's manager to a Windows path (the original publishes
  from W:\OpenMenuSatiator\manager and, with path conversion off, wrote to W:\c\...: that stray folder was removed;
  the manager's ignored bin/obj outputs there were written, git status clean); ubuntu:24.04 has no libicu
  (DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1); the kept patch is named by its sha256 (AetherFeed.PatchDir). Result: every
  gate PASS: source = Redump, hook build, 84 tests, 135 + 8 mutations 0 survived, the release disc, the feed and its
  check, **vmcm make-online offline with no boot library: Track 01 = the target**; the made disc's ISO root holds `0`
  (LOADER), BR, BRINFO, BRIP.BIN, FLD_KNL.BIN, XBAND/{DRAMDB.BIN, XBAND.BIN, XBAND.DAT}, XBMAP.BIN.

## Desync audit D1-D29 (gate 3)

Status words: **fixed** (the hook makes it the same on every console; a test or the A/B shows it), **covered** (the
stock game is already the same on every console here, with the evidence), **named** (differs per console, shown not to
reach the game state, the writer named), **open** (not done in this run; who does it). Denominators are the searches
stated; "the A/B" is gate 2 below (Mission 1, three rounds).

| | Status | Evidence and denominator |
|---|---|---|
| D1 | fixed (emulator tier) | The session's save through ls_bup (Run E, The host's save): both consoles' save buffers equal the host's save after the boot's load (campaign B); the NiGHTS save the save routine also reads is absent on every console in a session (ls_bup: one device, the session's file alone). Original census: 1 save routine (0x060079CA), 9 call sites over 0.BIN and 4 overlays |
| D2 | fixed | The voice line's end (0x0604BDE2: 11 literals in 0.BIN; the PRGTTL, MAIL, MOV and PRG41 images repeat 0.BIN's) and its position poll (0x0604BE0C: 1 literal, 0x0601D63C, the navigator's next line) are the session's (above; host tests + mutations). No CD-DA music: the disc's only audio track is the CAUTION track |
| D3 | covered / open | Loads are synchronous (0x06005C70 loops 0x06005EEE to completion; 23 literal sites in 0.BIN, 0 calls of the queue functions outside it). The stream status 0x06060338 has 6 callers: the voice polls above; the rest open |
| D4 | n/a | No SGL (1 of the FLIRT libraries' functions named in 0.BIN, Task 1): no slRandom in a frame call |
| D5 | fixed | VBlank-In's RNG call (1 literal, 0x0600657C) and its two field-count increments are off in a session; no other generator is called from the interrupt handlers (0x06008A96: 53 literals, 0 in 0x0600652C-0x06006C25; 0x0604A2D0/0x0604A300: 45, 0) |
| D6 | fixed | Arming seeds the RNG from the session seed, restarts the second generator, seeds the third; the clock that seeds the rounds' generators is the session's (all three: source tests + mutations) |
| D7 | fixed | Field counts by step (GBR+0x228: 1 game reader; 0x30C: 2; opcode census of 0.BIN and 14 overlays); GBR+0x22 read only in 4 handler sites; frame count GBR+0xC zeroed at arming |
| D8 | fixed | The parser runs in VBlank-In; in a session its type/held/edge tables are overwritten with the run's words after it, and each step writes the game words and records itself. Its raw pad words (0x060FEFC2-E5) stay this console's (named noise: read only by the parser and the pad tables' set-up, literals 0x06007148-0x06007150, 0x06007460/64, 0x060076A4/A8) |
| D9 | covered | The input step's clears (0x0601E0E6-0x0601E100) act on the session's words, the same on both |
| D10 | fixed | Every read of the game words GBR+0x5C-0x6B (60 in 0.BIN, run A's census) is fed by the session; the pad records' type is digital on both. The movie program's own poll (MOV.BIN 0x06078638) keeps local pads: Task 6 |
| D11 | covered | The frame wait's 9 calls in 0.BIN (7 literals) and 6 in the overlays are each classified (step or load); MOV, MAIL, PRGTR and the round programs call no frame wait (opcode scan of 14 unpacked overlays). MAIL's and MOV's own loops: Task 6 |
| D12 | named | The fade loops (0x0600EFE0: 8 passes of 0x0600EFC0) and the loads' waits run without a step; their counts are fixed or per-console load time, and no pad is read in them |
| D13 | fixed | SMPC's clock (seeds) is the session's; the title's idle timer (PRGTTL 0x06079AAC) never expires in a session (Run E): no attract demo or movie online |
| D14 | covered | Loads follow the scenes, the same on both (the A/B's scene changes at equal runs) |
| D15 | fixed (emulator tier) | The save (and the password/roster it carries) is the host's on every console (D1); the date the save routine writes is the session's clock (rtc()) |
| D16 | covered | No checksum-gated reload found: the round advance reloads by scene (static; the A/B's round advances equal) |
| D17 | named | The object pool's allocation failure path not audited; named risk |
| D18 | covered | Arming at the intro movie, after each console's own logos |
| D19 | fixed (emulator tier) | Movies: at most one run a field, the skip from either seat's Start, the exit synced (Run E, Movies; seat pairs k00/k01, a0/a1, k40/k41: 0 differing runs) |
| D20 | fixed (emulator tier) | Every SYS_EXECDMP literal (5 in 0.BIN, 0 in the 15 overlays) is a leave in a session (ls_sysres); leaves from the title, play, a movie and Versus shown (Run E, Leaves) |
| D21 | covered | Two players on both by Bo's debug word (bo[]); P2 is a player (control mode 0) on both |
| D22 | covered | The HARNESS build fits the same home (hook.ld asserts; test_br) |
| D23 | covered | The step's wait (ls_wait) runs in the frame wait, interrupts open; hook_parse (VBlank-In) never waits |
| D24 | fixed | Game routines are called through volatile pointers (CALL, voice_stat) |
| D25 | covered | -mhitachi; the wait, camera and player entries save MACH/MACL around C (hook.lst: sts.l mach/macl in each) |
| D26 | covered | One step per game frame; every phase 3 fields a frame (FFC02 written once) |
| D27 | n/a | The helper's no-show handles a late console (lsnet); no XBOpenSession here |
| D28 | **fixed (emulator tier)** | The agreed camera for every reader but the view readers (above); the seat and timing pairs equal outside the named noise at every dump through run 10,000 (Mission 1 rounds 00-02, the Versus arena 04, Mission 2 rounds 05-06); the shading-table blink named with its writer (write watch). The full three-console A/B runs once more at the end of the remaining work (user instruction) |
| D29 | open | The divider users (0x0602638C's square root, 0x0601D686's /23) are not audited for a zero divisor; named risk |

## Tests (this run)

- `test_br.py` + `test_br_logic.py`: **52 tests, OK** (BR_CUE = the clean copy; run in
  the py312cc container, which has the host cc). This session added: the death hook, the team step and pool, near
  either camera, seen from either camera, the area window's P1 copy, a cell outside the map is a wall, the talking
  model's clock, no PC-relative load in a branch's delay slot (a scan of hook.lst: the line-of-sight thunk's hang at
  run 808 was one).
- `prove_fail.py`: **76 mutations, 0 survived**.
- Builds: `build.sh` (switchboard-build image) exit 0, release text2 7,008 B and HARNESS 7,176 B of 13,312;
  `mkbr.py --plain` harness disc Track 01 md5 33f02ed14b37f5f48b8a94d7a25d75ce (hplain5; changes with every build).

### Team rules: the scripted proof (run tT2, HARNESS test hits through the game's own hurt 0x0602FD94)

Pokes and hits by run: crystals 0 at 1100, hurt seat 1 at 1110, P1's count 25 at 1130, hurt seat 0 at 1300 and seat 1
at 1310. Seat 1 went down at 1111 (its pad zeroed: frozen), respawned at P1 at 1171 (60 steps), the pool 25 -> 15;
both down at 1310 gave the game's own game over (GBR+0x49 at 1311, scene 0x0B at 1360 after its fade), the team rules
stopped (G.over); the pool mirrored to both counts throughout. Not done: **br_rescue is not wired** (the game credits
every stat to P1's block 0x060FFE50: P2's block 0x060FFE80 held only the mirrored crystals over the 13 dumps of the A
run; which stat is the rescue count, and which seat made a rescue, are not located); the other two deaths (a fall
0x0601DE04, out of bounds 0x0603D1D4) are P1's only.

### The hook's home vs the polygon pool (the user's decision: move the hook, no cap)

No home proven free by census and canary with >= 4 KB headroom exists. The hook needs text2 7,008 B (HARNESS 7,176)
+ about 1,072 B of bss + 4 KB = about 12.2 KB. Canary-clean holes (census8, the canary unchanged over the title, M1,
rounds 01, 02, 04, 05, 08, 0A, 0C, 0F, 11): 0x060EE900-0x060EFFFF (5,888 B), 0x060F8800-0x060F8FFF (2 KB); low RAM
0x0029DA00-0x0029EFFF (5.6 KB) and 0x002FF200-0x002FFFFF (3.5 KB), passive census only. The uncapped pool's real
maximum is not bounded below 0x060D0000 without the frustum: the window table 0x06034B7C allows 3,564 cells (pool end
0x060E0620) and the per-round bound from non-empty cells per window (probe/poolmax.py, no frustum, +-4 pitch) passes
768 entries in most rounds and passes 0x060D3800, where the object pool starts (round 00 2,004, 01 1,763, 08 2,426:
end 0x060D9B70, 10 1,917), so the stock game itself relies on frustum culling; the highest entry observed over every
dump is 0x060CF910. The cap stays only until the coordinator and the user decide.

## Open (run C's end; superseded by "Open (Run E's end)" below)

1. **Gate 2 is red on one item**: the low-RAM texture blink (writer not identified); everything else in the
   simulation is equal through run 8,000 (Mission 1, rounds 00-02). A second mission was not reached.
2. **The camera readers (the pattern)**: 155 of 168 direct camera readers are unclassified. Proposed inversion,
   for the coordinator's go before any build: the camera object holds an agreed camera (seat 0's copy, the same on
   every console) for the whole step, and only an enumerated set of view readers (the projection 0x060099C4/0x06009F5C,
   the map's draw and pool 0x06034A64/0x06037690, the sky 0x060102F0, the sound volume 0x0600F782, the view matrix the
   camera handler leaves) gets this console's camera; the "either player" rules (wake, line of sight) stay. A missed
   view reader is then a wrong picture on one screen, not a desync.
3. **The hook's home**: none proven free (above); the cap stays until decided.
4. **Team rules**: br_rescue and the fall/out-of-bounds deaths (above).
5. **Named noise without a writer**: the accumulator 0x060FFECC (30 literal uses of its base 0x060FFEB0 in 0.BIN:
   none stores at +0x1C; no GBR+0x2CC access in decoded code), the colour tables 0x060A5000-0x060A9FFF and
   0x060B0000-0x060C6FFF (VDP1 gouraud colours are written straight to VRAM by 0x060180AC; the work-RAM tables' writer
   not identified). The map array itself (0x060AC020-0x060B7A20 in round 01) overlaps the second range: its tail is
   masked from the hash (equal in every dump, so not a hidden split, but a coverage gap).
6. **Census coverage** (M6/M9): mail, base ship, staff roll, movies by scene index and round 0D never reached.
7. **The online-disc layout was built, never booted.**
8. **Not done in this run**: the partner arrow; movies, cutscenes and the attract demo (Task 6); every exit as a leave,
   the host's save, Lite (Task 7); run D (Versus, P2 parity) has not started.

## Open (Run E's end)

1. **Doors and the lift, P2 alone:** root causes and fixes are static only (Run E, Doors); 0 plain doors and 0 lifts
   in the 520 play dumps on disk (2 coloured doors); no scripted route reaches one yet.
2. **Mission 2's outro (round 0E):** skipped on both (Bo's words); the two-player crash at its end is the game's own
   (reproduced hook-free); its cause past the model draw's bad vertex pointer is not found.
3. **Versus entry (a decision for the user):** the game's own two-player path is scene 0x18; retail never enters it.
   The rig enters it with a HARNESS trigger. A player-facing entry needs a choice (and R11 if the room carries it).
4. Versus shows the arena's own fixed camera on both consoles (the game's two-player mode), not a camera per console.
5. The rig's Mission-1-end trigger from round 0A stops both consoles at run 3959 in the model shading (PR 0x060346CE):
   a route the game never takes; not root-caused.
6. Leaves not reached in the rig: cutscenes, mail, results (no mission completed). The room and seat after a Lite
   reboot are the helper's side (hardware with the user).
7. lsnet.h's LS_LITE_PREP is a shared change (opt-in; the shared tests and prove_fail updated): Rudger's review.
8. Movie pacing on hardware: runs at most one a field while bundles arrive; how a movie plays on two real Saturns is
   untested.
9. Named noise without a reader: the BIOS BUP work 0x060AD000-0x060AD7FF and the save's own flag (campaign B).

## After Run E: the stopped A/B, the VS MODE entry, the arena camera, door placements (2026-12-17)

- The three-console A/B (fA, fB slowed, fC) was stopped at runs 10,001 / 11,844 / 10,001 on the coordinator's
  instruction (it runs once, last, on the final hook); it is not a result.
- **Menus seen in a session (run menu/menu2, shots every 5-25 runs):** DATA SELECT -> MODE SELECT (STORY MODE /
  OPTIONS / MAIL) -> Story -> CHOOSE YOUR PLAYER (scene 05) -> the mission. A fresh save shows **no training item**:
  the training slot is in PRGTTL's mission menu task 0x0607ABD4 (cursor -> round by table 0x0607ADD8 = 03 00 05 0A
  0F 00: training, Missions 1-4; then scene 0x0C), which this route never showed. The game's own two-player path
  (scene 0x18 -> FFC1F = 2 -> scene 05 -> CHOOSE YOUR PLAYER -> round 04 at 0x0607A95E) goes through the same
  character select. The menu task's handler is set from 2 PRGTTL literals (0x0607ABC4, 0x0607CE30). The prototype's
  PRGTTL (21,696 B unpacked) has no VS text either (strings: START STAGE, PLAYER NAME, CONTINUE?, as retail).
- **Per-console camera in the arena (estimate, read-only):** in round 04 the game's camera object runs mode 0x0C (byte
  0; missions 0x07) with target slot 0: a fixed two-player framing. hook_cam already simulates both cameras; giving
  each console its own player means, when G.vs_on, the follow mode (0x07) and target 0/4 in each copy and the agreed
  copy for the simulation as in co-op. Size: one small hook change (tens of bytes), one seat pair with screenshots.
  Unknowns: whether the follow mode behaves in the arena's geometry (round 04's camera query entry exists, table
  0x0601A5DC), and the controls change from the fixed view's to each player's own camera.
- **Door placements (16-byte records in low RAM from 0x0023E000; byte 0 the type; door types from the type table
  0x06018A30 (init at +12 = 0x06039EAC): 03 04 3D 4B 4C 4D 4E 50 51 57 58):** round 00: 4B at 15E0/6FE0/6820,
  15E0/6FE0/6520, 15E0/6EE0/62A0; 4E at 17E0/6FE0/64A0, 1AA0/6EE0/66A0. Round 01: 04 x9, 51 x4, 50, 57 at
  15E0/6FE0/5820. Round 02: 50 at 15E0/6FE0/6FA0 (coloured, row 2), 4B at 15E0/6FE0/6E60 and 6960, 04 at
  1720/6FE0/6D60. Mission 2: round 05 4C x2; round 06 04 x6, 4B, 03, 4D, 4E; round 07 03, 4E, 4B x3, 4C. These are the
  routes' targets for the P2-alone proof (not run yet).

## VS MODE and the arena camera (2026-12-17, the user's decisions)

- **The game's own VS MODE row.** MODE SELECT (PRGTTL task 0x06079F80) has five rows in its tables: STORY MODE (scene
  05), OPTIONS (13), MAIL (14), SUB-GAME (16) and VS MODE (18, the game's own two-player path), each with its art
  (row tables 0x0607A1C8 plain / 0x0607A218 lit, scene table 0x0607A288); the init caps the cursor at 1-3 (MAIL and
  SUB-GAME open or not) and clears rows 3 and 4 (shown by poking the cap to 4 offline: run vsrow, "SUB-GAME" and
  "VS MODE" with the game's art). In a session vs_menu puts VS MODE after the last open row (index 4 as the game has
  it when SUB-GAME is open, else row 3 takes VS MODE's scene and art), draws it as the game draws a row
  (0x0607AF48's copy), moves the cap, and steps the cursor over a closed MAIL. Run vm2 (session, seat 0's Downs then
  Start): STORY MODE / OPTIONS / MAIL / VS MODE drawn, VS MODE selected -> scene 0x18 at run 505 -> CHOOSE YOUR
  PLAYER -> the arena (round 04) at run 834.
- **A fresh save's first game is training whatever the mode** (0x0607A974: 0x060EE1F4 == 0 -> round 03; Bo's words
  then send it to Mission 1: run vm, "First Mission"); the two-player branch's `bra` (0x0607A96A A001 -> A00D, a
  PRGTTL word in a session) now skips that rule and the store of GBR+0x1F2 (0 readers over 0.BIN and 15 overlays).
- **Per-console camera in the arena.** The arena's camera is mode 0x0C (0x060260C0: a fixed point, zoom GBR+0xBE from
  the players' distance). In a session hook_cam runs mode 0 (the missions' play camera, 0x06024350) in both copies,
  each on its own player. Mode 7 (the drop-in's) was tried first: low and close (camera-P1 12 up, 134 behind).
  Run vm4 (mode 0): each view behind its own ranger, the boxes and the walls drawn; 3 test hits -> "PLAYER 1 WINS!"
  -> leave. **Open defect: the arena floor is not drawn** with the play camera (map polygons in the pool: 36 vs 134
  with the fixed view; black below the walls); cause not found yet (the map renderer 0x06037690's cell window, or a
  different floor path, under investigation). Seat pair and the second console's screenshots: not run yet.
- The tail section: vs_menu, row_draw, ttl_task, versus and team live at 0x0606CCA0-0x0606D3FF (0x0606D194 used),
  loaded in place by 0.BIN's own load (the body's first bytes past 0.BIN in its file); that span is unchanged after
  the boot in 33 dumps of 8 runs (title, rounds 00-0C, 0F, 11, the arena, after movies). Release headroom 6,256 B.

### The arena floor under the play camera: investigation so far (not root-caused)

Measured this session (runs vm4, vm5; the fixed view's b20 run 590 for comparison; dumps decoded with the map pool's
0x18-byte entries: link, face pointer, view x/y/z, cell x/layer/row x64):
- The map renderer 0x06037690 walks the whole map (cells from the map origin 0x1020/0x6FE0/0x6FE0, 64 units each;
  map 16 x 16 x 12) and keeps a cell when its centre's view depth is 50-1070 units (0x320000-0x42E0000) and inside
  |y| <= z/2 + 42, |x| <= 1.375 z + 42 (0x06037834-0x0603786E). Fixed view: 134 cells (x 3-13, layers -1..-3, rows
  1-12); play camera: 36 (x 3-11, the same layers, rows 2-7). Floor cells in front of the play camera are in the pool,
  so the cell window is NOT what drops the floor (my first lead, ruled out).
- Pitching the play camera down (Y + Down held, run vm5: camera 84 up, 88 behind, pitch 0x180D): the far floor
  draws (white tiles at the top of the screen), the near floor stays black. So faces in the pool are dropped later,
  near the camera: next lead is the bucket walks to VDP1 (0x06034A3C, 0x06035184), a per-face near/size rejection,
  which the fixed camera (384 units away) never meets.
- The play camera's own room pitch (+0x0A, which room triggers set in missions) is never set in the arena (a
  fixed-camera room): it rests near 0 (0xFFED), the camera 27 units above the floor.

## Bo's reference material (relayed by the coordinator, 2026-12-16)

Unverified, from bbayles.com (br-hacking-guide, br-passwords, high-context-burning-rangers) and 32bits.substack.com,
except where Task 1 checked a value against the disc (Bo's addresses table above):
- the co-op mod was built on leftover code of the 1997-12-01 prototype (ours to compare is 1998-01-03);
- the object list at 0x060B1390, byte 4 = type: 01 survivor, 9D red crystal, 9E green crystal, 10/11/12 fuel tanks,
  13 burning sun, 1C HST-2000, 32 voice cue, 40 flamethrower, 51 coloured door, 7E dolphin;
- passwords: 10 characters (A-Z, 0-6), the low 32 bits XORed with 0x9FD43B75, a CRC-16/GENIBUS, the mission, the
  survivor-roster shuffle, cameo bits and 4 flags; hard-coded BRANGERS11/22/33. The roster shuffle is game state: both
  consoles must start a mission from the same password and save (the host's save);
- P2's character per mission from Bo's table: Lead in Mission 1, Tillis/Shou in Missions 2-4, Big in Mission 3.

### The arena floor: root cause and fix (2026-12-17, later)

All runs: the Linux Beetle core (kitlx, brrig), HARNESS discs, emulator tier.
- **The two literals named as the next lead are not routines:** 0x06034A3C and 0x06035184 are the literal 0x060CB700
  (the 64 depth buckets' heads) in the map draw 0x06034950 and in the occlusion pass 0x06035154. The pass sets each
  entry's +8 (1 = draw; a cell whose centre projects outside its 64x48 coverage grid is always drawn); the draw calls
  0x06034CF0 -> 0x06034DB4 -> the model draw 0x06013E64 for every entry with +8 set. In vm4's dump 35 of the 36 entries
  had +8 = 1, so the cells reach the model draw.
- **The model draw's near test (ruled out by intervention):** the vertex transform 0x06013C78/0x06013C0C marks a vertex
  invalid below 32 units of depth (`mov #32,r5; shll16`) or at/after GBR+0x308 (0x3E00000 = 992 units), and the face
  test 0x06014460 drops a polygon with an invalid vertex. Run fl1 (both immediates poked to 1 at run 100, read back
  E501 in the run-990 dump): the floor stayed black. Not the cause.
- **The cause: P1 never leaves its spawn, under the floor.** P1's position in the arena is (0x11C00000, 0x70000000,
  0x6E400000) in all 6 round-04 dumps of 4 runs (b20 590 and 720, vm5 970, fl1 990, vx2 600 and 1000), exactly the
  round spawn table entry 4 (table 0x06028040, 8 bytes a round: x, y, z, heading; read at 0x060298A4 by GBR+0x14, the
  round). Its y 0x7000 is below the floor (P2 rests near 0x6FE0; the floor model 0x10 is a 64x64 quad). P1 stays in
  the floor (state 6) and the play camera, which follows it, sits 27 units above it: under the floor surface, so the
  floor's faces are seen from behind (culled) on P1's console. The fixed view never shows it (it frames both from 384
  units away). Bo's hacking guide names the fix: 0x06028062's first byte 0x6F (y 0x6F00).
- **Fix:** bo[] `{0x06028062, 0x7000, 0x6F00}` (stock-checked at boot like Bo's other words). Only round 04 reads
  entry 4, and round 04 is only the Versus arena (the character select's end 0x0607A95E takes it when FFC1F == 2; the
  mission menu's round table 0x0607ADD8 is 03 00 05 0A 0F; the round writers listed under Mission 2's outro store no
  04), so no mission path changes. Test test_p1_starts_on_the_arena_floor + 1 mutation.
- **Proof:** fl2 (seat 0) / fl3 (seat 1), disc hfl1: P1 at (0x12E8, 0x6F62, 0x6E40) at run 900 and (0x11A4, 0x6F52,
  0x6DA2) at 990: it moves; both consoles draw the floor under their own ranger's camera (br/run/fl2_m.png,
  fl3_m.png: runs 860-960). fl4 (seat 0, dumps 870-1100, br/run/fl4_m.png) shows the remaining black frames: from
  run ~1020 the bot flies P1 out past the map's edge (x 0x1010 < the map's 0x1020; z 0x6FEB > 0x6FE0) with the camera
  outside the map looking outward and pitched up (0xE005): the pool is 0 cells there (no geometry beyond the arena),
  the same void the fixed view shows around the floor. The game's own fixed view lets rangers leave the floor too (b20
  run 720: P2 at z 0x6923, 700 units past the map).

### The Versus seat pair (fl2/fl3, commit 738b268e's hook, disc br/hfl1)

Seat 0 (fl2) and seat 1 (fl3), the same scripted partner: MODE SELECT (STORY MODE / OPTIONS / MAIL / VS MODE) ->
seat 0's Downs (runs 440-458) and Start -> scene 0x18 at run 505 -> CHOOSE YOUR PLAYER -> the arena (round 04) at
run 834, each console's play camera on its own ranger with the floor drawn -> the rig's 3 test hits on seat 1 (950,
1050, 1150 is past the end) plus the arena's own shots -> "PLAYER 1 WINS!" on both screens (shots 1100) -> both left at
run 1112 (no guard planted: the rig's stop). **firstdiff: 0 of 1,111 runs differ (1-1111)**; logicdiff at 900 and
990: 0 bytes outside the noise. Screens: br/run/fl2_menu.png and fl3_menu.png (MODE SELECT with VS MODE, CHOOSE YOUR
PLAYER), fl2_m.png and fl3_m.png (the arena, the winner). Emulator tier.

### Versus: the user's decision, and fl2's dark frames (2026-12-17)

- **User decision (final):** each console keeps its own play camera in Versus, with Bo's spawn word (738b268e). A
  fixed-view variant was built and run (vs0/vs1, disc br/hfx1: 0 of 1,111 runs differ) and then dropped; the hook stays
  as committed.
- **fl2's dark frames (runs ~1020-1100, the strip's 4th-5th shots): the camera, not dropped faces.** fl4 is fl2's run
  again (same disc and script; firstdiff fl2.log fl4.log: 0 of 1,111 runs differ) with dumps: run 960 48 cells in the
  draw list, 46 flagged to draw, 25 of them floor tiles (0x0410), floor on screen; run 1020 4 cells (box sides, no floor
  tile); runs 1060 and 1100 **0 cells**: the bot has flown P1 out past the map's edge (x 0x1010 < 0x1020, z 0x6FEB >
  0x6FE0), the camera follows it outside (x 0x1014) facing outward and pitched up (0xE005), so the cell window (centre
  depth 50-1070 units, inside the view) holds no map cell: nothing is submitted, nothing is dropped. The game's own
  fixed view lets rangers leave the floor as well (b20 run 720: P2 700 units past the map).

### P2 alone and the map's objects: the area window (found by run dr0; not fixed yet)

- Run dr0 (disc hfl1, seat 0, Mission 1 round 00; P2 poked to the plain door at 15E0/6FE0/6820 (row 1, its touch
  point 15F0/6FC0/6820) for runs 1300-1309; P1 650 units away): no door object exists in the dumps at 1290, 1312 (P2
  at the door), 1340 and 1400 (0 objects with the door handler 0x06039F98/0x06039F8C); it appears at 1450 when P1 comes
  within ~570 units. **P2 alone cannot meet a door P1 has not been near.**
- Cause (static, 0.BIN): the map's objects (records at GBR+0x2D0, 16 bytes; door record 7 of 127 at 0x00242070 in
  round 00) are kept per record by two "out of window" bytes at 0x060FD8F8 + 4i (+2 P1's, +3 P2's; a byte is 0 when
  that player is within GBR+0x2D4 = 0x400 units in x and z). 0x06018468 keeps a record's object while either byte is
  0. The window pass 0x06018620 runs 0x06018664 for P1 (r6 0x060FD8FA, r7 0x060FFF70) and, when GBR+0x18 != 0, for P2
  (r6 0x060FD8FB, r7 0x060FFF74), but **both passes read the same object** (literals 0x06018688 and 0x06018794 =
  0x060FB0C4, which holds P1's object) and share one last-position cell (0x06018658), so P2's byte follows P1. And P2's
  sorted-list pointers (0x060FFF74, 7C, 84, 8C) are never initialised: the window's set-up 0x060185B8 runs
  0x060184C6 for P1's lists only; in dr0 they read 0 at every dump, so P2's pass walks lists from address 0 (the BIOS
  ROM) and can write P2 bytes for indexes it reads there: a memory-safety risk since the hook sets GBR+0x18 = 1.
- Fix (to build): the P2 pass on P2's own object and its own last position, and P2's lists set up as 0x060185B8 does
  P1's (0x060184C6 with r6 0x060FD8FB, r7 0x060FFF74 and P2's x/z), then the door/lift proof again.
- **Fixed:** the window's set-up literal 0x060185F4 (stock 0x06018620, its sole loader 0x060185DA) -> win_first (lits,
  always on: with GBR+0x18 = 0, i.e. offline, it is the stock pass). win_first makes win_a the handler and asks for
  P2's set-up; win_a runs the stock reference and P1 sweep, then win_p2 (C, when GBR+0x18): P2's reference (the stock
  rule: in camera rooms P2's camera copy near_cell[1], else P2's object) in 0x060FB0C4 and P2's own last position in
  0x06018658 for the call, the first time all P2 bytes out (0xFF) and 0x060184C6 (P2's cursors 0x060FFF74.. from its
  x/z), later 0x06018664 (r2 1); then the stock keep/drop. Test test_p2_has_its_own_area_window + 6 mutations. Home:
  release text2 8,076 of 13,824 (5,748 B free), HARNESS 8,436 of 13,312.
- **Proof (disc br/hwin1, the same pokes as dr0):** dr1 (seat 0): P2's cursors set (0x060FB900, 0x060FBAAC,
  0x060FCA9C, 0x060FCAF8 at 1290); at 1305 (P2 at the door, P1 at 1619/6EC5/6E2C, ~0x600 units away) the door object
  exists (0x060DA650, row 1) in state 1, state 2 at 1340, 0 again at 1400; P2 walked on through it (z 0x671D at 1340,
  0x6593 at 1400) and the next door (6520) is in state 2 at 1400 with P1 still at z 0x6CCE. dr2 (seat 1) the same
  route: **firstdiff dr1/dr2 0 of 1,459 runs differ**; logicdiff at 1340 and 1400: 0 bytes. Shots br/run/dr1_m.png,
  dr2_m.png (runs 1300-1360). P2 alone opens plain doors. The lift: next.

### The lift, P2 alone (Mission 1 round 01; 2026-12-17)

- The lift is the door kind of type 0x57 (the round's type table 0x06018A3C: entry +4 = 3, row 3: states 0x0603A49C,
  A4E0, A92C (the ride), A574, A73C); round 01's record 113 places it at 15E0/6FE0/5820. No row-3 object was in any of
  the 679 dumps on disk before this run (no route had reached it).
- lf0 (disc hwin1, the rig's round advance to 01 at run 2500, P2 poked onto the lift at runs 2800-2809, P1 at
  15A1/6EDD/6D79, ~0x530 units away): the lift spawned for P2 (state 1 at 2812) and its ride ran (round -> 02 at run
  2871), but the stock ride carries P1 (it moves the lift, P1 and the camera object) and lift_a's warp_after then put
  P2 at P1's place: at 2850 P2 stood at P1 (1591/6EA3/6E25), away from the lift.
- Fix: lift_a calls lift_before(the lift) first: in a session, when P2 is nearer the lift than P1 (|dx|+|dy|+|dz|),
  P1 comes to P2's place (and P1's camera copy by the same move), then the stock ride carries P1 and warp_after brings
  P2: both ride. Test test_p2_opens_doors_and_rides_lifts (+3 mutations).
- Proof (disc hlift1): lf1 (seat 0) / lf2 (seat 1): at 2830-2866 both players at the lift (P1 15B5/6F67/58EB, P2
  15EF/6FDD/5923), round 02 at run 2871, both at round 02's start at 2950; **firstdiff 0 of 3,099 runs differ**.
  Emulator tier; reached through the rig's round advance to 01 (the game's own round load), not a played route.

### Versus: the play camera leaves the arena map (open, root cause in progress; 2026-12-17)

Coordinator/user: the black frames in Versus are a defect to fix (gate: 0 frames with 0 cells submitted over a full
match, round 04 only, test + mutation, a seat pair with both consoles' screenshots).
- Run ac0 (disc br/hlift1 = commit a9dbdc6d's HARNESS hook, seat 0, the Versus route, dumps every 6 runs 900-1110,
  decoded with br/acdump.py: positions, the camera's pitch word (+0x0A), cells in the draw list): runs 900-996 28-73
  cells; from 1002 the camera pitches up (0xEE50 -> 0xE000) as P1 runs to the map's x edge; 1014-1038 8, 4, 1, 1, 1
  cells; **1044-1110 0 cells (12 of 12 dumps)**. The map is W 16 x D 16 x H 12 cells (GBR+0x32/0x36/0x34) from
  x 0x1020, z 0x6FE0 (downward): x 0x1020-0x141F, z 0x6BE1-0x6FE0, floor surface y about 0x6FE0. P1 stops at
  x 0x1010 (16 units outside) and z 0x6FED (outside); P2 reaches x 0x15D5 (outside the other side). The camera stays at
  x 0x1014-0x101B (outside the map) and **its y goes to 0x700B-0x700D, below the floor surface** (pitch about 0xE000,
  looking up at P1): the floor is seen from below (culled) and no cell is in the cell window.
- Every dump with the camera below the floor (1038, 1044, 1074, 1080, 1110) has the camera outside the map in x; no dump
  has the camera below the floor while inside the map. Hypothesis (not yet tested): outside the map the camera's ground
  and wall queries (mode 0, 0x06024350: calls 0x0603D43E, 0x0601AA62, 0x0601AC6A, 0x06020C44/0x06020BC2; cell_q
  answers "wall" for any cell outside the map) find no floor, so its height logic lets it sink. In missions the rooms'
  walls keep the camera inside the map.
- Next: (1) write-watch the camera copy's y (+0x34) from run 1002 to name the store that takes it below the floor and
  which query result drives it; (2) fix there for round 04, or bound each camera copy to the map box (x 0x1020+16 ..
  0x141F-16, z 0x6BE1+16 .. 0x6FE0-16) and above the floor before the handler runs (G.vs_on only), then confirm the
  view matrix follows; (3) test + mutation; (4) seat pair over a full match counting 0-cell dumps (must be 0 of N),
  screenshots from both consoles.
- **Write watches (runs ac1, ac2; disc hlift1, seat 0; br/run/ac1/watch.json, ac2/watch.json):**
  - Pitch (camera +0x16, mirrored to +0x0A): each frame the camera controller writes the target pitch at 0x06024C80:
    0xE000 (-45 deg, looking up) when the camera word's bit 0 (GBR+0x5C read as a word at 0x06024C4C: the pad's Up) is
    held, 0x2000 for bit 1 (Down), else 0; then 0x060244C0 and 0x0602641A ease toward it. The controller runs in play
    only because of Bo's smooth-camera word 0x06024A4A (C443 -> E001); retail runs it only in scripted scenes
    (GBR+0x43). The bot holds Up (its direction table, runs 1035-1079), so both copies aim at -45 deg (copy 1 already at
    0xDFEC at run 1000).
  - Position (camera +0x34): 0x06024FF0 sets the camera to the target point (GBR+0xC8-0xD0) plus the offset at the
    camera's angles and a distance; its caller tries it 12 times per frame with a shorter distance each time (run 1037:
    y 0x7027 -> 0x7013 in 12 stores at 0x06025044), then 0x060246FE eases y toward its target (-8 units). At -45 deg
    the offset puts the camera below the target. Inside the map the tries stop at the first spot whose cell is free
    (above the floor); outside the map every cell is a wall (cell_q, the hook's rule for any index outside the map), so
    no try is free and the last, shortest one stands: under the floor surface (y 0x700B), hence 0 cells.
- Root cause (emulator tier, from the watches above): with the pitch at -45 deg, the camera's free-spot search needs
  map cells; outside the arena map it has none. Fix candidates (not built): in round 04 only, (a) keep each camera
  copy's position inside the map box before the handler runs, so the search has cells (players still leave the map:
  P2 reached x 0x15D5); (b) cap the play camera's pitch target at 0 in the arena (no looking up: the floor stays in
  view); (c) both. (2026-12-18: the target is now 0 everywhere, NO_TILT; see Digital pad up/down.)
  Check whether (a) alone gives 0 empty frames; the gate is 0 of N dumps with 0 cells over a full
  match on both seats.

### Versus: each camera kept inside the arena map (2026-12-17, later)

- **User decision:** Bo's look-up stays as his smooth camera makes it, in missions and in Versus (d-pad Up tilts the
  play camera up 45 degrees, Down 45 down: the known side effect of his always-on camera controller, 0x06024A4A; for
  the release notes too). Queue item: keep each Versus camera inside the arena's map box so the look-up never leaves
  it under the floor.
- **The map box, corrected:** the cell query's conversion 0x0603D43E takes x from 0x1000 and y, z from 0x7000
  downward, 64 units a cell (cell = (x-0x1000)>>6, (0x7000-y)>>6, (0x7000-z)>>6); the arena is 16 x 12 x 16 cells
  (GBR+0x32 W, 0x34 H, 0x36 D): x 0x1000-0x13FF, y 0x6D01-0x7000, z 0x6C01-0x7000. The earlier 0x1020/0x6FE0 are
  the renderer's cell centres, not the edges: ac0's camera at x 0x1014 (1050-1104) was inside the map, its y 0x700B
  (1038, 1044, 1074, 1080, 1110) below it.
- **Where the clamp sits:** the camera handler 0x06023A6C calls the mode through the table 0x06023B24 (two
  dispatchers, 0x06023A7E and 0x06023F80) and only then copies the position to GBR+0xB0 and builds the view matrix;
  mode 0 (0x06024350) recomputes the position from the target each frame. So a clamp before or after hook_cam's
  cam_call is overwritten or leaves the matrix stale. The table's mode-0 entry (sess32, stock 0x06024350) -> cam_box_a:
  the stock mode, then vs_cam_box (only when G.vs_on: round 04 in play, FFC1F == 2) clamps obj+0x30/34/38 with
  br_vs_box (br_vs.h): one cell (64 units) inside each side, y at most 0x6FC0 (32 units above the floor surface
  ~0x6FE0); r1-r7, MACH, MACL kept for the dispatcher. Both copies and every reader then take the clamped position.
- Tests: test_br_vs (2 new: the box from ac0's positions, the box follows the map's size) + 6 mutations
  (prove_fail_vs 14, 0 survived); test_each_arena_camera_stays_inside_the_map + 5 mutations (prove_fail 156, 0
  survived); t.sh: 91 tests OK. Release text2 8,552 of 13,824 (5,272 B free); HARNESS 8,912 of 13,312.
- **Seat pair vb0/vb1** (HARNESS disc br/hbox1, ac0's Versus route and arguments, dumps every 6 runs 840-1110,
  shots every 10; br/vbcount.py): **firstdiff 0 of 1,111 runs differ**. Each console's view camera (GBR+0x364)
  outside the box: **0 of 46 arena dumps on each seat**, max y 0x6FC0: never under the floor again (ac0 had y 0x700B).
  **Dumps with 0 map cells: still 12 of 46 on each seat** (vb0 1044-1110; vb1 954 and 1050-1110). vb0 1044-1110:
  the camera at the box (x 0x1040, y 0x6FA6-0x6FC0) pitched about -45 degrees (0xDD1A-0xE021): the screen shows the
  rangers against black (br/run/vb0_m.png, runs 980/1020/1060/1100). vb1 954: x 0x12FA, z 0x6D68 (mid-arena), pitch
  0xDEAE, 0 cells: looking up 45 degrees in an arena with no ceiling shows nothing of the map wherever the camera
  stands. So with the look-up kept, "0 frames with 0 cells" is not reachable by the box alone; the box meets "never
  under the floor / outside the map". Which gate stands is a decision (asked).
- **Found on the way: seat 1's console draws P1's camera, not its own (co-op and Versus).** vb1 (seat 1, G.seat 1 read
  from _G+28): the drawn view (the view matrix's eye x, and GBR+0x364) follows P1: at 1104 eye x 0x1040 with P1 at
  0x1010, P2 at 0x15D5. View-to-P1 / view-to-P2 distance (x+z, units) on seat 1's dumps: vb1 84-182 / 215-1721, fl3
  92-105 / 557-711, lf2 82-138 / 143-5408, dr2 70-107 / 1901-1978. Cause (static): hook_cam gives copy 1 target slot
  4 AND cam_swap swaps 0x060FB064/0x060FB068 for that pass; the dispatcher's target read 0x06023BE8 goes slot ->
  table 0x06023CAC (slot 4 = the cell 0x060FB068) -> the object, which after the swap is P1's. The controller's direct
  0x060FB064 reads and the pad swap work (vb1's pitch differs from vb0's at equal runs: P2's pad), the followed
  position is P1's. fl2/fl3's and vm4's "each console on its own ranger" were read from screenshots and are falsified
  by this measurement; every earlier firstdiff stands for its hook. Fix: next commit.

- **Fixed: each camera follows its own player.** hook_cam gives both passes target slot 0 (the cell 0x060FB064, which
  cam_swap fills with P2's object in P2's pass); a target the game itself set (G.target) is kept for both. Test
  test_each_camera_follows_its_own_player + 1 mutation (prove_fail 157, 0 survived); t.sh 92 tests OK; release text2
  8,544 of 13,824 (5,280 B free). **Standing rig gate br/owncam.py SEAT DIR...** (in play: this console's drawn camera,
  GBR+0x364, within 256 units (x+z) of its own ranger and nearer to it than to the other when they are > 512 apart; in
  the arena the reference is kept in br_vs_box's box): on the old hook RED, seat 1 fails 51 of 55 play dumps (vb1 44 of
  46, fl3 2 of 2, lf2 3 of 5, dr2 2 of 2), seat 0 0 of 56 (vb0, dr1, lf1); run it on seat 1's dumps of every later
  pair (gate 4, the three-console A/B).
- **Seat pair vc0/vc1** (HARNESS disc br/hcam1, vb's route and arguments): **firstdiff 0 of 1,111 runs differ**;
  owncam: **0 of 46 play dumps fail on each seat**; the view camera outside the box: 0 of 46 a seat (max y 0x6FC0).
  Screens br/run/vc01_m.png (seat 0 / seat 1 at 900, seat 0 / seat 1 at 1000, seat 1 at 1040 and 1060): seat 1
  now shows its own ranger. **0-cell dumps: seat 0 12 of 46, seat 1 26 of 46** (br/zclass.py): 34 of the 38 with the
  console's own ranger inside the map and the view pitched up (< -0x1000: Bo's look-up, Up held by the script, which
  is also how a ranger walks forward), 4 (vc1 1038-1056) with the view level and the camera at the box's x edge or 144
  units from the z edge, facing out of the arena (vc1 1050/1056: P2 at x 0x1428/0x1471, past the map). The screen in
  those frames: the rangers and shots against black (no ceiling or walls above the arena floor to draw).
  **Decision needed (asked): which gate stands for Versus:** "the camera never under the floor / outside the map"
  (met: 0 of 92) or "never 0 map cells" (not reachable while Up looks up 45 degrees in the open arena; 34 of 92 dumps
  here are look-up frames).

### Release disc on hook 0decab48 (clone commit d8b4028a)

- br/release-proof-docker.sh: every gate PASS (source = Redump; hook build; test_br/test_br_logic/test_br_vs;
  prove_fail; the release disc with the boot library; the feed entry and mkaether check OK; vmcm make-online offline
  with no boot library gives the target). **Match id F1B4D0BA (mkmanifest.read off the built disc; mkonline pins it);
  target Track 01 md5 4cd627b47c6f7c63879fee371943a0d5.** The clone's earlier unpublished entry (067d0fd6, Track 01
  c3bd4c40...) made mkaether ask for a version above v0.1 and its check compare against it: reverted (a9848cc2), then
  the entry remade as v0.1 "Initial Release" (online/games.json by br/manifest_sbbr.py through mkmanifest.read).
  **Stale again as soon as the hook changes (it must: below).**

### Mission 1's end: every mission end overwrites the hook's low-RAM code (found 2026-12-17; not fixed)

- **Route (runs m1p, m1q, m1w; disc br/hcam1, seat 0, the host's save br/save_host.bin; args in br/m1route.txt):**
  DATA SELECT -> Mission 1 at run 854 -> the rig's round advance to 01 at 1200 (the game's own round load) -> P2 poked
  onto the lift 1500-1509 -> round 02 (PRG13.BIN, the boss round; overlay match 4,096 of 4,096 bytes) at 1571 -> both
  rangers poked onto the upper floor (1600/6DC0/6900, layer 7's slab: the cell map shows class 1 there) at 1700-1702
  -> the boss (PRG13's object, handler 0x06078312 at obj-4, here 0x060D8550; states table 0x06078264: 0 waits until
  P1's y < 0x6DF0 and plays its intro, 1/2 its attack phases, 3 its fall; HP the byte at its work block 0x060781A4,
  8; 0x060787C4 moves it to state 3 when HP <= 0) reached state 1 by 1850 -> HP poked to 0 at 1900 -> state 3 at
  1910 -> its fall ends at run 2232: PRG13 0x060786D2 sets round 5, the next scene 0x0A, 0x060FFF94 = 1, scene 0x0F
  (the movie), then calls 0x0601E41C.
- **The crash:** no step after run 2233 (m1q, m1w; stuck.png black). Master in the BIOS exception loop (PC 0x06000956,
  pcs.py on m1q/stuck.state). Stack write watch 0x06001000-0x06001FFF from run 2228 (m1w_stack/watch.json): the last
  master stores are the exception's own push, SR 0xF0 and **PC 0x002FF780 = rtc** (the hook's .slow/.cold code in
  low RAM), called from hook_parse (PR 0x060D125C). Low RAM 0x002FF200-0x002FFFFF: 3,450 of 3,584 bytes differ
  between run 1990 and the stuck dump (0x002FF780: 4F02E219... -> 00008080...).
- **The writer (write watch 0x002FE000-0x002FFFFF from run 2200, m1w/watch.json): 0x0601E428, PR 0x06078728, run 2232,
  2,048 long stores:** 0x0601E41C copies 8 KB from 0x06080000 to 0x002FE000 (the game keeping 8 KB across the end
  scenes); 0x0601E43C copies it back (its one literal at 0x060486CC). Loaders of 0x0601E41C: PRG13 0x06078780 (Mission
  1's end), PRG2E 0x06078090 (Mission 2's outro), PRG33 0x06078F14 (Mission 3's end), PRG43 0x0607A9EC (Mission 4's
  end); the two 0x002FE000 literals are 0x0601E434 and 0x0601E454 (0.BIN, 15 overlays searched). So **every mission's
  end overwrites the hook's .slow/.cold home (hook.ld 0x002FF200-0x002FFF84) and the console crashes at the next field
  in a session.** The earlier canary census (rounds by the rig's round advance, mail, base ship, staff) never passed a
  mission end, so it could not see this writer.
- Consequence: gate 4 (Missions 1-4 to their ends) and the Mission 1 leaves from the cutscene, results and mail are
  blocked until the low-RAM home moves; the release disc above is stale after that change. Options (our build choice;
  ledger first, then a canary run through a mission end): (a) move .slow/.cold out of 0x002FE000-0x002FFFFF to a
  range free in every phase including the end scenes (0x0029DC20-0x0029EFFF, 5,088 B, is canary-clean over the
  phases census9/10 reached, not yet over an end); (b) redirect the stash (its two literals 0x0601E434/0x0601E454) to
  an 8 KB range free from a mission's end until 0x060486CC restores it; (c) wrap 0x0601E41C/0x0601E43C to save and put
  back the hook's 3.4 KB around the stash (needs 3.4 KB free across the end scenes). The A/B's old "a0/a1 stopped at
  run 3959" crash (master in the exception loop) may be the same writer: not checked.
- **Ledger of the options (static, this session):** (a) is dead: 0x0029DC20 was the cold code's first home and the
  movies' buffer 0x00200000-0x002A65FF overwrote it (hook.ld's own record); no other low-RAM range is known free in
  every phase (census9/10: only 0x002FF200-0x002FFFFF, which this writer now fails). The load image past 0.BIN that
  hook_boot copies .slow/.cold from is the character models' memory from 0x0606D400 at run time, so the code cannot be
  copied back from it. Left: (b) the stash redirected (its two literals, always on, stock-checked) to 8 KB free from a
  mission's end until the restore, e.g. inside the map's polygon pool 0x060CB800-0x060CFFFF if the end scenes (movie,
  results, base ship, mail) never draw the map, to be measured with a write watch over the window; or (c) a wrapper
  that saves the hook's 3.4 KB before the stash and puts it back after, which needs 3.4 KB free across the same window
  (text2 has 5,280 B free, 1,184 B above the 4 KB headroom rule). Both touch the home/cap/headroom decisions the user
  made, so they go to the user. Also: the restore 0x0601E43C copies only the game's 8 KB back, so after one mission
  end the hook's tables and cold code stay garbage for the rest of the power-on, offline too (the next arming reads its
  tables from there).

### Mission 1's end: the hook's low RAM saved and restored (cdf30a18; the user's decision, 2026-12-17)

- **User decision:** save and restore (option c). Black frames from Bo's look-up into the open sky or facing out at the
  arena's edge are accepted in Versus (gate: the camera never under the floor or outside the arena map, met by
  f5590768). Bo's look-up stays as he made it.
- **The window is longer than the two copies.** The copy back (0x0601E43C) runs in the mission load 0x0604859C
  (0x060485D6, behind 0x060FFE50+0x24) after the end movie: run m1t copy-out from 2232 (PRG13's end state calls
  0x0601E41C every frame until the movie: 2,699 stores a call, runs 2232-2283), copy back at 2314. In between the hook
  runs its cold code: rtc each field in a session (the run-2233 crash's PC), ls_sysres for a leave, apply16 at MOV.BIN's
  load. So "save before the game's copy, restore after the copy back" is done as a swap: stash_out saves the hook's
  bytes in _stash, does the game's 8 KB copy, then swaps _stash with low RAM (the hook's bytes back, the game's in
  _stash); stash_back swaps again (the game's bytes back at 0x002FE000), does the copy back, then puts the hook's bytes
  back from _stash. Interrupts masked in both; only r0, r2, r3, r7 change (as the stock loops). Always on (lits, at
  boot, stock-checked): offline the next arming read its tables from the stash too.
- **The span and the home:** Bo's words and the literals (928 B, read only by hook_boot: 1 call site of each, grep -c
  over hook.c) moved to BRIP.BIN's tail with hook_boot (code 1,360 of 2,032 B); the saved span is _keep (0x002FF200,
  the session tables) to _cold_end (0x002FFC2C): 2,604 B; _stash is that size in the home's bss. **Real headroom: the
  release build 1,340 B free (was 4,112: the 5,280 quoted before counted text2 only, not its bss), the HARNESS build
  468 B (its mailbox takes 512).** The user's "about 1.9 KB" was computed from the wrong base; the floor in
  test_the_hook_fits_its_home is now 1 KB (release), the HARNESS build checked by its link assert.
- Direct references to the stash range: 0x002FE000-0x002FFFFF as a 32-bit value at every 2-byte offset of 0.BIN and
  the 15 unpacked overlays (16 files): the two copy literals, six pointers 0x002FF000-0x002FF158 (0x06039B3C table,
  below the hook's span) and one unaligned match (0x0604DD62); none inside 0x002FF200-0x002FFC2B.
- Tests: test_a_mission_end_keeps_the_hooks_low_ram (RED on 0decab48's hook.c/hook.ld, GREEN now) + 7 hook.c and 3
  hook.ld mutations (prove_fail's new LD_MUTATIONS); t.sh 93 OK, prove_fail 167 + 9 + 14, 0 survived.
- **Rig (HARNESS disc br/hstash1, seat 0, br/m1route.txt's route, the host's save):** m1s: steps past run 2233 to 3401
  (the end movie plays); write watch 0x002FE000-0x002FFFFF from run 2200: 137,649 stores, every one from st_copy or
  st_swap called by stash_out_a, 0 from any other PC. m1t (seat 0 skips the movie at 2300): load 2308, MISSION RESULT
  at 2315-2363; write watch from 2284 to 3601: 1,302 stores, all at run 2314 from stash_back_a (651 swap + 651 restore),
  0 foreign. In m1t/m1u the script's own B (seat 0: (run // 11) % 5 == 0, runs 2310-2320) took GAME END on the
  results: SEGA / Sonic Team logos and the opening movie (scene 00 at 2363, the movie at 2598). With the script quiet
  (--br-quiet, below) and A+C pressed, NEXT MISSION goes straight to "NOW LOADING" and "Second Mission - Silent Blue"
  (scene 0C 2415, round advance 2436, play 2437): no base ship or mail scene on that path.
- **Seat pair m1c/m1d** (br/m1pair.sh: --scripted, the movie skipped by seat 0 at 2300, --br-movie-end 2340, runs
  2590): scene timelines equal (24 changes each). **firstdiff: 178 of 2,531 runs differ, runs 1023-1200 only.** Every
  dump in that span (10, 1050-1200 every 30) differs in 2 bytes only, 0x00249C86 and 0x00249CA1 (0x12 vs 0x11): inside
  the shading table of the object at node 0x060DB420 (handler 0x06039F98, table 0x00249BD4-0x00249D53, live at run
  960), which the draw rewrites from each console's own view and only it reads; at 1050-1200 no drawn object owns a
  table (0 tables), so it sits below the allocator top (0x0024A504) where br_dyn_noise does not cover it. Gone at the
  round's reload (1230 equal). The node was freed (1050 and 1200: handler 0xFFFFFFFF, on the free list) but its +0x50
  still points at the table: a stale table nobody reads until a new owner's draw rewrites it (the live tables'
  argument). **Rig: br_dyn_noise now also masks a freed node's (+0x0C == -1) table**; logicdiff m1c/m1d at 960, 1050,
  1200, 1230: 0 bytes outside the noise.
- **Seat pair m1e/m1f** (the same route, --scripted, --br-quiet 2301:2700 so neither seat's walk presses anything on
  the results, seat 0's A+C at 2360 -> NEXT MISSION -> Mission 2's start, runs 2700): scene timelines equal (both: 0A
  2308, results 2341, 0C 2415, round advance 2436, play 2437); **firstdiff 0 of 2,641 runs differ (1-2699)**; owncam
  seat 1: 25 of 47 as in m1d (the same classes: mode 0 1 of 16, the poke run 1500).
- **Why the first pair (m1a/m1b) differed from run 56:** without --scripted the local console's Start lands one run
  later than the bot's (bundle trace t0/t1: 57 vs 56); the old hook (0decab48, t0old) does the same: the rig's local pad
  path, not the hook. Seat pairs must use --scripted (as the plan says).
- **owncam (m1c seat 0 / m1d seat 1, 47 play dumps each): 23 / 25 fail as the gate is written.** By the camera object's
  mode byte (both seats the same at every dump): mode 0 (the play camera, 16 dumps 1230-1680): seat 0 0 fails, seat 1
  1 (run 1500: the dump of the rig's own poke that moves P2 5,697 units onto the lift; 30 runs later 137 units). Mode 4
  (900-1020: the mission's opening camera, both rangers together) and mode 5 (1050-1170 in round 00; 1710-2231 the boss
  room, target slot 1, fixed at 1600/6FF0/6D40 on both consoles while the boss lives): the game's own cameras, the same
  on both consoles. Whether owncam should hold only for mode 0 (and the boss room's camera stay the game's) is a
  decision; the gate itself is unchanged.
- **Leaves (single runs, seat 0, --plant guard, A+B+C+Start held by this console):** Lc3 in the end movie (scene 10,
  run 2290): steps stopped at 2291, "GUAR" at 0x060003F8 (the guard ran). Lr3 on MISSION RESULT (scene 07, 2320):
  stopped at 2322, GUAR. **Mail not reached:** NEXT MISSION goes straight to Mission 2 (above), and on the host's
  save MODE SELECT's MAIL is closed (the cursor goes STORY -> OPTIONS -> VS MODE, run Lml3 shots 455-465; this route
  rescues 0 of 12); forcing a MAIL.BIN scene index hangs the game (census, above). The mail leave needs a save whose
  mail is open (survivors rescued, then saved). Lml3's leave (scene 01, 540) stopped at 542 with GUAR.
- **Run 3959 (a0/a1) is not this writer:** a0's low RAM 0x002FE000-0x002FFFFF is identical at run 1999 and in its
  stuck dump (0 of 8,192 bytes differ): no stash ran on that route (Mission 2 started from round 0A after the outro
  skip). Still open, not root-caused.

## State and next step (hand-off, 2026-12-18 early)

- Hook unchanged since cdf30a18: **match id F1B4D0BA, Track 01 bf9e760bb065f2b9a93347ddecc2f520** (the release disc of
  d1a85603 stands; feed v0.1 Initial Release, untested, ready, Lite). Tests 93 OK; prove_fail 167 + 9 + 14, 0 survived.
- Done (2026-12-17 night): the A/B's four transient classes traced and named (none read by a simulation step); the
  Missions 1-4 seat pair through the ending and credits (firstdiff 0 of 22,899, owncam 40 + 40 judged, 0 fail); the
  final three-console A/B with an A+B+C+Start leave inside a Versus match (0 of 3,445 on every pair, GUAR on all
  three). Rig: read watch, the bot never ahead of a console's own voice line, three more named noise ranges.
- Next: real Saturns (the hardware column stays untested until then).

## Finish queue (2026-12-17, after eb11aa34; the user's decisions)

- **User decisions (binding):** owncam judges the game's FOLLOW camera only (camera object `*0x060FB09C` byte +0 ==
  0, the mode table 0x06023B24's entry 0x06024350); mode 4 (a mission's opening) and mode 5 (fixed rooms, the boss
  room) stay the game's, the same on both consoles. Headroom: 1,340 B release accepted, test floor 1 KB; boot-only
  tables move out first if a fix needs room, never into game data; HARNESS keeps linking. Each console keeps its own
  follow camera in co-op and Versus; Bo's look-up stays; Mission 2's outro skipped on both; no merged campaign; the
  three-console A/B last and once.
- **owncam.py (br/owncam.py) updated:** judges only mode-0 play dumps, prints the dumps per camera mode, and takes
  `--settle RUNS:N`: a dump at run d is skipped when 0 <= d - p < N for any listed rig poke run p. For Mission 1's
  route: `--settle 1500-1509,1700-1702:30` (the rig places P2 on the lift at 1500-1509, 5,695 units in one run; the
  follow camera was 137 units off at 1530, already inside the 256 rule; N = 30 skips the dumps at 1500 and 1530, so
  1560 is the first judged: one dump step of margin).
  0 judged dumps is a failure (not a pass). Results (re-read this session): m1c seat 0 and m1d/m1f seat 1: modes
  {0: 16, 4: 5, 5: 26}, 2 settle-skipped (1500, 1530), **14 judged, 0 fail** each; m1d without --settle: 1 fail (run
  1500, 5,695 units: the gate still fires). Versus (vc0 seat 0 / vc1 seat 1, hook 0decab48): 46 of 46 play dumps are
  mode 0 (the arena's camera in a session is the follow camera, so the filter keeps the whole Versus gate), 0 fail;
  fl3 (seat 1, the hook before 0decab48): 2 of 2 fail (the old bug: the gate fires).
- Plan (this session): (1) the mail leave: the game's own rescue record (0x06037AF8 list, count word 0x06037B4A, the
  rescue's store 0x06039338) poked for one Mission 1 survivor before the end, so the mission load's own code marks
  it (0x06037E38), delivers mail (0x060489EE: 0x060EE202 = 1) and saves; MODE SELECT opens MAIL when 0x060EE202 != 0
  (PRGTTL 0x06079EFC); leave from the mail. (2) gate 4 Missions 2-4 as --scripted seat pairs. (3) release disc +
  release-proof-docker.sh. (4) the three-console A/B.

### The mail leave (2026-12-17; disc br/hstash1 = hook cdf30a18 HARNESS, single runs, seat 0, emulator tier)

- **Mail opens by the game's own path.** The rescue (0x06039320) appends the survivor's id (obj+12) to the list
  0x06037AF8 (count word 0x06037B4A). At the mission load after an end (scene 0x0A, 0x0604859C, behind 0x060FFE74):
  0x06037E38 ORs 0x10 into 0x060EE030[mission base + id]; 0x060489EE picks a rescued survivor's mail (0x06048AC6:
  entry >= 0x10 and its low nibble != table 0x06048D2C, values 1-3, never 0), marks it (entry = -(n+1)) and sets
  0x060EE202 = 1; MODE SELECT's init (PRGTTL 0x06079EDE) caps the cursor at 2 (MAIL open) when 0x060EE202 != 0; the
  menu takes A/B/C (GBR+0x5E & 0xE0, not Start) once the navigator's line has ended (0x0604BDE2).
- **Run ma1** (m1route + one poke: 1800:06037AF8:00, 1800:06037B4A:0001, i.e. the rescue record of Mission 1's survivor
  0, the rescue act itself not played; --br-quiet 2301:2900, A+C at 2360): dump 1810 holds the record; the load at
  2314 marked it (2400: 0x060EE030 = FF, 0x060EE1EC = 03 68 69 ..., 0x060EE202 = 01); NEXT MISSION still goes
  straight to Mission 2 (0C 2415, play 2437: no base ship or mail scene on that path, as m1e). The game saved
  (bup-after.bin: B_RANGERS__ 1,856 B, 30 bytes differ from the host's save) -> br/save_mail_host.bin (mksave.py).
  **0x060FFE74** (the copy back's flag): 0x58 at run 2400, 0 at 2500 (cleared by Mission 2's start).
- **Run Lmail3** (save_mail_host.bin, --plant guard): MODE SELECT shows STORY MODE / OPTIONS / MAIL ("NEW MAIL") /
  VS MODE; Down, Down, A at 650/680 -> scene 0x14 at 705 (MAIL.BIN: NAME / OPEN / EXIT, three NEW mails, shots
  710-760); **A+B+C+Start held at 760: steps stopped at 761, "GUAR" at 0x060003F8 (the guard ran).** Lmail/Lmail2
  (Start on MAIL, and A before the navigator's line ended) did not enter the mail: the menu's own rules, above.
- The base ship (BSHIP.BIN, scene 0x16) is not on any path reached (Mission 1's NEXT MISSION, MODE SELECT): the mail
  is MODE SELECT's. Not reached: the base ship scene (0 of 4 runs this session: ma1, Lmail, Lmail2, Lmail3).

### Gate 4: Missions 2-4 as one chain from Mission 1's NEXT MISSION (route finding, 2026-12-17)

- The coordinator's consolidation (user-approved): Missions 2, 3 and 4 as ONE continuous --scripted seat-pair chain
  from Mission 1's NEXT MISSION, the stash at each end checked, Mission 2's outro skipped on both, firstdiff over the
  whole chain, owncam (mode 0) 0 failures. Route found on single seat-0 runs (x3-x6), then the pair.
- **Rounds and overlays (measured):** Mission 2 = rounds 05-09, PRG21 for 05-08 (x3: 0x06078000 matches PRG21.dec 4,096
  of 4,096 at round 07), the boss round 09 = PRG23; Mission 3's boss round 0C = PRG33. The rig's round advance
  (`--br-rounds RUN:HEX`, the game's own round load) takes each mission to its boss round.
- **Bosses 2-4 lose HP only to a hit** (PRG23 0x06078708: the shot list 0x060FB770 within 0x50, the shot's byte 1 == 2
  and power byte 4 >= 4; PRG33 0x06078B0C the same), unlike Mission 1's boss (HP byte poked to 0, its own check ends
  it). The scripted walk cannot aim a charged shot, so each boss's own defeat code is entered by poking its handler
  (the object's handler slot at obj-4, the game's `mov.l r0,@-r1` push) at a run where it is in its fight state:
  - **Mission 2** (boss pointer 0x06078630 from its init 0x06078664; object 0x060D8550 in this chain, fight handler
    0x060786F0 from run ~2910, HP 0x0601E714 = 8): `m2kill.txt` at run 3000: handler 0x060D854C := 0x0607B0FC (the
    defeat state the hit branch 0x06078764-0x06078796 pushes) plus that branch's own stores: 0x0601E714 := 0,
    GBR+0x43 := 1, 0x06078660 := 1 (was 0, | 1), *(obj+4)+1 = 0x060784FD := 6, *(obj+44)+6 = 0x06078576 := 0x0028.
    Not reproduced: its two calls (0x060262C4(3) a sound, 0x06047A4C(0x0607B250) an effect). x5: the chain ran
    0x0607B0FC (3030) -> 0x0607B2B8 (3090) -> 0x0607B4E8 (3150) -> the end routine 0x0607B686: round 0E, scene 6 at
    3229, the hook's skip 0E -> 0A (play 3229). **Mission 2's end on this path: no end movie, results, save or mail**
    (the outro round is where the game would have them: PRG2E is Mission 2's only 0x0601E41C caller); 0x060FFE74 =
    0x62 from 3210 and kept (no scene 0x0A until Mission 3's end re-sets it before its own copy-out).
    **Write watch 0x002FE000-0x002FFFFF from run 2990 to 3899: 0 stores** (no stash at Mission 2's end, so no copy back
    is pending: the copy back runs only in scene 0x0A).
  - **Mission 3** (object 0x060D8550, fight handler 0x060788B8 from ~3690, HP 8): `m3kill.txt` at run 3900: handler
    := 0x06078D20 (the defeat set-up the HP<=0 branch 0x06078BDA calls: it marks the debris table 0x0607C3A0, draws
    their timers from the game's RNG, GBR+0x2D := 7 and pushes 0x06078D70, whose count 0x0607E4EC == 3 calls the end
    routine 0x06078ECC), 0x0601E714 := 0. Not reproduced: two sounds and the boss position stores of that branch.
- Rig (online/rig/lsharness.py, this session): `--state-at RUN` (Beetle's savestate at that run, for inspection:
  the rig cannot resume a session from it, the relay and bot state are not in it); `--br-movie-end` takes a list
  (each movie in turn), and past the list the bot's movie ends with this console's (SYNC mirrored), so later movies
  play to their end on both seats.
  - **Mission 3's end (x6, x7):** the handler poke at 3900 -> 0x06078D70 (3930) -> count 0x0607E4EC = 3 -> the end
    routine 0x06078ECC at run 3975 (round 0F, next scene 0x0A, 0x060FFF94 = 3/4, 0x060FFE74 := 0xCA, then 0x0601E41C).
    **Write watch 0x002FE000-0x002FFFFF from 3880 (x6): 2,699 stores, all at run 3975, all from the hook's stash
    (2,048 at PC 0x060D086E, 651 at 0x060D087E: st_copy / st_swap called by stash_out_a), 0 foreign.** The end movie
    (scene 0F 4025, 10) is long: unskipped, x6's movie had not ended 1,376 runs later. x7 (seat 0 Start at 4045, the
    bot's movie over from 4085): scene 0A 4053 (the copy back), MISSION RESULT 4086, A+C at 4110 -> 0C 4166 ->
    Mission 4 (round 0F) play 4187. **The 0x06080000 block:** md5 2b222803 at 3960 (before the stash), the same at
    4170 (after the copy back at 4053; before Mission 4's load rewrites it: 33a00e04 from 4200): restored. 0x060FFE74 =
    0 from 4200 (cleared by Mission 4's start, as after Mission 1).
- **Mission 4 is not one round:** PRG41's part ends with its own boss (HP byte obj+5, hit-driven; at 0 it pushes
  0x0607B41A, whose timer sets next round 0x12, next scene 0x16 = the BASE SHIP (BSHIP.BIN), 0x060FFF94 = 9/10 and
  scene 0x0F, a movie). So the base ship (and its mail) comes in Mission 4's middle, and the final round 13 (PRG43,
  LASTDATA; its boss's continuous check 0x060785D2: *(obj+0) byte 2 == 5 -> HP 0 and the defeat 0x060786C0, handler
  0x0607859C) is entered from the base ship. **x7 (0F -> 13 by the rig at 4400) and x8 (0F -> 12 at 4400, then 13
  at 4700): both stopped 2-3 runs after the forced load of round 13** (master in the BIOS exception loop 0x06000956,
  PR 0x0603A0EE: the model draw 0x0603451E called from the object draw at 0x0603A0E8; PRG43 loaded, 4,096 of 4,096).
  Round 12 forced from 0F ran 300 runs (PRG41, no boss object: 0 handlers in 0x0607B000-0x0607B1FF over 11 dumps).
  Cause (not proven, ledgered): round 13 is never entered by the game's round advance from a round (0 stores of 0x13
  to GBR+0x15 over 0.BIN and the 15 overlays: PRG41's 0x12 is the only Mission 4 writer); its only path is the base
  ship (scene 0x16), so a forced 0F/12 -> 13 skips the base ship's set-up. Not a hook finding until the natural path
  is run.

## Gate 4: Mission 4 end to end, the M1-3 seat pair (2026-12-17 night; HARNESS br/hstash1, Beetle, emulator tier)

- **Rig (online/rig/lsharness.py):** `--br-poke` addresses take `[ADDR]` (the long at ADDR) with +OFF/-OFF, nested
  (`[060FB094]-4` = the boss object's handler slot); a run may be a span `LO-HI` (every run in it). br/chain.sh = the
  seat-0 chain (m1route + m2kill + m3kill + m4kill [+ XP]).
- **Mission 4's middle boss (PRG41):** the round table 0x0601D78C (0.BIN, one init per round) gives round 0x11 =
  0x0601DD78, which spawns the boss init 0x0607AF00 (HP 8 at obj+5; the boss pointer 0x060FB094). It waits in
  0x0607AFBA (P1's room byte 30) and fights in 0x0607AFE0/0x0607B024; a charged hit's HP 0 (0x0607B180-0x0607B1C0)
  pushes 0x0607B41A, whose 20-frame timer sets next round 0x12, next scene 0x16 and the movie (scene 0x0F).
  br/m4kill.txt at 4500 (round 11 from 4400): handler [060FB094]-4 := 0x0607B41A, +2 := 0x0014, +5 := 0, 0x0601E714
  := 0 (not reproduced: a sound and 0x060473D6). y1: boss 0x060D85B0, round 12 queued at 4530, movie at 4569.
- **After the movie: the Cardio-Core flight, not a base ship.** Scene 0x16/0x17 is BSHIP.BIN's playable ship flight
  ("Entering Cardio-Core", a tunnel run, crystals as lives). Its end: 0x0607FF40, course index 0x060892B6 == 0x10B ->
  0x06078344(0) -> scene := GBR+1 (6: round 0x12 loads). A hit with no crystals (0x06088B79 + 0x06088B77 == 0,
  0x0607DEC0) starts the 100-frame countdown 0x06088B7A -> 0x06078344(12) -> scene 0x0B (game over): y3 and y5 (the
  scripted ship steers nowhere) died at about run 5910. The flight's own A+B+C+Start (0x0607FF12 -> scene 3) is the
  game's soft reset. **Route:** crystals held (br/m4fly.txt: 5470-7900:06088B79:03, the rig's crutch, both
  consoles); y6: the course ran to 0x107 at 8000, scene 6 at 8061, **round 12 by the game's own exit**, 739 runs of
  play, 0 stops.
- **The flight's leave (Lb3, --plant guard, A+B+C+Start held from 4700 in scene 0x17):** steps stopped at 4702,
  0x060003F8 = "GUAR" (the guard ran). Lb2 (the same, no peek) stopped at 4702 too. **Mail:** this scene has none
  (the mail leave on record is Lmail3, MODE SELECT's MAIL); whether "the base ship's mail" means another scene is
  open.
- **Round 12 -> 13 (x7/x8's question):** round 12 is PRG41 again; its exit is the game's next-round object
  0x0603E264 -> 0x0603E2D6 (round := GBR+0x14 + 1, scene 6), which the rig's advance writes the same way. **y7:
  round 13 by the rig's advance at 8300 from the naturally entered round 12: PRG43 loaded (1,024 of 1,024 words),
  599 runs of play, 0 stops**, against x7/x8 (round 13 forced with no flight): 2 of 2 stopped in the model draw.
  x7/x8's cause not isolated (exploration stopped on instruction); the natural path avoids it (1 of 1 run).
- **The final boss (PRG43):** object 0x060D8550 (round 13's init 0x0601DEEC -> 0x06078000); its dispatcher
  0x06078282 steps phases by obj+16 through the table 0x0607824C (entry 7 = 0 -> 0x0607859C, whose check
  *(obj+0)+2 == 5 -> 0x060786C0). y8 at 8400: obj+16 := 7, *(obj) + 2 = 0x060A2002 := 5 -> 0x060786C0 ran (the
  core's collapse), then the real fight (0x0607A6CE, HP byte *(obj+16) = 8, shown through 0x0601E714). Its
  charged-hit branch 0x0607A784-0x0607A7C4 takes HP to 0 -> 0x0607A898, which pushes the defeat state 0x0607A90C.
  y9 at 9000 (br/m4end.txt): handler := 0x0607A90C plus that block's own stores (0x0601E714 := 0, 0x06079C70 := 2,
  obj+12 := 5, HP := 0, *(obj+16)+0x10 := 20, *(obj)+0x30 := 0x80000, *(obj+8)+0x18/+0x1A := 0xD000/0xC000,
  *(obj+4)+1 := 11); not reproduced: one sound. **The end:** round 00 at 9140, scene 0x1E at 9165, the ending movie
  (scene 0x0F/0x10) from 9166, still playing at run 11,500 (unskipped; not run to its end).
  **Write watch 0x002FE000-0x002FFFFF from 8990 (y9): 2,699 stores, all at run 9116 from stash_out_a (2,048 at
  0x060D086E st_copy, 651 at 0x060D087E st_swap), 0 foreign, 0 after 9116 over 2,385 runs: no copy back** (none is
  due: scene 0x0A never comes after the last mission). y8 (8390-10000): 0 stores.
- **stash_back_a between Mission 2's end and Mission 3's end (the review's question):** 0 stores into the hook's
  home over runs 2990-3899 (x5) and 3880-3975 apart from stash_out_a's at 3975 (x6); scene 0x0A (the copy back's
  only scene) absent from 2308 to 4053 in every chain timeline (x5-x8, y1-y9, p13a/p13b). So stash_back_a ran 0
  times there (seat 0, 985 runs, HARNESS). The direct watch on 0x06080000-0x06081FFF was not run (it needs PC
  filtering: the PRG31/PRG33 loads at 3229/3450 write that block).
- **Seat pair p13a/p13b (Missions 1-3, --scripted, seat 0 / seat 1, runs 4300, dumps every 30 from 900;
  br/pair13.sh):** scene timelines equal (40 changes each); **firstdiff as logged: 334 of 4,180 runs differ**
  (2943-3061 in 2-run spikes, 3232-3548, 4096, 4123). Root-caused, both seat-driven view state:
  - 3232-3548: Mission 3's star field (PRG31, handler 0x0607AFA4, 100 objects): +0x30/+0x34 are rewritten every
    frame from the sky's scroll GBR+0x150/0x154 (this console's camera) and read only by its draw 0x0601327E (write
    watch w13b on 0x060D91E0: 14 stores over runs 3225-3245, every one from the handler, PC 0x0607AFCE). A freed star
    node (handler -1, +0x2C still 0x0604ECD2) keeps them until a new owner's init. Named in br_dyn_noise.
  - 2943-3061: the projection's scratch past 0x06009B40 (the noise table above; d13a/d13b dumps at each differing
    run: 1 range of 2 bytes each in 0x06009B48-0x06009B77; the 4096 and 4123 dumps: 0 bytes).
  With the extended noise: **logicdiff over all 110 dump pairs and the 10 spike pairs: 0 bytes outside the noise.**
  The gate's firstdiff needs the pair again (the next run). **owncam (follow camera, --settle 1500-1509,1700-1702:30):
  seat 0 and seat 1 each: modes {0: 21, 4: 7, 5: 52, 7: 26}, 2 settle-skipped, 19 judged, 0 fail.**
- **Seat pair rerun p13c/p13d (the same route, the extended noise):** scene timelines equal; **firstdiff 2 of 4,180
  runs differ (4096 and 4123, Mission 3's MISSION RESULT)**; logicdiff 0 bytes at all 110 dump pairs; owncam seat 0
  and seat 1: 19 judged, 0 fail. **Root cause of the 2 (the instrument, not the game):** each console's hash masks
  br_dyn_noise computed on its own RAM; its freed-node test (handler -1) also matched 16-byte cells of view data
  (0x060E42A0/0x060E42E0/0x060E4320: links 0x10010xxx, not nodes) whose +12 read -1 on seat 1 only, so seat 1 masked
  one more "shading table" (0x0029002F at 4096, 0x002A0036 at 4123: 532 and 765 bytes) than seat 0 (br/dynset.py on
  d13a/d13b's dumps at those runs: under the union of both masks 0 bytes differ). Fix (rig): a node's links must be
  nodes or the list heads 0x060FFFxx (the free list's head 0x060FFFB0 keeps run m1c's freed node); after it the two
  consoles' mask sets are equal at 110 of 110 p13c/p13d dumps and at both spike dumps. The pair's per-run hashes need
  one more run on this rig to show it (the A/B below runs on it).
- **The stale copy back (the review's question), measured directly (w80, the M1-3 route, seat 0):** write watch on
  0x06080000-0x06081FFF over runs 3200-4000 (Mission 2's end 3229, Mission 3's end routine 3975): 711 stores at runs
  3413-3900, all from the game's own per-frame writer (PC 0x0601E12E/0x0601E140/0x0601E144, PR 0x0601DF20, from
  0x06080190 up), **0 from the hook** (stash_back_a's copy stores from 0x060D086E). stash_back_a did not run: no hook
  change.
- **The three-console A/B (br/ab3.sh; abA seat 0; abB seat 1, --cache fast, --jitter 0.4, --window 2; abC seat 1):**
  route scouted (abs1-abs3): Mission 1 (m1route) to its end, the movie skipped at 2300, MISSION RESULT (A,C NEXT
  MISSION / B GAME END) -> B at 2420 -> logos (00/04/02/04) -> the opening movie 2702 skipped at 2720 -> title (03)
  2728 -> MODE SELECT (01) 2906 (STORY MODE / OPTIONS / MAIL "NEW MAIL" / VS MODE) -> 3 Downs (2960-3000), Start
  3020 -> CHOOSE YOUR PLAYER (05) 3163 -> the arena (0C 3444, play 3466: PLAYER1 / PLAYER2) -> 3 test hits on seat 1
  (3520-3600) -> A+B+C+Start held by this console from 3800 (--plant guard). A first launch on the rig before the
  mask fix finished and its output folders were overwritten by the relaunch, unread: it is not a result.
- **The three-console A/B, result (abA/abB/abC, rig after d618becb, HARNESS hstash1 = the release hook cdf30a18,
  Beetle, emulator tier):** all three reached the arena (play 3466), "PLAYER 1 WINS" after the 3 test hits, and left
  at run 3662 by the match end's own leave (0x060003F8 = "GUAR" on all three; the A+B+C+Start hold at 3800 was not
  reached). owncam (follow camera, --settle 1500-1509,1700-1702:30): abA seat 0, abB and abC seat 1: modes {0: 23,
  4: 5, 5: 25}, 2 settle-skipped, **21 judged, 0 fail each**. logicdiff at all 54 dumps (900-2280, 3470-3650) of every
  pair: **0 bytes**. **firstdiff: A vs C (seat only) 17 of 3,545 runs differ (2414-2430); A vs B and B vs C (timing)
  913 of 3,545 (1-853, 1573, 2374-2430, 2761, 3468).** Re-run with dumps at those runs (adA/adB/adC, the same
  hashes, 913/17 again):
  - 1-853 (boot, title, menus; B only): 12 ranges, 125,042 bytes, 0x06082290-0x060AFFFF (the menus' work: buffers
    filled 0x01010180 on A/C, 0x1935F980 on B); equal from the mission's first dump (900). Writer not identified.
  - 1573 and 3468 (B only; the first play run after a round load, 1571, and after the arena's load, 3466):
    0x06034C93-94 and GBR+0x26 (0x060FFC26: 02 vs 00/01) for one run. Writer not identified.
  - 2374-2430 (MISSION RESULT to GAME END; A vs C 2414-2430 as well): 0x06026516-0x0602651B, next to the camera's
    noise 0x060264D8-0x060264E7 (camera statics). Writer not identified.
  - 2761 (B only, the title after the opening movie): 0x060D8070-71. Writer not identified.
  Every one is gone by the next dump and no later dump differs; not yet named as noise (each needs its writer).
- **Mission 4 from its own start (m4s1-m4s5, m4a; save_m4_host.bin):** MODE SELECT's cursor starts on VS MODE; Up x3,
  Start -> CHOOSE YOUR PLAYER (05, 755) -> Start -> MISSION SELECT (0D, 1062: Training space, Missions 1-4,
  password) -> Down x3, Start -> Mission 4's round 0F (play 1277). m4a (the chain's Mission 4 pokes 2,911 runs
  earlier): the middle boss's defeat state ran (1589), but its timer's branch takes GBR+0x49 != 0 (MISSION SELECT's
  single-mission play): no next round 0x12, no movie, scene 0x0B at 1650, then round 11 again (1766, the boss back at
  HP 8). So from MISSION SELECT Mission 4 ends at its middle boss; the flight and the final rounds come only in story
  order (GBR+0x49 == 0). m4b stopped. Mission 4's own seat pair needs Bo's password (if it starts story order) or the
  whole chain pair (Missions 1-4).
- **Mission 4 start save:** br/save_m4_host.bin / save_m4_guest.bin from p13a's bup-after.bin (the game's save at
  Mission 3's results; 34 bytes differ from save_host.bin).
- Release notes: Mission 2's outro is skipped online (as in Bo's mod): no results, save or mail at Mission 2's end.

## The A/B's four transient classes traced (2026-12-17 night; Beetle write + read watches, emulator tier)

- **Instrument.** The rig's core (probe/beetle-watch.patch) now has a read watch too (`lsharness.py --watch-read LO:HI
  --rwatch-from RUN`: every SH-2 data load from the range, grouped per run by CPU, PC and PR, to OUT/rwatch.json) and
  the write watch can start at power on (`--watch-from -1`: the boot's stores as run -1 with their field). The core
  must be built WANT_JIT=0: a JIT build logged 0 loads where the interpreter build logs 653 (positive control rpc3:
  GBR+0x00-0x2F over runs 900-904; rpc/rpc2 on the JIT build: 0). Loads only: SCU and SH-2 DMA reads are not logged;
  the core's log holds 65,536 entries a drain, so a run with 65,536 or more loads may have dropped some (counted below
  as "saturated"). Per-run logic hashes on the read-watch core equal the A/B's own at every run (tbA/tpA vs abA 3,363
  of 3,363; tbB/tpB vs abB 3,364 of 3,364): the watches reproduce the A/B's runs, races included.
- **(a) runs 1-853, slowed console only (125,042 B in 0x06082290-0x060AFFFF):** the opening movie's leftovers from each
  console's own boot, before arming. MOV.BIN (at 0x06078000 then) writes them: its Cinepak frames (0x80RRGGBB longs,
  PCs 0x060819C8-0x06081C94, PR 0x06080CA8), its decoder state (0x060810E4 PR 0x06080F38, 0x06080040 PR 0x0607CFA6)
  and its stream sectors (SH-2 DMA, PC tag DA000000). Boot watches twa1-twa6 (six 4-8 byte windows, A and B, from
  power on): the same writers on both, A for 56 fields to field ~1831, B for 41 to ~1813 (the slowed console decodes
  fewer frames before the title arms the session), so the last frame left differs. Untouched while the title program
  PRGTTL is resident; the first round load replaces them (equal from run 900). Read watch tpA/tpB over 0x06082290-
  0x060AFFFF: **0 loads from the differing ranges over runs 1-853 and 2700-3465 (1,619 runs on each of A and B, 0
  saturated in them)**; the only loads in the range are the drawing lists 0x060AA000-0x060ABFFF and the BUP library's
  work 0x060AD000-0x060AD7FF (both named noise already). Verdict: noise. Masked in rig br_dyn_noise while PRGTTL is
  resident (0x06078000 = 06078040 060780FC): the six ranges, nothing else.
- **(b) runs 1573 and 3468, slowed console only (0x06034C93-94, GBR+0x26):** the map draw's zone: the slave CPU's
  0x060349F0 (called by the map renderer 0x06037690 at 0x060376CE) finds P1's zone from its position and stores the
  zone pair (PC 0x06034A58/5C) and the zone index GBR+0x26 (PC 0x06034A60), once a run (864 stores each, runs 1560-3479,
  tbA/tbB/tpA/tpB, cpu 1). At the first run after a round load (1572, 3467) the slowed console's slave drew before the
  round's positions were set: the "no zone" result (FF FF, index 2) for one run, then the same as A. Readers: GBR+0x26:
  **0 loads over runs 1560-3479 on A and on B** (its one static reader, 0x060250C8 in 0x060250A6, never ran; 0x0600B6xx-
  0x0600BAxx's GBR+0x26 opcodes are data tables); 0x06034C93: only the same draw's zone scan (PC 0x06034A02-08, PR
  0x060349FE, runs 1571-1572, tsB). Verdict: drawing, noise. Masked in BR_NOISE (both ranges). The chain pair carries a
  read watch on GBR+0x26 over Missions 1-4 (below) for the rest of the game.
- **(c) runs 2374-2430, seat and timing (0x06026516-0x0602651B; the cue walk below also writes the camera statics
  0x0602420C+13 and 0x06023724: equal at every A/B dump, their 9 literal sites 0x06023ED6-0x0602429E all in the
  camera module):** the results screen's camera mode 0x06023F08 (PR
  0x060239BE) stores the CD stream's play position (0x0604BEA6: the stream handle 0x0605BEB0 through 0x06060338 and
  0x0606035E: each console's own CD timing) in 0x06026514 (PC 0x06023F20) and its last value in 0x06026518 (PC
  0x06023F14), every run. Readers (tcA/tcB/tcC, runs 2360-2439, 79 runs each, 0 saturated): 0x06023F10 (itself) and the
  camera's cue walk 0x06024028 (PC 0x0602403C/40), which moves only the camera object's mode and position (+0, +36-56)
  and the camera statics 0x0602420C/0x06023724. Verdict: camera (view), noise. Masked in BR_NOISE (0x06026514-0x0602651B).
- **(d) run 2761, slowed console only (0x060D8070-71):** the opening movie's task (MOV's handler 0x060782C0, node
  0x060D8060) counts its wait down in node+0x10 (PC 0x060782D4, PR 0x0600EA76; set to 0x3C at 0x06078396), a timing
  count (4,382 stores on A, 6,652 on B over runs 2703-2728); after the movie the node keeps it until the title frees it
  (0x0600E95C, PR 0x060791E6, run 2762). Readers (td2A/td2B, runs 2690-2765): only the task itself (PC 0x060782C4) while
  the movie ran; **0 loads after it (runs 2728-2765)**. Verdict: noise. Masked in br_dyn_noise while PRGTTL is resident
  (a node whose handler is 0x060782C0: its +0x10-0x11).
- **RED -> GREEN:** logicdiff.py on the adA/adB/adC dumps (100, 850, 1573, 2380, 2400, 2416, 2425, 2761, 3468): before
  the masks 125,042 / 3 / 3 / 6 / 2 bytes as listed above; with them 0 bytes at every dump, A vs B and A vs C. No class
  is read by a simulation step, so no hook change: the release disc (match id F1B4D0BA, Track 01
  bf9e760bb065f2b9a93347ddecc2f520) stands.

## The final three-console A/B (2026-12-17 night; release hook cdf30a18 = HARNESS br/hstash1, Beetle, emulator tier)

- **Route (br/ab3f.sh):** ab3.sh's route (Mission 1 to its end, the movie skipped, MISSION RESULT's GAME END, the logos and
  the opening movie skipped, MODE SELECT -> VS MODE, the arena, play from 3466), then one test hit on seat 1 at 3520 (no
  KO) and A+B+C+Start held by each console from 3560, inside the match. fA seat 0; fB seat 1, --cache fast, --jitter
  0.4, --window 2; fC seat 1. Rig a57b8696; adf088bd came after it: its two masks (a freed node's sky copy, PRGSTF) are
  not reached on this route, and its bot ends a line no earlier than before and differs only when a console's own line
  outruns 200 runs; with 0 differing runs on the old bot, either no line did or all three ended it at one run, and the
  new bot then behaves the same.
- **Result:** all three left at run 3562 (steps stop 2 runs into the hold), 0x060003F8 = "GUAR" on all three (the guard
  ran). Scene timelines equal on all three apart from the rig's poll run at two scene changes inside movies (2307/2308,
  2727/2728: held runs are the same). **firstdiff: A vs B 0 of 3,445 runs differ; A vs C 0 of 3,445; B vs C 0 of
  3,445.** logicdiff at all 51 dumps (900-2280, 3470-3560) of A vs B and A vs C: 0 bytes (102 pairs). owncam (follow
  camera, --settle 1500-1509,1700-1702:30): each seat 18 judged, 0 fail.

## Gate 4: Missions 1-4 as one seat pair (2026-12-17 night)

- **br/chain2.sh NAME SEAT:** pair13.sh's Missions 1-3, then Mission 4 (m4kill at 4500, the movie skipped at 4600, the
  flight's crystals m4fly, round 13 at 8300, the final boss m4end), --scripted, dumps every 30 from 900 to 11490.
- **First pair c4a/c4b: 1,159 of 8,975 held runs differ** (4489-4569, 4641-5716, 7405, 8483). Root cause (bundle trace
  m4va/m4vb, --br-trace 4400-5120; write watch m4wa/m4wb over the node pool): the voice waits. A request object
  (handler 0x060493B8: voice 7, a timeout at +6) asks "has the voice line ended?" (0x0604BDE2 = hook_voice, the
  session's decision) each frame and starts the next line when it has. The session's decision needs every seat's
  bits; in the rig the partner is the bot, which ended each line 200 runs after this console's line started. Mission
  4's line ran longer than that, so the decision fell to each rig console's own line end: seat 1's CD ended it at run
  4488, seat 0's at 4490 (bundles), so the object fired, freed its node and the next line started 1-2 runs apart (the
  free list's order, the freed node's stale timer 0x060D9097, the flight's voice queue 0x06089494-0x060894C3 and the
  stream state 0x06056133 followed). In a real session both consoles see each other's bits and end the wait at the same
  run (br_voice_done), so this is the instrument, not the game. **Rig fix:** the bot is never ahead of the console
  (`br_bot_past`): it ends a line (and passes its point) at the old time only if this console's own line had ended by
  then, else at the next multiple of 64 runs after this console's own end; shorter lines are unchanged. Still a model: two pair
  consoles whose own ends straddle a 64-run boundary would split by 64 runs at that wait; a future pair difference at a
  voice wait gets a bundle trace (--br-trace) before it is called a game split.
- **Second pair c5a/c5b (the fixed bot, to run 32,000):** Missions 1-4 **1 of 8,975 held runs differs (8483)**:
  the sky object (handler 0x060102F0, its +0x18-0x3B the camera's view, named noise) freed at a round change keeps that
  copy in its freed node for one run (node 0x060D8D20, handler -1 at 8483, the next owner's init rewrites it at 8484:
  d5a/d5b dumps). Rig: a freed node's +0x18-0x3B is masked as the sky's (logicdiff 0 at 8483 with it).
  The ending: the movie (scene 0x0F/0x10) from 9166, scene 0x1C at 13599/13601, the staff credits from 13607/13609
  (screenshots: the cast, "Project Manager", "Recording at", ...) to 27294/27296, then the logos (00/04/02/04) and the
  opening movie again at 27529/27531: **the ending and the credits complete and the game returns to its start**. The
  pair's runs after the ending movie were 2 runs apart: each rig console's partner mirrors its own movie end past the
  bot's list, where a real session leaves together (the movie's SYNC wait); the next pair lists the ending movie's end.
- **Third pair c6a/c6b (the ending movie's end listed for the bot at 13650):** Missions 1-4 and the ending movie 0 of
  9,210 held runs differ; both consoles enter the credits at 13652. The credits' runs (13651-27339) differed in 2 bytes
  only, at every credits dump (13700, 15000, 20000, 27000): 0x06082290-91, MOV's decoder state as the ending movie left
  it on each console (class (a)'s first range). Read watch 0x06082290-0x06082E5F from 13600: **0 loads over runs
  13600-27658 on each seat**; the first, at 27659, is MOV itself (PC 0x06080024, PR 0x0607CFA6) in the next opening
  movie. Verdict: noise; masked in br_dyn_noise while PRGSTF (the credits) is resident (0x06078000 = 06078004 4F22D045).
- **Final pair c7a/c7b (rig adf088bd, to run 27,600): firstdiff 0 of 22,899 held runs differ (1-27574)**: Missions
  1-4 (the M1-3 route, Mission 4's middle boss, the movie, the Cardio-Core flight, rounds 12 and 13, the final boss),
  the ending movie, the staff credits to 27339, the logos and the next opening movie. The ~4,700 runs not hashed are
  the movies' steps (each console decodes its own movie and waits at SYNC at its end: by design); the two scene-change
  runs that differ (4569/4570, 13599/13601) are inside them; every held run is equal. owncam judges play (scene 7)
  only: the Cardio-Core flight (scene 0x16/0x17, runs 4641-8061) is not judged; the hook does not change its camera. **owncam (follow
  camera, --settle 1500-1509,1700-1702:30): seat 0 and seat 1 each 40 judged, 0 fail** (modes {0: 42, 4: 7, 5: 52, 7:
  51}; 25 of the judged dumps in Mission 4's rounds 0F, 11, 12, 13). GBR+0x26 (class (b)'s static reader 0x060250C8):
  **0 loads over runs 0-27599 on each seat** (read watch). logicdiff at all 270 dump pairs (900-11490) of c5a/c5b: 0
  bytes. The ending: the ending movie from 9166, the credits from 13652, the logos at 27339 and the opening movie at
  27574: the game completes and returns to its start (emulator tier).
- **The mail leave stands as proven from MODE SELECT's MAIL (Lmail3, GUAR).** The Mission 4 flight (BSHIP.BIN, scene
  0x16/0x17) has no mail scene: it is a playable ship flight, and its A+B+C+Start leave is proven separately (Lb3, GUAR).
  No other mail scene was found on any path run (Missions 1-4 chain, MODE SELECT).

## In-game reset: the game's loads overwrote Aether's stub (found on hardware 2026-12-18; fixed)

**Hardware:** A+B+C+Start in a session went straight to the Saturn logo (no "IN GAME RESET: RETURNING"), the call was
lost (the helper saw no byte after the reset, NO CARRIER 20 s later, then a redial) and the other console went to the
BIOS CD player.

**Root cause (rig, Linux Beetle write-watch core, disc br/cam1 = c444519 HARNESS, seat 0, the three-console A/B route):**
SYS_EXECDMP's guard (menu/launcher/igrguard.c:30-40) sums the stub home 0x06002800-0x06002D47 (0x152 longs) and enters
the stub only if the sum is the seal 0xFFFFFFA5; else (:41-55) it masks interrupts and loops SMPC SYSRES: the Saturn
logo, the modem hung up. The stub home is inside this game's CD read buffer 0x06002000-0x06003FFF. New rig option
`--plant stub` (with `--stub-image`: launcher.elf's .igrstub, sealed as arming seals it) puts a sealed home and a guard
that sums it exactly as igrguard.c does at 0x060003C0 (it marks "STUB" or "SRES" at 0x060003F8), SYS_EXECDMP's cell at
it, when the IP with the hook is in RAM (boot field 355). Run igrA (write watch 0x06002800-0x06002D4B from power on,
boot fields 355-1860 and runs 1-3801): the first store after the plant is at **boot field 842, PC 0x06065E4C, PR
0x06065F84** (0.BIN's strided long copy from the CD data register, called through the transfer dispatcher 0x06065F7E:
the file loader), the whole home each time, then runs 1, 106, 433, 506, 781, 833 and 854 (108,930 stores, all the
master's). The leave at 3801: **"SRES", sum 0xFD1A6BFB**. Run igrB (watch 0x0600026C-0x060003FF): the cell and the
guard are written by the BIOS before the plant and by nothing after it (0 game or hook stores). `--plant guard`'s
stand-in never summed the home, so every "GUAR" leave above proved ls_sysres reached the guard, not that the guard would
enter the stub. Full report: scratchpad br-igr-confirm.md.

**Fix (br_igr.h, hook.c, hook.ld, common/lsnet.h):** hook_boot keeps the home (after the bss is zeroed, before the
game's first load: the first overwrite is at field 842, before the title arms the session at 1861) in three parts:
108 longs at the free end of the tail (0.BIN's load puts zeros there), 128 longs in the 512-B margin under the object
pool (hook.ld .igrm 0x060D3600-0x060D37FF) and 102 longs in the home's bss. lsnet.h's ls_sysres calls a new opt-in
LS_GUARD_PREP() right before its jump to the guard (no other game defines it: their builds are unchanged); this hook's
igr_put puts the copy back only if it still sums to the seal (a damaged copy changes nothing: the guard resets, as
before). Every leave goes through ls_sysres (A+B+C+Start, the host's RESET, a lost call, the game's SYS_EXECDMP exits
via exit_vec, the Versus end). Nothing else the stub needs is in the game's way: its context 0x06001000 and stack are
its own, it writes 0x0027F000 and 0x00200000 (not reads), its path and return longs are in the image, the guard and the
cell are untouched (igrB).

**Memory (release / HARNESS):** home headroom 1,340 -> 920 B with the copy's bss part (408 B), 820 B with the zone fix
below; the test floor is now 768 B (was 1 KB). The rig mailbox (HARNESS only) shrinks from 0x200 to 0x180 B (its last
byte used is 0x173) and moves to 0x060D3480, so the HARNESS build fits (76 B left). The margin: written by the BIOS at
boot fields 10 and 462, by hook_boot's keep at field 595 (PC 0x06003888), then 0 SH-2 stores through the leave (runs z0
and z1 below, margc before the fix); low RAM 0x002A6600-0x002CFFFF was tried
first and is the game's (the decompressor 0x060062B0 writes it at the boot and runs 1, 506, 854: run lowc).

Tests: test_br_igr (4, host: a kept stub is put back byte for byte with the seal's sum, the parts in order whatever
their sizes, a damaged copy is never put back, no copy puts nothing back) and
test_br.Source.test_a_leave_puts_aethers_stub_back_for_the_guard; prove_fail 4 br_igr.h + 3 hook.c + 1 hook.ld +
1 lsnet.h mutations, 0 survived.

**Rig proof (the combined route, Linux Beetle write-watch core, HARNESS disc br/zi1 = this fix and the zone fix below,
--plant stub with the real stub image, both seats):** route ab3d's (Mission 1 to its end, MISSION RESULT, GAME END,
MODE SELECT, VS MODE, the arena from 3466, three test hits, the match's own end): both seats left at run 3662 (the
Versus end's ls_sysres); at the guard the home summed **0xFFFFFFA5** on both and 0x06002800 held the stub's first longs
again (d00b2008 8906d109). Before (br/cam1 = c444519, the same route, b0/b1): 0xAB903CF3, game data at 0x06002800.
(The stand-in's marker read "SRES" in z0/z1 though the sum was the seal: its "STUB" literal was loaded in a branch's
delay slot, which Beetle reads wrong; rewritten without one, run zq: a leave at run 150 marked "STUB", sum 0xFFFFFFA5.)
Seat pair z0/z1: 0 of 3,545 runs differ. Hardware: not yet run (emulator tier).

## The map's zone: black floor and walls (2026-12-18; fixed)

**Cause:** the slave's zone lookup 0x060349F0 (called by the map renderer 0x06037690 at 0x060376CE) reads its player
through its sole literal 0x06034A44 (= 0x060FB064, P1's object; one loader, 0x060349F2, one caller), takes that
object's height layer ((0x70000000 - y) >> 22) and the first pair of the round's table 0x06034C8E holding it, stores
the zone pair 0x06034C93-94 and GBR+0x26, and the renderer draws only that zone's cells. hook.c redirected the map
draw's camera reader (0x06034AAC) but not this one: on seat 1's console the map was drawn for P1's zone, and on either
console for P2's whenever the lookup ran inside P2's camera pass (cam_swap swaps 0x060FB064).

**Fix:** sess32 points the literal at zone_obj, written outside the swaps: cam_leave sets this console's player
(seat 1: P2's object when it is a distinct one in work RAM), view_live P1's (the stock). GBR+0x26 and 0x06034C93-94
are read only by the map draw (class (b) above: 0 other loads): view-only.

**Rig (the same z0/z1 runs; before = b0/b1 on br/cam1; probe/zonesum.py on --br-zone's per-run log):** play runs with
both rangers in RAM 1,750, the two in different zones 91 (runs 1021-1022, 1128, 1503-1570 in Mission 1, 3466-3468 and
3566-3583 in the arena). Before: seat 0 and seat 1 both drew P1's zone in 89 of 91. After: seat 0 drew P1's zone in 89
of 91, **seat 1 drew P2's in 89 of 91**. The other two runs are one-run zone changes (the sample after the field lags
the slave's lookup), the same before and after; P2's zone on seat 0 (the swap race) was not seen in Beetle in either
build (its timing is exact; on hardware the race is intermittent) and cannot happen after the fix (the literal no
longer reads the swapped cell). Seat pair 0 of 3,545. The arena floor's open item above is a different cause (P1 under
the floor, fixed 2026-12-17). Tests: test_the_map_is_drawn_for_this_consoles_players_zone + 3 mutations.

## MODE SELECT's rows and the Versus end (2026-12-18; the user's decisions)

- **The bug (seen by the user on hardware):** with MAIL closed (no mail on the save) MODE SELECT showed STORY MODE /
  OPTIONS / MAIL / VS MODE and vs_menu stepped the cursor over the closed MAIL, so one Down from OPTIONS landed on VS
  MODE (it looked like a double press). The init (PRGTTL 0x06079E7C) caps the cursor at 1 (MAIL closed), 2 (MAIL open,
  0x060EE202 != 0) or 3 (SUB-GAME open, 0x060EE1F6 == 1) and clears only rows 3 and 4 (0x25E5A4C0/0x25E5A5C0 and the
  second plane 0x800 on); the closed MAIL row stays as the title drew it.
- **Fix:** VS MODE is the row after the last open one (br_vs.h br_vs_row: cap 1 -> 2, 2 -> 3, 3 -> 4, else none). With
  MAIL closed VS MODE takes MAIL's row (its scene byte 0x0607A28A = 0x18, its art and attribute in both row tables),
  MAIL's w x h cells are cleared on both planes (row_clear), and no closed row is drawn; with MAIL open all four rows
  show and the cursor stops on each. The row is drawn with the art the task (0x06079F80) gives its cursor row
  (0x0607A1C8) or the others (0x0607A218); a stored cursor past the row is brought back to it. The cursor stepping
  (vs_skip/vs_prev) is gone.
- **The Versus end:** the match no longer leaves to the room. br_vs_step answers BR_VS_MENU once, 3 s after the
  winner, then BR_VS_LEFT; at that step every console calls the game's scene change with scene 0x12 (SCENE_MENU),
  the game's own way back to MODE SELECT: MAIL's EXIT (0x0607927E) and every MODE SELECT row (0x0607A15E stores 0x12 at
  0x0604896B and GBR+1) return there. Scene 0x12's stub (0x06049094, scene table 0x06004208) loads PRGTTL and runs its
  entry 5 (0x06079CD0): FFC1F = 0, the menu task, scene 1. The session goes on; A+B+C+Start is the only leave.
- **Rematch cursor:** the game stores the selected row at 0x06048968 (0x0607A14C) and the next MODE SELECT's init
  starts there; the hook no longer resets it, so after a match the cursor is on VS MODE.
- Tests: test_br_vs 14 (5 new: MODE SELECT once, a new match after it, the VS row by cap, no row on an unknown menu,
  the 3 s show then MODE SELECT); test_br's two Versus/menu source tests rewritten; 98 OK in all. prove_fail 180,
  prove_fail_vs 21 (7 new), prove_fail_logic 9: 0 survived. Release home free 1,288 B (bss end 0x060D30F8).
- **Rig (HARNESS disc br/hmenu1 from commit 517ea5f, Linux Beetle in brrig, br/menu1.sh, the host's save = MAIL
  closed, --scripted):** seat 0 Down at 600 and 640, Start at 700 (shots br/run/mn1_m.png): STORY MODE -> OPTIONS
  (600) -> VS MODE (640), VS MODE drawn in MAIL's row, no MAIL row; CHOOSE YOUR PLAYER (scene 05 at 755). **Seat pair
  mnA (seat 0) / mnB (seat 1)**, Starts 800/840 on both seats, the arena in play from run 1084, the rig's test hits on
  seat 1 at 1150/1190/1230: "PLAYER 1 WINS!" on both, **scene 0x12 at run 1341 and MODE SELECT (scene 01) at 1342 on
  both**, still armed with 2 seats at run 1600 (no leave); MODE SELECT shows STORY MODE / OPTIONS / VS MODE with the
  cursor on VS MODE (br/run/mnB/run001590.png). **firstdiff 0 of 1,599 runs differ (1-1599).**
- **The merged route's A/B byte GBR+0x6D (runs 3683, 4794 of 4,785; the coordinator's follow-up):** a slave draw job's
  flag, drawing only: masked in BR_NOISE (0x060FFC6C-0x060FFC6F, all four job flags). GBR+0x6C-0x6F are the four
  slots of the slave's draw jobs. A model draw (0x0601241A, 0x06013E66; r1/r2 the model, GBR+0x94's matrix) calls
  0x06006F30: a free slot gets the job (its buffer 0x060FE8F8 + N x 0x70: the job's routine 0x06012E96/0x06012D80/
  0x0601480A and the draw's arguments; flag 0xFF) and the slave's loop (0x06006DC8, cpu 1) copies it to 0x060FEE58,
  clears the flag (0x06006E38) and runs it: the same draw code the master runs itself (0x06012468) when all four are
  busy. Read watch (core with the read watch, kitlxr; merged disc br/mt1, br/igrmk.sh, seat pair pr0/pr1, runs
  3600-4799, 1,128/1,129 runs logged, at most 111 loads a run): the flags are loaded only by the requester (cpu 0, PC
  0x06006F36, from 0x06012424 26,071 times on each seat, and from 0x06013E70 11,173 times on seat 1 only: seat 1's
  camera draws more models, ~108 a run) and the slave's loop (cpu 1, 0x06006E3C, 18,375 / 23,185 loads); no other load.
  So each console posts a different number of jobs every run (its own view), and whether a job is still pending when
  the rig hashes a held run is timing; the job buffers (0x060FE900-0x060FEF00) were already named noise. pr0/pr1
  reproduced it: firstdiff 1 of 4,683 runs differ (3683; seat 0 0xFF, seat 1 0; logicdiff 3682 and 3684 0 bytes);
  run 3683 is during the winner's 3 s, before the switch to MODE SELECT (3711). With the mask: logicdiff 0 of 129 dump
  pairs of pr0/pr1 (3683 included); seat pair pc0/pc1 (kitlx, the merged disc, the mask in the rig, runs to 4799):
  **0 of 4,683 runs differ**; seat pair pd0/pd1 with the rematch (A on both seats at 4300/4340, the rematch's arena in
  play from 4584): **0 of 4,773 runs differ (1-4889)**, scene timelines equal. Verdict: noise (drawing), no hook change.
- Not run here (the coordinator's plan: once, on the merged build): the rematch (VS MODE picked again, a second
  match), and MODE SELECT with MAIL open (br/save_mail_host.bin).

## The merged build (br-camera + the in-game reset + the map's zone + br-menu; 2026-12-18): one route, both seats

HARNESS disc br/mt1 (merge 5e0f365; its hook.bin is byte-identical to brcam's build-harness), Linux Beetle, emulator
tier, runs m6 (seat 0) and m7 (seat 1), Aether's real stub image planted and sealed (--plant stub --stub-image), the
seal-checking guard stand-in, --br-zone, --logic, dumps through Mission 1 and around the two seat-pair runs below:
- **MODE SELECT, MAIL closed** (the host's save, the first MODE SELECT, run 433): the cap goes 1 -> 2 (VS MODE in MAIL's
  row); Down at 436 -> cursor 1, Down at 440 -> 2 (VS MODE, the last row), Up at 444 -> 1, Up at 448 -> 0; Start
  picks STORY MODE (456). One press, one row (zone.json's per-run cap/cursor/row).
- **Mission 1** to its end, the two rangers in different zones in 91 of 1,798 play runs: seat 0 drew P1's zone in 89,
  seat 1 P2's in 89 (the other two: one-run zone changes). **Up held** by the walk: GBR+0xC0 (pitch) below -0x1000 in 0
  of 14 (seat 0) and 0 of 21 (seat 1) Up dumps; one 0-cell dump on each seat, run 1572, the round load's first run.
- **MODE SELECT, MAIL open** (after GAME END, 2906): cap 3; Down, Down, Down -> cursor 1, 2, 3 (2966/2986/3006).
- **Versus** from 3466, three test hits on seat 1 -> "PLAYER 1 WINS!" -> scene 0x12 at 3711, MODE SELECT at 3712 with
  the cursor on VS MODE (3) -> Start -> CHOOSE YOUR PLAYER (4005-4006) -> A on both seats -> **the rematch's arena at
  4384** -> A+B+C+Start held by this console from 4900: both seats stopped at 4902 with the guard's sum **0xFFFFFFA5**
  and "STUB" (the stub's path), 0x06002800 the stub's own first longs.
- **Seat pair: 2 of 4,785 held runs differ (3683, 4794), the same byte both times:** GBR+0x6D (0xFF on one console, 0
  on the other), equal again the next run (logicdiff 0 at 3682, 3684, 4793, 4795). GBR+0x6C-0x6F are four "copy
  buffer N" requests: 0x06006F30 takes a free one (flag >= 0), fills its 27-long buffer (0x060FE8F8 + N x 0x70) and sets
  it to 0xFF; 0x06006E38 (the field routine 0x06006DC8) copies that buffer to 0x060FEE58 and clears the flag; the only
  stores of GBR+0x6D are those two sites, no byte load of it in 0.BIN or the overlays. So a request made at a step is
  consumed one field later on one console than on the other at the dump's moment. Run 3683 is in the fade from the
  arena to MODE SELECT (br-menu's scene 0x12 at the match's end), 4794 in the rematch's play. Not masked (the requester
  reads the flags to pick a slot); open for the coordinator.

## The final build (br-camera 1077274: + br-menu f6d09b2, the analog hook br-hook fbf7098, the helper's 4-byte pads; 2026-12-18)

- **Memory:** release home 0x060D3448 (440 B free; the user set the floor to 400 B for this release, the pool cap and
  lsnet's queue unchanged). The HARNESS build no longer fits the rig's 0x180 B mailbox in the home: HARNESS builds cap
  the polygon pool at 0x060CFDE8 (release 0x060CFFE8; the highest entry seen 0x060CF910) and put the mailbox at
  0x060CFE00-0x060CFF7F (in the pool's range the A/B masks); release hook.bin byte-identical. The BIOS area was
  ruled out first (write watch 0x06000400-0x0600102F, run lw: its unwritten bytes hold BIOS code).
- **The combined route, once, on that build** (HARNESS disc br/fm1, runs f0 seat 0 and f1 seat 1, seat 1 an analog 3D
  pad (--br-analog 1), seat 0 digital; Aether's real stub planted and sealed; to run 4902):
  MODE SELECT with MAIL closed: cap 2, Down/Down/Up/Up = cursor 1, 2, 1, 0 (one press one row); with MAIL open: cap 3,
  three Downs = 1, 2, 3. Mission 1: the rangers in different zones in 420 of 2,317 play runs; seat 0 drew P1's zone in
  416, seat 1 P2's in 412 (the rest: one-run zone changes). Up held: pitch below -0x1000 in 0 of 28 / 0 of 45 Up dumps.
  Versus: winner -> MODE SELECT (3712, cursor on VS MODE) -> rematch arena 4384 -> A+B+C+Start at 4900: both seats
  stopped at 4902, the guard's sum 0xFFFFFFA5, "STUB". Analog: this console's up pads carried a stick in 4,815 runs
  (4,771 the script's own), P2 moved by it; the line's bytes 43,783 up and ~22,440 down over 4,902 runs (about 180 B/s
  up, 92 B/s down at 20 runs/s); bundles ahead 6 at every 250-run sample (no creep). **Seat pair: 0 of 4,785 runs
  differ** (br-menu's GBR+0x6C-0x6F masked).
- Noted, not blocking: the rig's local pad check flags 12 runs from 2308 (the mission load after the skipped movie) on
  both seats with 4-byte pads (0 in the 2-byte m6); the seat pair is equal there. Low RAM 0x00249C86/0x00249CA1
  differ between the seats in round 00 (22 of 142 dump pairs, runs 948-1200), equal from round 01's load; the same in
  the 2-byte merged pair (m6/m7): not the analog hook's. The arena's 0-cell dumps (3678-3690 on seat 0, 4788-4800 on
  both) are P1 past the map's edge (z 0x6FEF > 0x6FE0), the known fl2 case; the first match's zone equals the
  pre-fix build's at every sampled run.
- **The final online disc:** S\brtest\final (mkonline from the clean Redump image, the boot library, match id
  9CD26307), Track 01 0ca4e576cddc454cab4f17414fb33735; switchboard.bin stamped LOBBY_VERSION 261214 / LT_COMMIT
  1077274 ("v261214" inside Track 01).

## Black floor and wall pieces near the camera: near vertices clamped (2026-12-18)

**Hardware (the user):** parts of the floor and walls blink black from the start of play, more in small rooms; the
tilt removal and the map-zone fix did not remove it.

**Cause (static, then measured in the Linux Beetle core with a per-PC execution counter, `S\kitpc`):** the model draw
has no near clipping. Each vertex transform (master 0x06013C78 / 0x06013C0C, the slave's draw jobs 0x06014750 /
0x060146E4) marks a vertex invalid when its view depth is under 32 units (`mov #32,r5; shll16 r5; cmp/ge r5,r6; bf`)
or at the far plane GBR+0x308 (992 units); the model draw stores 0 for it and the face tests (table 0x06014460:
`tst r13,r13; bt 0x06014468 / 0x060145A4`) drop every face holding such a vertex. A wall, floor or ceiling face that
passes beside or under the camera has vertices behind it, so the whole face goes and what lies behind shows (black, or
the backdrop). As the camera moves, faces cross that line frame by frame: the blinking. The smooth camera sits closer
than the stock one (camera to P1, median of play frames: offline walk, stock camera 161 units, 2.67% of the faces
tested dropped for an invalid vertex over 1,226 frames; Bo's smooth camera 135 units, 4.47% over 1,784; the published
session build seat 0 135 units, 4.54% over 1,019): the game's own rule, made more frequent by the closer camera; the
per-console camera adds nothing (seat 0's view is the stock camera logic). The map renderer's own cell window (cell
centre depth 50-1070, 0x06037924/0x06037A90) also drops cells beside the camera; relaxing it restored at most 1.8% of
the screen in 10 of 66 sampled frames: not done.

**Fix (mkbr NEAR, 14 words in bo[], applied at boot, BRIP.BIN's tail: 0 resident bytes):** in the two transforms with
the 32-bit matrix, which the map's cells use (master 0x06013C78 via the model draw 0x06013EC0, the slave's draw job
0x06014750 via 0x0601480A), the y-test becomes `cmp/ge r5,r6; bt +0; mov r5,r6` (a vertex under the clamp depth takes
that depth) with r5 a clamp depth read by `mov.w` from a constant halfword of 0.BIN (0x06013EBC = 0x2100, 0x06014932 =
0x1800 raw: 0.13 and 0.09 units); the projection's x/y clamps (+-250/+-200) put the vertex at the screen's border on
its side. Each of the two model draws' fog test (`mov.l @(772,gbr),r0; cmp/ge r0,r1`: GBR+0x304, written equal to
GBR+0x308 in 0.BIN and every overlay, so dead for a valid vertex) becomes `mov.w` of a depth at least the clamp depth
(0x0601403C = 0x2100, 0x06014932) and `cmp/ge r1,r0`: a clamped vertex gets every clip bit (15), so a face of clamped
vertices only is still rejected by the clip-code AND. The divider's quotient GBR+0xBE << 32 / z stays under 2**31
while GBR+0xBE < 3,072 (0x1800 / 2): its largest value over 7,851 rig dumps (Missions 1-4, the arena, cutscenes) is
512 (most often 256). **Not the 16-bit-matrix pair** (0x06013C0C, 0x060146E4: models): clamped there too (the first
build, 28 words), a model face near the camera covered the whole screen for runs 1364-1371 on seat 0 and 1363 on
seat 1 of the round-00 route (no --logic); with the map pair only, those runs equal stock. Tests
test_a_vertex_near_the_camera_is_clamped_not_dropped, test_the_near_clamp_depths (+18 mutations, 0 survived). Home
unchanged (bss end 0x060D3448, 440 B free); BRIP.BIN's tail 0x06003E04 of 0x06003FF0.

**Rig (HARNESS disc br/hnear2 vs br/fm1, Linux Beetle, shots every run 1360-1560):**
- the m1pair route with --logic (round 01 from run 1200): seat pair n0f2/n1f2 0 of 2,279 runs differ (stock
  s0L/s1L 0); fixed vs stock 0 of 2,279 on each seat (view only). Faces dropped for an invalid vertex in
  camera-mode-0 frames: seat 0 1,121 of 138,975 tested (177 of 495 frames) -> 88 (4 frames); seat 1 3,922 of 148,292
  (307 frames) -> 2,569 (75 frames; the rest far-plane). Screen restored (pixels that differ from stock at the same
  run): seat 0 125 of 201 frames > 0.5% (104 > 5%, max 46%), seat 1 119 (111 > 5%, max 55%): mostly the backdrop
  (the window scenery) that showed through near walls, railings and ceilings, and the water shield's bubble;
- the same route without --logic (round 00, black where faces went): seat 0 39 of 201 frames restored > 0.5% (14 >
  5%, max 32%; black filled in 26 frames, up to 24% of the screen), seat 1 5 (max 1.3%); 10 frames on seat 0 with
  new dark area > 0.5% (a dark near wall now drawn over what lay behind it).
- The one-run black count (black in a run but not in its neighbours) is the same with and without the fix on both
  routes (effects and fades dominate it): not a measure of this fix.
- The combined route (igrm.sh: Mission 1 to its end, results, MODE SELECT, Versus, the rematch, A+B+C+Start at 4900;
  Aether's stub planted), each seat on hnear2 and on fm1 with the same arguments: fixed vs stock 0 of 4,785 runs
  differ on each seat; all four left through the guard with the seal (0xFFFFFFA5, "STUB"); shots every 50 runs: 4 of
  97 frames differ > 0.5% on each seat (Mission 1's near ceilings and the bubble, max 12% / 30%), the arena 0.
Emulator tier; on hardware: the checklist's black-flash item.

## The LIMIT bar, crystals and hits online (2026-12-18; hardware report: bar full at LIMIT 100 %, no down at 0 crystals)

Emulator tier (Linux Beetle in brrig). Offline = the probe disc (Bo's words, no hook, one pad); online = HARNESS discs,
both seats idle after the landing (--br-quiet), P2 brought to P1 by its L+R teleport, LIMIT poked where stated.

- **The green bar** is the position of LIMIT (team block +8, 0x060FFEB8) inside its 20 % band (band count +4/+6,
  0x060FFEB4/B6, stepped by 0x060225A6/AC, where the explosions start). Offline it drains 97 -> 6 px over 3,600 fields
  and refills at each step; online the same on both seats (v0.2: 99 -> 7 over runs 1310-2410). At 100 % the next band
  never comes: the bar stays full, offline too (stock). The hook never froze it.
- 0x060FFECC (the accumulator without a writer, named noise) is written by 0x06006DEE through the cache-through
  address 0x260FFECC: not the bar.
- **P2 took no fire, explosion or enemy hit (v0.2).** 14 handlers (TOUCH_SITES in test_br.py; the LIMIT explosion
  0x06046D20, fires, enemies) run the touch test 0x060199E8, which in a session (GBR+0x18) finds P2 too and leaves the
  toucher in r9, then gate on and hurt *0x060FB064, P1. So P2's touch hurt P1 and P2 was never hurt. Measured on v0.2
  at LIMIT 100 % with P2 beside P1: P1 down 8 times in 870 runs, P2 never; every hurt's crystal store into P1's block.
  Fix (touch16, boot-time like Bo's words): each gate reads r9 (`mov r9,r4`), its literal is hurt_touch (`mov.l
  lit,r14`, `jsr @r14`), which points P1's word at the toucher for the stock hurt and back (28 B in the tail).
  Offline r9 is P1: no change. Two more hurts test P1 alone by distance (0x060410D6, 0x06041A88): not changed.
- 0x0603D6F6 (6 calls in the same objects) is not a hit test: it registers the nearest object in front of P1 as the
  lock-on target 0x060FB0A4/0x060FB0A8 (read by the player's shot 0x0602C336-0x0602C81A and the camera 0x06024AEE).
  P1's only; not changed. The explosions are placed around P1 (0x06046F4C/0x06046F8A, literal 0x06046FC0): not changed.
- **A down the pool cannot pay is game over** (the user, 2026-12-18): with the pool at 0 a down cost nothing (the
  respawn's penalty floors at 0) and only both down within 60 steps ended the run, so at 0 crystals nobody died.
  br_down_ends (br_logic.h): pool 0 or the partner down -> hook_death calls the game's own game over (GBR+0x49, scene
  0x0B), on every console at the same step; pool > 0 keeps the respawn for 10. A hit at 0 crystals always has the pool
  at 0 (every count mirrors it), so it is offline's game over; a fall with crystals still respawns.
- Beetle, both seats (brlimit, HARNESS): idle pair fd0/fd1: the bar 99 -> 7 by run 2410, the 20 % step at ~2500,
  P2 hurt by an explosion at 2556 (pool 5 -> 0), P1 hit at 0 at 2558 -> GBR+0x49 -> scene 0x0B at 2608 on both. LIMIT
  100 % pair fc0/fc1: P2 hurt at 2109 (10 -> 0), the game over, scene 0x01 at 2163 on both, the mission again at 2549.
- **Seat pairs:** fd0/fd1 51 of 2,899 runs differ, fv0/fv1 18 of 2,574: at every dump only low RAM 0x00249C86 and
  0x00249CA1 (round 00's, listed under The final build; the v0.2 pair ob0/ob1 the same two bytes, runs 2138-2499).
  **Open, not this fix's: after a game over and the mission's restart the consoles split** (v0.2 og0/og1: both down at
  1501, the mission again at 1938, first difference 2033; this build fc0/fc1: restart 2549, difference 2645): one
  console's camera handler draws two numbers from the game's RNG 0x06023720 (0x060240AA and 0x06024136, its random
  cut list 0x0602417C, counter 0x0602420C+13) and the other's does not. The camera's own state, not the session's,
  decides it. With a down at pool 0 now a game over, this path is common.

## v0.3: the merge, the mission restart's camera cuts, near clipping (2026-12-18)

Emulator tier (Linux Beetle in brrig: kitlx with the write watch, kitpc with the per-PC counter). Release-stage 5f9eed1
+ the near clamp (br-flash 50a55c9) + the touch hurts and the pool's game over (br-limit 650e820).

- **Boot area:** together the two branches ran hook_boot's tail 32 B into the START mailbox (.boot 0x1B0 + bo 0x270 +
  lits 0x2A0 + touch16 0x150 = 0x06004010 > 0x06003FF0). touch16 is read at boot only, so it now sits first in .slow,
  before _keep: hook_boot copies it there before applying it, and the mission end's stash (_keep to _cold_end) does not
  grow. Release: boot 304 B free (0x06003EC0), tail 8 B (0x0606D3F8), home 416 B (0x060D3460, floor 400), cold 596 B
  (0x002FFDAC). The HARNESS build links (bss end 0x060D35D0).
- **The restart's split (v0.2 og0/og1, merged build e0/e1):** after a game over the mission restarts on the stream
  camera: an object whose handler 0x060239B8 (set at 0x0602398C; init 0x06023920 clears its cue state and shuffles the
  cut list, 0x06023EC2) calls 0x06023F08 once a frame. 0x06023F08 stores the CD stream 0x0605BEB0's play position
  (0x0604BEA6, through 0x06060338/0x0606035E: each console's own CD) in 0x06026514, and its cue walk 0x06024028
  advances the cue list against it; each random cut draws two numbers from the game's RNG 0x06023720 (0x060240AA,
  0x06024136). Write watch 0x06023720-0x06023727 from run 1450, pair e0/e1 (game over 1544, restart 1930): the cut
  timer 0x06023724 moved alike, the first random cut came at run 2026 on seat 0 and 2025 on seat 1, and RNG_STATE
  differed at 286 of 3,091 runs from 2025. It is not one of hook_cam's passes: a save and restore of RNG_STATE around
  them (x0/x1) changed nothing, the draws come after hook_cam's restore in the same run (PC 0x060240B2 after
  0x060D1BCA).
  **Fix:** 0x0604BEA6 has one literal in 0.BIN, 0x06023F50, loaded once (0x06023F14); in a session (sess32) it points
  at hook_voice_now, the session's clock the talking model already reads (GBR+0x30C fields x 0x170); offline the stock
  literal stays. 12 B of home (the sess32 entry's stash). What a player sees: in a session the restart's and the
  results' camera cuts follow the frame clock, not the CD's music (e0's first random cut at run 2005, y0's at 1992).
  In a movie scene hook_voice_now returns the voice stream's position (0x0604BEE0), not this stream's: movies step
  nothing, and the stream camera does not run in them. Tests test_the_stream_cameras_clock_is_the_sessions (red
  first) and Retail.test_the_stream_position_has_one_reader (the retail facts), one mutation.
  **Rig:** pair z0/z1 (HARNESS disc brv03run/hm2, --scripted, both idle from 1300, P2 to P1 by L+R at 1400, LIMIT
  poked to 94 % at 1450): an explosion hurt P2 at 1492 (the hurt's store into P2's block 0x060FFE98, PC 0x0602FF62
  as the watch reports it), the game over at 1544, the restart at 1930, play to 3979, then the title and menus: **0 of 4,214 runs
  differ**; the stream camera's 47 cuts at the same runs on both seats, RNG_STATE equal at every run of y0/y1 to 4321
  (the two later ones are in the attract movie, which steps nothing). The agreed camera G.cam[0] equal at 1520, 1540,
  2600-4000 (at 2030 its view-matrix span, a per-console view, 15 bytes).
- **Masks added (rig BR_NOISE), each with its census:** 0x06009CA0-0x06009E9F, the lit vertices' shades (0x06009F5C
  from GBR+0x94's view matrix; literals 0x0600A004, the writer's two loads, and 0x06033D20/0x060346F4/0x060347FC, the
  model draws'; the next literal 0x06009EA0): differed in y0/y1 at 3000-4000 with the views. Node 0x060DB420's freed
  shading table (handler 0x06039F98, the known 0x00249C86/0x00249CA1 class above), at its second home 0x0024B9D4 after
  the restart's reload: 0x0024BA86/0x0024BAA1 (12 vs 11), not pointed at by any node from run 3000, so br_dyn_noise
  misses it. With them, logicdiff y0/y1 0 bytes at 1520, 1540, 3000, 3500, 4000.
- **The combined route** (brv03run/igrv.sh = br/igrm.sh on hm2; seat 1 an analog 3D pad on both consoles, seat 0
  digital; A on both seats at 4300 and 4340; Aether's stub planted and sealed; to run 4902; pair r0/r1): MODE SELECT
  with MAIL closed cap 2, cursor 0 -> 1 -> 2 -> 1 -> 0 (434-454); with MAIL open cap 3, cursor 1, 2, 3 (2966-3006);
  Mission 1 to its end (results 2308-2341); Versus (play 3466, seat 1 hit three times) -> scene 0x12 3711 -> MODE
  SELECT 3712 with the cursor on VS MODE -> CHOOSE YOUR PLAYER 4005 -> the rematch's arena in play 4584 -> A+B+C+Start
  at 4900: both stopped at 4902, the guard's sum 0xFFFFFFA5 and "STUB". Seat 1's pads carried a stick in 4,815 runs
  (4,769 the script's own). 43,783 B up, ~22,550 B down. **0 of 4,785 runs differ.** The rig's pad check: the known
  12 runs from 2308 on both seats.
- **Three routes, not one:** the near-wall counts need the kitpc core, and a game over in Mission 1 would collide with
  the route's position pokes (1500-1700), so the restart is its own pair (z0/z1) and the near-wall frames another
  (n0/n1). Not exercised in one session: a restart followed by Versus and the leave.
- **Near-wall frames** (brflash's m1 route with --logic, kitpc, pair n0/n1, shots every run 1360-1560): faces dropped
  for an invalid vertex in camera-mode-0 frames seat 0 88 of 138,934 (4 of 495 frames), seat 1 2,569 of 148,044 (75),
  as the near clamp's own build (n0f2/n1f2: 88, 2,569); of 201 shots per seat 198 / 194 are identical to it, the rest
  differ in at most 0.1 % of the screen. Seat pair 0 of 2,279 runs differ.

### Near clipping (the user's request): not built, and why

The request: faces that cross the near limit clipped exactly at 32 units, the cut polygon drawn as the game draws
faces, no stretch, the clamp removed. Two blockers, found before any code:

- **Textured faces cannot be cut without stretching.** The model draw writes each face's command word as the face's
  byte | 0x1000 (0x060142F0) and takes the character from the texture table 0x060F3000 by the face's texture index
  (0x0601427A-0x0601428E). The distorted sprite command maps the whole character pattern (CMDSRCA, CMDSIZE) onto the
  four vertices A-D; there is no per-vertex texture coordinate (per VDP1 User's Manual (ST-013-R3) §7.6, §6.7), so a
  textured face cut to a smaller polygon shows the whole texture squeezed into the part kept: the stretch, by
  construction. Only the polygon command (§7.7: no texture) can be cut exactly. The game draws both: command words
  0x1000|kind over its command buffers 0x060E2000-0x060F2FFF in two dumps of pair g0 (runs 2400, 3000; every 32-byte
  slot counted, stale ones included): kind 2 (distorted sprite) 98 and 102, kind 4 (polygon) 111 and 111, kind 1 17,
  kind 6 1 and 16. That count mixes the map and the models (both go through the face loop 0x0601414C and the writer
  0x060142F0); the map's faces alone, the ones the clamp covers, were not separated. Mission 1's corridor frames in
  n0's shots (runs 1400, 1500) look shaded and untextured, so option (2) below may cover most of what the clamp
  covers: not measured.
- **No memory proven free.** Runtime code cannot live in the boot area (dead after the first load; Code space above);
  .slow and .cold cost home one for one through the mission end's _stash; the tail has 8 B; the home has 16 B over the
  user's 400 B floor. The canary-clean holes are not ledger-free: 0x060EE900-0x060EFFFF holds save-buffer bases
  0x060EE970/0x060EEFC0 (static ledger above) and was never measured in mail, the base ship or a save;
  0x060F8800-0x060F8FFF now holds the session's save (lssave.h, 0x060F8806). Both CPUs draw (master 0x06013C78 /
  0x06013C0C, the slave's jobs 0x06014750 / 0x060146E4), so the code and any shared scratch would also have to be
  reachable from the slave, cache-through for anything shared (per Dual CPU User's Guide §7.0-7.2: no bus snoop).

Options for the user: (1) keep the clamp (v0.3 as built); (2) exact clipping for the untextured faces only, the clamp
kept for textured ones, once room is found; (3) textured faces cut into horizontal strips of their character (a strip
of whole rows is itself a character: CMDSRCA moved by rows, CMDSIZE's height cut), only the strip that crosses the
limit clamped, at the cost of extra commands per crossing face; (2) and (3) need a few hundred bytes the ledger does
not have: a runtime census of 0x060EE900-0x060EFFFF through mail, the base ship and saves, or the user's decision on
the floor or the polygon pool cap. The clamp words stay until one of them replaces them.

## Hardware test 2026-12-21: the freeze, consoles and switches, the intro, a hung Saturn in the helper's log

Two Saturns (P1 the host, P2), feed v0.4 (match D3F6BC28). Emulator tier below (Linux Beetle in brrig, the kitpc core),
HARNESS discs from the clean Redump image.

### The freeze (P1 idle at Mission 1's first console, P2 at the start): set aside, not reproduced

- Hardware: P1's Saturn sent nothing from run 5,637 (about 6 min 50 s after the session's start) while P2's went on
  waiting; no desync, no loss before it.
- Rig, 2x2 (runs fA-fD, 9,000 runs each, P1 poked onto the round's one console (type 0x4F, record 107,
  1BA0/6EE0/64A0) at run 1250 and both idle from 1150, crystals poked to 50 so no game over ends the test, dumps every
  1,000 runs): no freeze and no stuck run. fA (v0.4, players apart, this console slowed: 40 % of fields with
  nothing from the helper, a 2-bundle window) to run 5,750; fB (v0.3, the same) 6,000; fC (v0.4, P2 beside P1) 5,750;
  fD (v0.4 apart, no slowing) 6,250; stopped there for the host's load. A hit pushed P1 into the console's reach at
  about run 4,000 in all four (console state 1, P1's byte +14 set), so P1 stood at the console for ~2,000 runs. The
  hardware freeze came at run 5,637 from the session's start (the rig's runs count from the title too), so the rig
  covered about the same span; not the same CD, pads or line.
- Object pool (0x060D8000, 427 nodes of 0x60 B; free list 0x060FFFE0, live count 0x060FFFE4): 116 live at every dump
  of the players-apart runs (106 together); no growth. Its allocation failure returns 0x0600E97C (0.BIN code, T set),
  which a caller that does not test T writes into: an open lead (D17), not seen.
- A first 2x2 at a corridor spot (P1 at 1600/6EDA/6900, no crystals poked) ended in the game's own game over at about
  run 2,750 (LIMIT 34 %, P1 hurt by fire with 0 crystals) and MISSION RESULT: no freeze there either.

### Reading a silent Saturn in the helper's log (sbhelper, its own commit)

The hook waits for a late bundle in lsnet's ls_wait, which sends a STALL packet for the run it waits on when it starts
and every ~0.5 s after (16 x 0x2000 polls), and leaves at once when the carrier drops (A lost call, at the end). A
BR console that waits is therefore never silent. It sends nothing during a load (no step) and VBlank-In runs the pad
step (hook_parse) only when GBR+3 == 0 (0x060065D0), never during a load or a long wait: a keepalive from hook_parse
would stop exactly there, so the hook has none (no LS_KEEPALIVE). The helper's lines, from the moment our Saturn is
silent LS_SILENT_LOG_S (3 s) mid-game:

- `our Saturn (seat N) silent 3.0 s; last packet: run R, a step | a wait's STALL for run R; bundles to it: next B, the
  last sent T s ago; X B sent it since its last packet; bad packets, naks, its rx errors; keepalive no; the other
  seats ...`, then `still silent` every 10 s with the bytes sent it, then either `is back after S s silent` or the give
  up: `our Saturn (seat N) silent 60.0 s at run R (hung: its hook sends no keepalive and it is not waiting); the game
  ends for every seat` (host) / `we leave the game` (seat). ROOM_HUNG_S gives Burning Rangers 60 s: its longest silence
  mid-game in the rig is a mission load, 576 fields (9.6 s), over Missions 1-4, the ending and the credits (run c7a,
  61 scene changes). Every other game with no keepalive is never given up on, as before. **Not in v0.5:** this
  helper rule (commit d8dbc9a) waits for a hardware measurement of the longest silence (Rudger, #15).
- How to read it: last packet `a step` and silence = the console stopped between two steps (a hang in the game or
  the hook, or a load that never ends). Last packet `a wait's STALL` and silence = it stopped inside a wait, where it
  sends every ~0.5 s: its line up is dead (the DreamPi's modem or serial path) or it hung inside the wait. `X B sent it
  since` growing = the line down still takes bytes. `bad packets` / `naks` / `rx errors` rising before = a noisy line.
  The other seats' lines show whether they wait too (their helpers heard, their consoles' life).

### Consoles and switches: either player (the user's report: doors need both players)

- A console (type 0x4F's family, init 0x0603AA60, its state by obj+1 through the table 0x0603B1E0; one per round 00,
  record 107): state 0 (0x0603ACF6) runs the touch test (both players since GBR+0x18 = 1) and sets P1's byte +14;
  state 1 (0x0603AD34) opens it when the touch test finds a player and then P1's heading faces it (0x06008B1C), P1's
  state is 0 and P1's B edge (GBR+0x5E & 0x10) is set: P1's only (static, this session). So P2 alone at a console
  never opens it, and P1 alone does: "it takes both" was P1. States 2, 3 and 10 (0x0603AF34, 0x0603B17C, 0x0603B070)
  walk P1 to it (0x06030208 / 0x060301F0 / 0x060301D8, all *0x060FB064) and give P1 its control back.
- Fix: bo[] (always on; in one player the toucher is P1, as stock): state 0 marks the toucher's byte +14
  (0x0603AD10 `mov r9,r2`), state 1 reads the toucher's heading and state (0x0603AD74 `mov r9,r2; mov r9,r12`, r12
  kept over the atan2, which writes r9; 0x0603ADAC `mov r12,r4`). The B test stays GBR+0x5E: a player's control-block
  copy of its edge (+0x10) is cleared once its byte +14 is set (rig kw2: GBR+0x62 held B at run 1407, P2's +0x10
  stayed 0), so in a session state 1 runs with P1's and P2's pad words exchanged when P2 is within the touch test's
  64-unit sphere (con_entry -> hook_con). States 2, 3 and 10: the player nearer the console when the walk starts (state
  2) is the one walked (P2: P1's and P2's objects and pad words swapped around the stock state, as cam_swap does);
  both players' bytes +14 clear when nobody touches it (1 -> 0) and at state 10. With both in reach the touch test
  finds P2 first, so P2 works it (P1 alone works it as before).
- A shutter's switch (row 3 of the 0x0603B4DC family, 0x0603BD80) and a shutter's hold-open (0x0603BB60, every row)
  box-test P1 alone (0x0603C192 through their sole literals 0x0603BDE0, 0x0603BBE8): both now go through box_either.
- Rig: HARNESS disc h3, P2 poked to 1BA0/6EDA/64B0 (42 units from the console, facing it), P1 at the
  start, B for P2 at run 1400 (bundle 1406): console state 1 -> 4 by 1420 -> 7 -> 9, its flag -2 -> 1 -> -1, GBR+0x43
  1 (the door's scripted camera), on seat 0 (k1f) and seat 1 (k2f). v0.4 with P1 there instead (k0p) opens it the same
  way (the method's control); v0.4 and the earlier builds with P2 there (k1d, k1e) never did. Seat pair k1f/k2f:
  logicdiff equal at all 6 dumps (1395-1640) once the hook's .savetail is named noise (it held the only 6 differing
  bytes, this console's view pointers); on the masked rig the pair again (k1g/k2g): firstdiff 0 of 1,649 runs differ, both
  consoles' console in state 7 at run 1450.

### The intro movie in a session's boot

It plays, in step, and either player's Start skips it on both consoles at one run. The session arms at the movie's first
frame (hook_movie; the scene 0x10 stub's literal is the hook's from boot, in every boot; without a session it only calls
the movie's frame), so its runs, the seat probe's first, are the movie's, and the helper's no-show (90 s) counts to the
movie's start, not past its end. The logos before it are each console's own. The title's first frame arms a session that
had no movie. (Until 2026-12-22 the logos went straight to the title in a session: boot16, gone.)

Two Beetle consoles (rig/twocon.py: FIFO model, 110 ms line, the delay fixed at 7), emulator only:

| Run | The intro left at run | Runs | Checks, desyncs |
|---|---|---|---|
| the second seat's Start at 300, then the title, the menus and Mission 1 | 333, both | 2,401 | 598, 0 |
| the first seat's Start at 500; two bundles lost on each console; one CD 150 ms slower (its intro starts 99 fields later) | 530, both | 901 | 221, 0 |
| the second seat's Start at 300, `--hold`, one CD 150 ms slower | 334, both | 2,401 (2,066 held) | 596, 0 |
| nobody presses; one CD 150-250 ms slower (99 fields later at the intro) | 2,689, both, its own end | 4,840 | 1,207, 0 |

The other console gone in the intro: A+B+C+Start leaves 2 fields after the press. With no session the intro plays to its
end (5,147 fields; retail 5,141), then the title.

Held memory: a skipped intro leaves each console at its own place in the stream, so its sectors (OP.CAK's, 331 of 332
in low RAM 0x00200000-0x002A5FFF) and last frames differ until something loads over them: masked while PRGTTL is in
(br_dyn_noise). 0x0029DC20-0x0029EFFF and 0x0029FDA0-0x0029FFFF keep them into Mission 1, where nothing writes; nothing
else differs at any held step. Loads of them after the movie (read watch 0x0029D800-0x0029FFFF): one pass of the block
copy 0x060104CC at scene 05's load, to video memory (no work RAM byte differs after it). rig/twocon.py --hold
reports them at the mission's first run.

### Rescues by P2

Not reproduced and not root-caused (static only, no rig run finished). The rescue test (0x06039274) is run for P2
as P1 by hook_rescue; its own conditions are within 128 units, the survivor 0-192 units below, the player's state 0
and 5 crystals in P1's block (the pool keeps it equal); the survivor's handler 0x060389A0 runs it only while near_a.
The code around a rescue that is still P1's alone: 0x060393A0 pushes only P1 out of a survivor's body (P2 can stand in
it), and the console's own byte +14 (above). The hardware report needs the survivor (which mission, where) and whether
P2 had 5 crystals, to rerun it on that one.

### The home

The fixes need room the home did not have (v0.4: 404 B free, the user's floor 400 B). No-init variables (cam_regs,
near_cell, warp_p, win2_last, con_p2: 116 B) moved to .savetail at 0x060F8F70, past the session's save (0x76C bytes
from 0x060F8800) in its 2 KB home, which the game's own clear zeroes after hook_boot (canary-clean, census8). HARNESS
builds keep the stub copy's home part under the rig's mailbox (.hbss 0x060CFC00, their pool cap 0x060CFBE8; the
highest pool entry seen 0x060CF910). Release home free: 4 B (floor 400: NOT met; a decision for the user).

### Input delay: the pipeline (static) and the Beetle timing (runs lat0, lat4, lat2, nat_van, nat_hoff)

Per 3-field game frame (FFC02 = 2): the frame wait sets FFC03 = 2; VBlank-Out decrements it and, when it reads 0,
asks SMPC for a command (0x06006784 -> 0x06007164: IREG and SF writes; INTBACK by its use, unverified); VBlank-In runs the pad step (0x06006C26, the parser through
hook_parse) only when FFC03 == 0 (0x060065D0). Stock: the pad sampled by the INTBACK at frame f's end is parsed in
frame f+1's last field and read by frame f+2's input step (0x0601E0A8). In a session hook_parse keeps that parse's word
(G.local), the step at frame f+1's end sends it as run f+1, and bundle f+1+D carries it; take() writes it into the
pad tables and GBR+0x64.. at frame f+1+D's end, read by frame f+2+D's input step: D frames over stock, no extra
pipeline frame, one exchange per game frame (D26), the 4-byte pad in the same packet. After a step that waited, the
next frame has no parse of its own (FFC03 ran down during the wait: the parse and INTBACK happened inside it), so
the run after a wait sends a pad sampled before that frame ran: up to one frame older, as the stock game's own slow
frames do. At 20-50 % of runs stalled that is about 0.2-0.5 frame on average; at ~17 runs/s a frame is ~59 ms, so
delay 4 is ~235 ms over stock.

Measured (Beetle, kitpc core): stock offline (the probe disc, Bo's words, no hook; lat0), A (jump: P1's control-block
state 0 -> 1) from the first field the pad holds it: 4-6 fields, mean 4.8 over 11 presses (B never changes the state).
Session (HARNESS h2, this console seat 0, the rig's fixed delay, A held from a run's first field; lat4, lat2): delay 4:
the state changes in run R+5 every time, 16-17 fields (mean 16.3, 6 presses); delay 2: run R+3, 9-10 fields (mean 9.7).
At 3.2 fields a run there: delay 4 = 11.5 fields (3.6 runs) over stock, delay 2 = 4.9 fields (1.5 runs): N runs and
nothing more (the 0.4-0.5 run short of N is where in the frame the press lands: the session's presses start at a run's
first field, the parse is in its last). No stall in those runs: the stale pad after a wait is not in them.

Native rate (one console, no session, frames counted completion to completion as executions of the game's per-frame
input copies 0x0601E09C / 0x0601E0A8, per 30 fields): vanilla Redump disc (nat_van): menus (scene 01) 3.21 fields a
frame (18.7/s), the attract demo (04) 3.08 (19.5/s), play (07, the training round) 3.16 (19.0/s); our disc unarmed
(nat_hoff, Bo's two players, Mission 1) 3.40 (17.7/s), menus 3.21. Sessions (rig): play 3.00-3.34 fields a run
(18-20/s), menus 3.01-3.03, credits 2.00, movies 1.01 (one run a field). The game is a 20 Hz game in menus and play
(FFC02 = 2); the session does not slow it below its own rate. (The title's scene 03 and movies call the copy several
times a frame: not a frame count there.)

### The adaptive delay (report only, no change)

The hardware log: "input delay 6 -> 8 frames at frame 7 (asks: FARKUS 8, FARKUS2 8)" at the title, then 8 -> 4 over
~3.5 min. sbhelper's Adaptive (DM_ADAPTIVE) counts in runs: a console's ask is its loop (LS_LOOP_Q of its last 600
bundles' round trips) x its measured runs/s + ls_margin, taken from its first wait; LS_FLOOR_RUNS (1,800 runs) keeps
that ask as a floor after the wait that measured it, and each lowering needs LS_LOWER_RUNS (300 runs) of every console
holding more than it needs. At 17 runs/s that is ~106 s before the first lowering can pass the first ask and ~18 s a
step after it: 106 + 4 x 18 = ~3 min for 8 -> 4, as seen. The first ask came from the session's first seconds (the
title, the line's warm-up). Proposal (shared helper, Rudger's review): count LS_FLOOR_RUNS and LS_LOWER_RUNS in time
at the measured rate (30 s and 5 s, as 1,800 and 300 runs are at 60/s), and keep the title's and loads' waits out of
the first ask (Per player has the latter since accd08d). BR's rate itself is ~20 runs/s in menus and play alike (above),
so a menu-sized ask is not a rate mismatch here; movies (60 runs/s) and the credits (30/s) are the phases where the
same delay in runs is a third or two thirds of the time.

### The pool cap: 0x060CFBE8 in every build (the user, 2026-12-21: room for the home, never a dropped polygon)

The release home had 4 B free after the fixes above. The map's polygon pool cap (hook.c POOL_CAP) is now 0x060CFBE8 in
every build (release was 0x060CFFE8; HARNESS builds already had it), and the part of Aether's stub copy that lived in
the home's bss (igr_h, 408 B) sits above the cap at 0x060CFC00 (.hbss) in every build: release home free 412 B.

The cap is the only place a map polygon can be dropped (the stock pool has no bound; past the cap the thunk skips the
entry as the game skips a hidden one). Proof, Beetle (kitpc core), HARNESS disc h4 = the release cap and layout plus a
HARNESS-only probe in the thunk that keeps the highest entry end tried at MB+0x178 (the rig's WATCH2), and the per-PC
counter on the thunks (entries tried: their heads; dropped: their skip labels), both seats:

| Route (runs, each seat) | Scenes | Dropped | Highest entry end tried (seat 0 / seat 1) |
|---|---|---|---|
| chain (11,500): Mission 1 rounds 00-02 and its boss, Mission 2 rounds 05-09 and its boss, Mission 3 to its boss, Mission 4 round 0F, round 11's boss, the Cardio-Core flight (scenes 16/17), rounds 12 and 13 (a game over at 9,033), the menus | 07, 0A, 0C, 0F/10, 16/17, 0B | 0 | 0x060CEA10 / 0x060CDFA8 |
| vs (3,700): Mission 1 to its end, results, logos, the opening movie, MODE SELECT, the Versus arena | 07, 0F/10, 03, 01, 05 | 0 | 0x060CE080 / 0x060CDFA8 |
| lim (2,300): Mission 1, LIMIT poked to 90 % every 40 runs (fires and explosions), crystals held, P2 beside P1 | 07 | 0 | 0x060CEFB0 / 0x060CEE00 |
| a first pass without --logic (pokes off: Mission 1 round 00 only, 3,700 and 11,500 runs) | 07 | 0 | 0x060CF838 / 0x060CECB0 |

3,191,755 entries tried over 13,724 runs that drew the map (the --logic routes), 0 dropped. Highest end seen
0x060CF838: 944 B (39 entries) under the cap. The NOTES' older dump census (every rig dump through v0.2) saw 0x060CF910:
728 B (30 entries) under it. The per-run counts reach 790 entries (more than the cap's 768) without a drop: the pool is
reset more than once a frame (0x060376CC, 0x0603776C), so the end tried, not the run's count, is the measure.
Screens: the vs route on h4 and on the same build with the cap at 0x060CFDE8, a shot every 10 runs: 357 of 357 equal
(and 365 of 365 in the first pass).

**2026-12-22: the margins above are too good.** The scripted walk in Mission 1 round 00 (no pokes, no held steps, seat 0) on
a test build with the cap at 0x060CFA80 wanted 725 entries at run 1581: 15 refused there, 40 over runs 1578-1611 (7 runs;
counted at the thunks' skip labels). A refused entry does not move the pool, so the "highest end tried" stops at the cap
and hides the rest: count refusals. This cap, 0x060CFBE8, holds exactly 725 (the last at 0x060CFBE0): nothing to spare.
v0.5's test build on the same script (the players part from the other run at run 784): 0 refused in three runs (6,397
counted runs, both seats), highest 0x060CF868. So 0x060CFA80 drops polygons; this cap has not been seen to.

Seat pairs on the release layout: Mission 1 to its end and Versus (pv0/pv1, 3,700 runs) 0 of 3,535 runs differ;
Mission 1's console with P2 (k1g/k2g) 0 of 1,649.

### Round 13's debris: a register left over from a crystal's draw (the Missions 1-4 pair's split at run 8,578)

- Symptom (rig): the Missions 1-4 chain seat pair split in round 13 (Mission 4's last round) at run 8,578, on v0.4's
  disc (qo0/qo1) and v0.5's (qc0/qc1) alike: logicdiff 0 bytes at 8,577, then the object pool and low RAM.
- Not the instrument: the two runs' bundles over 8,540-8,599 are equal (t0/t1, --br-trace, 60 of 60), so both
  consoles took the same pads and voice bits.
- At 8,577 both consoles' round script (PRG43's table 0x06079F9C, step 0x0607A250: a sound, the camera's place)
  creates two debris emitters (handler 0x0607C350, list 0x060FFFB0, after a crystal 0x0603CC74). At 8,578 seat 0's
  have emitted their whole scripts (34 and 36 pieces, handler 0x0607C47C) and freed themselves; seat 1's emitted 12
  and 8 and still run. The emitters (0x0607C302, 0x0607C350, 0x0607C3A0) count `add #8,r7` from r7 as the list runner
  (0x0600EA58) leaves it: the previous object's handler's leftover, here the crystal's, whose last act is its draw
  (0x0603C838 -> 0x06012416, the model draw and its slave draw-job slots), so r7 is this console's view and timing
  (static, PRG43 and 0.BIN; the counts from the dumps). A stock-game bug, harmless with one console.
- Why 2026-12-17's chain pair stayed equal through 27,574 runs: no named commit; which object precedes the emitters
  and what its draw leaves depend on the route's timing, which every hook change since moves. Not bisected: the
  mechanism above names the read.
- Fix: in a session each emitter starts from r7 = 127 (`mov #127,r7` for its `add #8,r7`; its scripts hold at most
  36 pieces, so it emits them all in its first frame, as seat 0 did), applied at every wait while PRG43 is in
  (its emit literal 0x0607C340 = 0x0607C47C, the three stock words 0x7708 checked), undone at disarm.
  Test test_round_13s_debris_bursts_alike_on_every_console + 2 mutations. Rig: the same chain pair on the fix (HARNESS h5, v0/v1, 11,500
  runs to the ending movie): **firstdiff 0 of 9,464 held runs differ (1-9,654)**; logicdiff 0 bytes at 8,578 and
  9,000; the three words read E77F in both consoles' RAM at 8,578 and both emitters had finished.
- Other uninitialised-register reads of this kind are not audited (0 of the other overlays searched).

### Room for it

The fix cost 108 B of the home (412 -> 304 B free). lsnet's S (320 B) now sits above the pool cap with Aether's stub
part (lsnet.h's new opt-in LS_S_ATTR; .hbss, zeroed by hook_boot): release .hbss 0x060CFC00-0x060CFED7 under the
same cap 0x060CFBE8 (the proof above stands: it measured the entries tried, 0x060CF838 at most); home free 624 B.
HARNESS builds put .hbss at 0x060CFA00 under the rig's mailbox and cap the pool at 0x060CF9E8 (test builds only;
432 B over the highest end seen).

### Each console's frame time in a session (the rig, Mission 1, both seats over the same 1,376 runs)

Fields a run, seat 0 / seat 1: 3 on 1,155 / 1,132 runs, 4 on 219 / 239, 5-6 on 2 / 5 (means 3.16 / 3.18); the two
differ on 239 runs (17 %); the pair's pace (the slower each run) 3.26. Versus: 3.00 / 3.01. So each console's view
costs it a 4th field on about one run in six, at different runs per seat, and lockstep runs at the slower one: the
faster console waits about one field on those runs (the stall share the hardware log shows, from its own line on
top). A fixed cadence both always meet would be 4 fields (15 runs/s, 33 % longer per run for every frame of delay)
or 3 with the overruns still there: no gain; not built.

### v0.5 (the feed, untested)

Match id 91E8401E (mkdisc's own CRC: built unpinned, read off the disc, then pinned; the same Track 01 both ways),
Track 01 24f65e94724e54615046c9907096905f from the Redump Burning Rangers (USA). The helper lists it with 4-byte pads;
D3F6BC28 (v0.4) stays listed as retired. Changes: the console and door switch for P2, no boot intro in a session,
round 13's debris (Mission 4), the disc's own online save.

### v0.6 (the feed, untested): v0.5's fixes on our own boot chain

Match id FAEFA57E (mkdisc's own CRC: built unpinned, read off the disc, then pinned; the same Track 01 both ways),
Track 01 db4617140bc4ac6b8cc888de998d2497 from the Redump Burning Rangers (USA), switchboard.bin 9e2f4dcd. The hook is
v0.5's source, unchanged (its files load with the game's, so it does not use cdboot.h): hook_boot 1,876 of 2,032 B (156 free), the home's bss end 0x060D3390
(624 B free), .hbss 0x060CFC00-0x060CFED7 as in v0.5. 91E8401E (v0.5) and 2269DA27 (v0.4's hook on our boot chain,
never in the published feed) stay listed as retired, with 4-byte pads.

v0.7 is the same hook and match id with switchboard.bin 7eef3852 (cdwait.h: the CD answer read after a settle): Track 01
b23602cf6e5a00b31e301a4ad7f35bb4. v0.6 went back to the menu at every start on two real Saturns; why is open. v0.8 is v0.7
with cdfail.h's lines in switchboard.bin b5176c47: Track 01 1860502d3b2ef8f141d0f928ae9f06aa.

## The leave while no pad step runs (2026-12-22)

A+B+C+Start was read in hook_parse only, the pad step's parser call. That step needs the main loop: measured on the rig
with the hook as it was, a planted main-loop hang gave one step per ~40 fields and then none (GBR+3 wrapped), and a long
ls_wait gives none at all (LS_WAIT_SPIN keeps the frame counter at 0). The combo held for 1,300 and 900 fields did
nothing (runs red1, red2).

hook_vbl now sits on VBlank-In's first call (0x06006562, literal 0x0600657C: the RNG step a session does without), which
runs every field before any of the game's gates. After 60 fields without a pad step in ls_wait, or 720 anywhere (12 s;
the longest load on the rig is 9.6 s, on two Saturns 8.1 s), it asks the SMPC for the pads every 4th field with the
game's own routine (0x06007164) and reads Start+A+B+C itself, once an answer. Never in play: 0 asks in 1,300 runs with
their loads.

What keeps it off a command of the game's own: SF set, or a clock read wanted or under way (0x060560E0/E4), and it
does nothing; every other SMPC user is main-loop code that finishes in microseconds, and a main loop that has not
stepped for 12 s (or is in ls_wait) is not in one unless it hangs there, with SF set. INTBACK's timing (300 us after
V-BLANK-IN; SMPC User's Manual §2.3, §3) is kept by a delay loop. The rig logs every SF, COMREG and IREG0 write: 0 over
a command in progress in every run. Beetle does not show what a real SMPC does with one: not tested on hardware.

Not covered: a hang with interrupts masked or in the BIOS's exception loop (no vblank runs), and one inside a movie
(MOV.BIN has its own vblank handlers, 0x060785AC / 0x06078660).

Room: G's camera images are their own array in the home's bss, the rest of G and two small functions (.hcode, copied
at boot) sit above the pool cap, in what .hbss leaves. The cap is unchanged. Release home 624 -> 544 B free.

### A modem that reads 0xFF (LS_LSR_GONE)

ls_lsr and ls_arm emptied the FIFO with no bound: a UART whose every register reads 0xFF (nothing answers on the
cartridge bus) held the main loop there for good. Measured with this release hook on a rig with a 16550: every step
stops at once, no STALL goes up, the combo does nothing. Now a drain ends after 64 reads, an LSR of 0xFF is no data, and
120 of them in a row are a lost call, as a dropped carrier is (rig, from run 1300 on, with the
first bound, 8). A read in a wait is about 4 us, so 8 was a 30 us glitch (Rudger); 120 is under half a millisecond.
Opt-in in lsnet.h; the other games' release hooks keep their bytes (all 21 built both ways). Home 544 -> 520 B free.

### The freeze report (LS_STUCK)

On by default in common/lsnet.h; LS_NO_STUCK opts a hook out (every one, for now). Here, with STUCK=1, hook_vbl calls
ls_stuck once no pad step has run for 1 s: S.run not moved for 15 s more in a session, not in ls_wait and not in
ls_send, sends "IGR4 run pc sr pr word cc" (igrdiag.h's line, 54 bytes, one a field when the FIFO is empty), six times
10 s apart, then once a minute, and stops where it is once a step runs. PC, SR and PR are what the vblank interrupted:
longs 30, 31 and 20 from r15 at the handler's first call. The word: the scene, the slave's map job done (0x0603494F), the
slave's queue bytes (GBR+0x3C/3D). It only reports. The line is out
17.6 s after the last step (rig: the 1 s, a last parser call at ~40 fields, 15 s, 54 bytes): the longest load is 9.6 s on
the rig, 8.1 s on two Saturns.
The helper logs a report only in a session, from its own Saturn; its bytes are no sign of life, so the silence log goes
on, and says whether it saw a report and what the last packet was.

Silent by design: a wait (its STALLs say so), interrupts masked, the BIOS exception loop, a movie, a UART that is gone, a
hang in which the pad parser still runs more often than once a second (it restarts the count).

Cost in play: none in the vblank. hook_vbl_entry is the same ten instructions with the report compiled out (LS_NO_STUCK,
built and compared), and it returns before ls_stuck. Outside the vblank: a byte stored before and after each packet and
wait. Measured on Beetle (--cache full, the master's own cycle count from the call to its return; Mission 1, one run a
row, the same script; no Saturn has measured it):

| VBlank-In's call | mean cycles a field in play (max) | fields for runs 1000-1798 |
|---|---|---|
| the hook before the leave (36f0979e) | not timed | 2,797 |
| the leave as first written, no report | 72 (167) | 2,795 |
| the report called every field (dropped) | 287 (600) | 2,805 |
| this hook | 35 (64) | 2,796 |

The dropped one's 8-10 fields more were measured once and are more than its cycles explain: cause unconfirmed. Stopped
(no step runs): 161 cycles a field, and 0.44 ms every 4th field from 12 s on, 11,438 of its 11,686 cycles the leave's own
wait for the pads.

Room: **the report is off in this game's release** (LS_NO_STUCK, 2026-12-22): release home 492 B free without it, 100 B
with it, under the user's 400 B floor, and the room is not to come from the pool (a cap of 0x060CFA80 gave 404 B free
and drops map polygons: The pool cap, 2026-12-22). It comes back only in a home that is neither. `make STUCK=1
B=build-stuck` builds the release with it, for a rig with a 16550; HARNESS=1 has no room for it.

### The rig's build draws what the release draws (2026-12-22)

HARNESS builds had a pool cap of their own, 0x060CF8A8 (690 entries), to make room for ls_stuck and the rig's mailbox under
0x060D0000. At 690 the walk of The pool cap, which wants 725, loses polygons the release draws. Now every build has the
one cap and the one .hbss, and the rig's mailbox is 0x06001400-0x0600157F (hook.ld .mbox, rig/lsharness.py's mb), as in
the release layout's pair above. test_the_rigs_build_has_the_releases_pool_cap pins the three places.
The thunks' HARNESS probe counts the entries each fill of the pool wanted, refused ones too, at MB+0x174, and the most any
fill wanted at MB+0x178 (it was the highest address, which stops at the cap). Over 725 is a refusal. rig/lsharness.py
prints both for every run (pool_line): the most wanted, and the entries refused.

### A lost bundle in a movie

hook_movie asks through ls_ask: a movie's run whose bundle has not come sends STALL at once and every half second, so the
helper sends a lost one again (it did not before; the movie then stood at that run). Its clock is the byte G.mfield: the
wrap asks once more. The home keeps 424 B free (floor 400). One console and the bot, each seat (rig/lsharness.py, the
vs route: Mission 1, the results, the opening movie skipped by seat 1, MODE SELECT, the Versus arena): 3,700 runs, 0 of
3,583 compared runs differ between the seats. Two consoles, bundles lost on each in the intro (150 and 300): G.mfield goes
on while the movie holds its run (the movie's own vblank runs the parser), each hold was asked for and over in 40-41
fields. Not run: a Saturn.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in Mission 1: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
