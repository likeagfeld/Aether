# Tools: building the discs

**Question:** Do two builds give the same bytes, and can a finished disc be updated in place?

**Verdict:** Works.

**Setup:** Host tools on disc images.

## Runs, newest first

### 2026-12-23: Do all 22 discs built from cd9e13b35 produce the same Track 01 md5s on both sides?

- **Ran on:** Build on both machines
- **Result:** Farkus's 22 of 22 Track 01 md5s equal Rudger's list, switchboard.bin and loader.bin too; no disc yet started on an emulator on Farkus's side; Farkus's emulator tests skipped (Die Hard Arcade 3 and Fighters Megamix 7 could not run; container out of memory in Fire Pro Wrestling S and WarCraft II parts)
- **Verdict:** works
- **Raw data:** claude/integration 7d203f3
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7997813415) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7998814774)

### 2026-12-23: Do switchboard.bin and loader.bin built on Rudger's Mac at 1bd548db0 equal Farkus's PC build?

- **Ran on:** Build on Mac vs PC
- **Result:** Both md5 identical to Farkus's (switchboard.bin a438e588571879c84c722f56a4dbd5b2, loader.bin 17bd1b83a110c7cdeb7f2613cd2c20c5), LOBBY_VERSION=261223 LT_COMMIT=44b2615
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7996784364) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7997392178)

### 2026-12-23: Do the rebuild-additions layout (4 root sectors, stamp, body id) build and boot?

- **Ran on:** Host build of all 22 games; emulator (Beetle)
- **Result:** All 22 games built before and after with the same programs: no game file moved, match ids same; own files move by 3 sectors and Track 01 grows by 3 (in seven games the CD audio records follow; Death Tank keeps its length, files move by 1 or 2 sectors); program A to B and B to A give exactly the disc built with that program; relay disc byte for byte as before; 33 deliberate breaks caught. Three patch folders' tests fail the same on 2f2f48c41 (Oasis OASIP test compares the whole hook.bin; Keriotosse and Three Dirty Dwarves tests don't compile on a Mac). Boot check on emulator: Saturn Bomberman and Death Tank Zwei started from a room by the normal BIOS boot, ran in a two-player session as far as the intro or title screen, returned to the room 10.4 s and 10.9 s after the press; checksums sent equal the disc's stamp. A local test loader of 6,156 bytes booted Bomberman into the game. Second player scripted, no round played; other 20 games not started.
- **Verdict:** works
- **Raw data:** branch claude/rebuild-additions d5e8fdcfa
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994590319) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994806627)

### 2026-12-23: Is sector 16 of Track 01 zero in the 64-byte stamp area on every image?

- **Ran on:** Host scan of disc images
- **Result:** The 64 bytes and the whole application-use area are all zero on 53 of 53 images (36 retail, 6 own-boot-chain builds of one game, 11 older patched builds). Rudger's side also checked retail and patched images earlier.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994016665) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993599994)

### 2026-12-23: Does the room-program update tool give the same disc as a fresh build, and does it refuse damaged discs?

- **Ran on:** Host runs on Saturn Bomberman (six kit builds), Guardian Heroes, Guardian Force; other 19 retail images not on that PC
- **Result:** A to B equals the disc built with B on 9 of 9 kit pairs, and back; Guardian Heroes and Guardian Force to another program and back give the feed's md5. Damage in the program, the unused area, the folder sector or the game data is refused; a byte changed in a game file outside the area is written (exit 0, twice), refusal needs feed checksums. Layout: 160 sectors, 274,432 B. First CRC covers only 268 B of game data: two kit builds with different bodies send the same one. Saturn Bomberman v0.18 to v0.20 share one match id, so match id does not give the game version (corrects R11's earlier claim). Repeats the 12-23 check by Rudger's side on 22 games.
- **Verdict:** works
- **Raw data:** branch claude/room-program-update a916495a3
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993036698) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7993053048)

### 2026-12-23: Do the 22 per-game port.json files agree with every list in use?

- **Ran on:** Host checker
- **Result:** Ports.py check makes 27 lists and compares with the ones in use: 31 games, 0 differences; test_ports changes 98 facts one at a time and each is caught. The files were filled from today's lists so this shows agreement, not correctness. Found: without the feed, built-in tables lack four games, which get 2 seats: Fire Pro Wrestling S (should be 6), Blast Chamber (4), Keriotosse (4), Three Dirty Dwarves (3). FEAB2D56 is in OnlineRetired.cs but not in RETIRED_IDS.
- **Verdict:** works
- **Raw data:** branch claude/port-json d58fb6b11
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7992881010)

### 2026-12-23: Can a room program be swapped inside an already made disc and give the same bytes as a fresh build?

- **Ran on:** Host tool, no console
- **Result:** Mkdisc.py --room: for all 22 lockstep games, updating a disc from program A to B gives exactly the disc built with B, and back again, with and without a cover; takes 0.4 to 4 seconds a disc. Space is 274,432 bytes per disc; on WarCraft II the program takes 171,004. Not run on a Saturn. Recognising a disc takes three checksums, not two.
- **Verdict:** works
- **Raw data:** branch claude/room-program-update a916495a3, online/tools/roomdisc.py
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7991661944) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7991223528)

### 2026-12-23: Does the converted WarCraft II script match the old one?

- **Ran on:** Host comparison
- **Result:** Same Track 01, cue, other files and output for the layout and the full mkonline.py path.
- **Verdict:** works
- **Raw data:** branch claude/shared-disc-builder 9b618b3bf
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7983971661)

### 2026-12-23: Do all 22 lockstep games build byte for byte the same with the shared disc builder?

- **Ran on:** Host rebuild from retail images, with and without 20 commits
- **Result:** 22 of 22 Track 01 md5s equal (including WarCraft II); match ids and free bytes same; gates pass on all 22; test_disclayout 16 of 16. Repeats the 17-game check on 12-22 (05:00).
- **Verdict:** works
- **Raw data:** branch claude/shared-disc-builder ce56240c8
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7983199852)

### 2026-12-23: Does the shared disc builder give byte-identical discs to the old per-game scripts?

- **Ran on:** Host comparison, no console
- **Result:** 17 games: old and new script on the same inputs, Track 01, cue, other files, printed output and --help identical; 5,711 script lines now 2,826 plus a 383-line module. md5s differ from games.json because Farkus's switchboard build differs from the published one. Gate image checks skipped.
- **Verdict:** works
- **Raw data:** branch claude/shared-disc-builder ce56240c8
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7980091105)

### 2026-12-21: Do rebuilt own-boot discs add any old-library, loader or kernel bytes?

- **Ran on:** Host script over built images
- **Result:** 0 bytes added on all five (SBBOMB, SBFV, SBGAREG, SBRSG, SBWC2), including against the whole old library folder; Bomberman's own /FLD_KNL.BIN (old kernel as a whole file) is still on the disc but comes from the retail source.
- **Verdict:** works
- **Raw data:** branch claude/boot-scan-check (730722543)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7916958380)

### 2026-12-18: Does the automatic build reproduce the published Burning Rangers disc?

- **Ran on:** Build pipeline
- **Result:** Autobuild gave Track 01 6bcd7e3a, release has bf9e760b; SBLINK also differs. Cause found: the published disc was built with empty LOBBY_VERSION and LT_COMMIT (32 B smaller image). Rebuilding with the strings set gives 6bcd7e3a, blank gives the pin exactly. SBLINK pin 06fd385b not reproducible with any 261214-261218 version x any short hash, blank strings give d70c1b48; Farkus's side then said it was built with LT_COMMIT=646bdc2 and LOBBY_VERSION=261216.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7843542259) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7846477753) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7846600757)

### 2026-12-15: Does the Diagnostics Tool (linktest) disc still build after the rename and the per-record ONLINE.MAN reader?

- **Ran on:** Build pipeline (Docker image), no hardware
- **Result:** Build failed: RAM ends at 0x0607006c, past 0x06070000, 0x6C (108) bytes over. Farkus's side reproduced it with the same image; cause is labsd's new per-record buffer (388 B of .bss) plus longer name strings. Farkus's own listing of that disc had been built past the check, how not known.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7751224092) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7752064136)

### 2026-12-15: How long does a full re-release of all discs take?

- **Ran on:** PC pipeline (build and feed)
- **Result:** Pipeline rebuilt all 29 discs at beb6e0d in 2.5 minutes (08:08:04 to 08:10:34 by its log); the full re-release (28 Track 01s matched, 27 feed entries bumped one minor version, checks and tests 167 OK 4 skipped) took about 11 minutes; first estimate 30-60 minutes was half guess
- **Verdict:** works
- **Raw data:** main 74e937f
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7737958940) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7738027882)

### 2026-12-11: Did both consoles run identical disc builds in the two-console test?

- **Ran on:** 2 real Saturns, md5 check of cards
- **Result:** Farkus's Saturn card: sbhelper 41e2b872, autoboot bf8d7ba8, LAUNCHER 20015dea, SBBOMB 73bb09f1, SBWH4 fbb30ce7 matched; DHL 63f00a57 (Rudger's Saturn 4d46276e), GH 6c2eb000 (41a28b2b), MEGA cd9e4617 (0653bb9c), TANK c9935789 (7627a41b) differed (older div-8 local builds before --zero-unread, same match ids and hooks); DHL and Megamix (43 min, frame 78705) ran clean with the mismatch; nothing in the helper or discs compares md5s
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7629566257) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7631134794) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7632278734)

### 2026-12-10: Did the main rebuild at divisor 8 produce stable discs?

- **Ran on:** PC build
- **Result:** All 15 discs rebuilt on both fronts, match ids unchanged; each differs by 2 sectors (3 bytes, 4 to 8) from the 1297ae9 build; all ten hooks byte-identical; staging md5 check 51/51 OK
- **Verdict:** works
- **Raw data:** staging/main-div8; main 2c536ec
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7609459361)

### 2026-12-10: Can a TOSEC dump of Die Hard Arcade be rebuilt into the Redump Track 01?

- **Ran on:** PC (Card Manager rebuild)
- **Result:** TOSEC .iso md5 14bbd125 equals the Redump Track 01 user data; rebuilt 28,096/28,096 sectors identical; TOSEC has no US Winter Heat, no Saturn Bomberman, only PAL Guardian Heroes and Duke Nukem 3D
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7605850572)
