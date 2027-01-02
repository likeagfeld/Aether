# The menu

C for the Saturn (SGL), built with `tools/sbuild.py`. What runs on the console:

| Program | Built from | What it does |
|---|---|---|
| `0.BIN` | `app/`, `views/`, `ui/`, `src/`, `runtime/` | the menu itself, on Aether's disc image |
| `ONLINE.BIN` | `app/on*.c` (without `online.c`), `views/on*.c` (without `onlinerow.c`), `src/on*.c`, `../online` | the Aether Online screens and the link; loaded when they open |
| `POPUP.BIN`, `DIAG.BIN` | `pop/` | Cheats, Manage saves, About; the hidden diagnostics screen |
| `LIBUPD.BIN` | `app/libupd*.c` (without `libupdld.c`) | brings the game list up to date at the start |
| `LAUNCHER.BIN` | `launcher/` | swaps the saves and starts the game; the way back to Aether |

## Where things are

- `src/`: everything that needs no Saturn: file formats, lists, layout, text, settings, the online screens' state (`onui*.c`). All of it runs in the host tests.
- `app/`: what touches the console or the card: start-up (`main.c`), card access (`sd.c`), sound (`audio*.c`: `audiomusic.c` reads the music, `audioplay.c` plays it; what else can be done with it, pausing for one, is in `audio.h`), launching, settings on the card (`persist.c`).
- `ui/`: drawing: sprites (`v1.c`), text (`uitext.c`), background and panels (`vdp2theme.c`), cover art (`art.c`), the pad.
- `app/` for Aether Online: `onnet.c` is the program's entry and its keys; `onlink.c` runs the link once a frame and `onglue.c` is the link's state; `onmodem.c` is the call, `onidx.c` the card's reads and when they may be asked, `onprefs.c` its settings. `onparts.h` says which is where.
- `pop/`: `pmain.c` is POPUP.BIN's entry; each popup is drawn by its own `*view.c` with what is in `popaint.c`; `psave*.c` is Manage saves without its picture. `pdiag*.c` is the diagnostics screen, DIAG.BIN's.
- `views/`: the screens. `gamelist.c` is the main loop and the keys; `frame.c` draws one frame; `listrows.c`, `details.c` and `status.c` are its parts; `launchpanel.c`, `launchask.c` and `launchgame.c` start a game; `viewstate.h` is what they share. The start-up is `interstitial.c` with its picture in `istlscene.c`; a launch's loading screen is `loading.c` with `preload.c` (its film read ahead), `loadfilm.c` (the film), `loadsteps.c` (the launch) and `loaddraw.c`. `ondraw.c` draws Aether Online's screens: a file each for the lobby, the room, the lists, the dialogs and going online, `onpaint.c` and `onsignal.c` under them, `onviews.h` says which is where.
- The list screen, by what you see: a row's icon, name, star, flag and disc count, the cursor bar and the scrollbar are `listrows.c`; the logo and clock above, the folder line, the title and the line under it, and the cover are `details.c`; the button hints and the messages at the bottom are `status.c`; the panels behind it all are `frame.c`'s `draw_panels`. `details.c`'s `prepare_details_build` chooses the words of the line under the title; a game's come from `om_meta_line` in `src/uiline.c`.
- `lib/`: other people's code (`satiator`, `saturn-io`); `spikes/`: old hardware trials, not built into anything.

- `launcher/`: `LAUNCHER.BIN`, and the save code that `POPUP.BIN` has too; the next section.

## The launcher

The menu jumps to `LAUNCHER.BIN` and leaves it a block that says what to start (`src/handoff.h`). `lmain.c` checks the block and has the error screen; `lseq.c` is the launch, in numbered steps that the error screen names:

- Steps 1 to 3: the Satiator answers, the game's folder is entered, the disc image's descriptor is written (`ldesc.c`). Then come the save swap, the cheats (`lcheat.c`) and a line about the in-game reset.
- Steps 4 to 8: interrupts and VDP1 go back to what the BIOS expects, and the image goes into the emulated drive. From there on the card can't be read.
- Step 9: the boot, by the loader JHL (`jhboot.c`) or CWX (`cwxboot.c`). It comes back only when it failed.

`lswap.c` calls the swap and shows it, `lstep.c` says the steps, `lpace.c` keeps the eye moving through every card command. The eye and the texts are `lgfx.c`, `lgfile.c` and `lgdraw.c` (`lgparts.h`); they lie in High Work RAM, which step 9 overwrites, so nothing calls them after that. The way back from a game is a launch of the menu's disc, with its save swap; its screen is `lreturn.c`, the start-up's scene without the eye's film.

### The save swap

`om_pgs_run` (`pgsrun.h`) makes the console's memory hold the saves of the game that starts. A marker record in the memory and `SAVES/ACTIVE.TXT` say whose saves are in it; the two must match.

1. The memory is backed up as it is (`pgsbak.c`, `SAVES/_BACKUP`).
2. `src/pgsplan.c` turns "what is in the memory" and "what the launch wants" into a list of operations. Usually: archive the memory to its game's folder, verify that archive, check that the new saves fit, clear the memory, load, write the marker.
3. `SAVES/JOURNAL.TXT` holds the plan and how far it is. It is written before the first operation, after the archive is verified and before the memory is cleared, and deleted at the end.

What keeps saves safe:

- The card only gains files. An archive is a new folder `G<sss>/G<nnnnn>`, whole once `DONE.TXT` is in it; the newest whole one is the folder's current set (`src/savegen.h`). A file is written under another name, read back and renamed.
- The memory is cleared only after each of its records was found on the card, byte for byte.
- What the backup library calls damaged or not there is asked for a second time; two different answers stop the launch. Before a save that is damaged is deleted or written over, the whole memory goes to `SAVES/_QUARANTINE/DAMAGED/<n>/MEMORY.BKR`, 32 KB as an emulator keeps them.
- A record whose name is no text stays in the console's memory through every swap, as Aether's own and Kai's do; each launch says so.
- An error of the card or of the library never counts as an answer: not as "no such file", not as a folder's end (`om_sdw_list_end`), not as a number of bytes.
- An operation that fails before the clearing leaves the memory alone. One that fails later is undone: cleared, the old set loaded, the old marker written.
- After a power cut the next launch finds the journal. It goes on where the journal stands, if the memory is still the one the journal names (`resume_swap`).
- A memory that Aether did not leave (another menu, a lost marker) is copied to `SAVES/_QUARANTINE/<n>` and the general set comes back.
- Two versions of a save are never merged by date. The one in the memory counts; the other is kept in the set's `ALT/`, and the player is told once. `ACTIVE.TXT` and `SAVES/GENLIST.TXT` list the versions that were loaded, so that a save deleted in the game stays deleted. In a memory without the marker that counts only while a loaded save is still there unchanged: a console whose battery died, another console, or a player who deleted all of the general saves look the same, and there they come back: `ACTIVE.TXT`'s "B" line keeps which ones, and the launch that loads them again says so.

Which file is which, from the top down (`pgsparts.h`):

| File | What it has |
|---|---|
| `pgsrun.c` | a run: the journal found, the memory opened, the launch described, the swap or the same slot again |
| `pgsswap.c` | a plan run, undone, resumed; the quarantine of a foreign memory |
| `pgsops.c` | the operations |
| `pgscheck.c` | the checks that the memory is on the card; the number of the next archive |
| `pgsset.c` | one folder's saves against the memory; the memory copied into a folder |
| `pgsstate.c`, `pgsvers.c` | the journal, `ACTIVE.TXT`, `GENLIST.TXT`, the marker; the versions they list |
| `pgsbram.c`, `pgscard.c` | the memory's records; the card's names, folders and files |
| `pgsutil.c` | text and single card commands, for the backup and the import too |

`POPUP.BIN` has the rest: Manage saves (`svmgr.c`, `svcard.c`) and the import from Kai and Rings (`pgsimp*.c`, `pgsimp.h`).

`test_pgsrun`, `test_pgsbak` and `test_svmgr` run all of it over a card in a folder and a memory in a table, with a power cut or an error at every write; `test_saveerr`, `test_svmgrerr` and `test_imperr` with an error at every command. What only a real Saturn can show is in `launcher/TESTING.md`: the steps to go through before players get a change here.

Prefixes that don't name their file:

| Prefix | File |
|---|---|
| `om_ut_`, `om_uf_` | `ui/uitext.c`: text on the screen; `src/uifont.c`: its fonts |
| `om_v2_` | `ui/vdp2theme.c` |
| `om_istl_` | `views/interstitial.c`, the start-up's scene |
| `om_tween_`, `om_toast_`, `om_c555_` | `src/anim.c` |
| `om_ba_`, `om_bs_` | `src/bootanim.c`, `src/bootstream.c` |
| `om_lbg_`, `om_lbp_` | `src/loadbg.c`, the loading film's file |
| `om_mus_`, `om_ring_` | `src/sndfmt.c`, `src/sndmix.c` |
| `om_libw_`, `om_fpacc_` | `src/libidx.c` |
| `om_cp_`, `om_ced_` | `src/cheatpak.c`, `launcher/chedit.c` |
| `om_ds_` | `src/discset.c` |
| `om_sess_`, `om_call_` | `src/onsess.c`, `src/oncall.c`: online or not; how a call stands and why it failed |
| `om_pd_`, `om_su_`, `om_ret_` | `pop/pdraw.c`, `src/setupid.c`, `launcher/relaunch.c` |
| `lu_` | `app/libupd*.c` |
| `card_`, `bram_`, `set_`, `state_`, `swap_`, `versions_` | `launcher/pgs*.c` (`pgsparts.h` says which) |

## Building and testing

- **While you work: `sh tools/hosttest.sh test_browse` runs that one test in a second.**
- `sh tools/hosttest.sh` runs every host test in Docker (2 minutes the first time). Nothing runs `views/gamelist.c` and its parts there, nor most of `app/`, `ui/` and `pop/`: `sh tools/hosttest.sh compiles` only compiles them, against the names in `host-tests/stub_sgl/sgl.h` (a new SGL call gets its line there), so a wrong call or a missing include shows.
- `sh tools/sbuild.sh --app` builds the disc image, `--launcher` the launcher. Both need the image in `docker/README.md`.
- Stand-ins the tests share are in `host-tests/fake_*`: the card (`fake_satiator.c`), the save memory (`fake_bram.c`), drawing and text (`fake_screen.c`), the console around the modem (`fake_console.c`), the helper (`fake_onnet.h`). In `fake_screen.c` and `fake_console.c` a test's own function goes before theirs; what a view newly calls gets its stand-in there, once. `python3 menu/host-tests/prove_fail_menu.py` puts known faults into the code and expects a test to fail for each.
- `--app-fake` builds a menu that carries its own small card and a pad script, for an emulator without a Satiator: `cd tools && python -m omsat.fakecard --help`.
- A new `.c` file in `src/`, `ui/`, `app/` or `views/` is built without being listed. Its name says for which program: `on*.c` in `src/`, `app/` and `views/` is ONLINE.BIN's (three are the menu's: `ONLINE_MENUS_OWN`), `app/libupd*.c` LIBUPD.BIN's. A function of the menu or SGL that ONLINE.BIN calls stays in the menu by itself. One in `pop/` goes into `POP_OS`, and into `DIAG_SRCS` if it is DIAG.BIN's. One in `launcher/` is LAUNCHER.BIN's, unless `POPUP_ENGINES` names it; POPUP.BIN has those in `POP_LAUNCHER`. If it runs only while the screens are up, `launcher.ld` lists it. In `tools/sbuild.py`, `COLD_OS` lists the files built for size: put it there unless it runs every frame.

## The files on the card (`/aether`)

| File | Written by | Read by |
|---|---|---|
| `SETTINGS.INI` (its settings: `contract/settings.json`) | the menu, the Card Manager | both |
| `FAVS.TXT`, `RECENT.TXT` | the menu; the Card Manager when it renames or moves games | both; in `RECENT.TXT` a first line `#from /Favorites` names the list its first game was started from, a comment to all but the menu (`src/plist.c`) |
| `PERGAME.INI` | the menu, the Card Manager | both |
| `USEREDIT.INI` | the Card Manager | both; the menu (`LIBUPD.BIN`) only the sections `[MATCH]` and `[DISCSETS]` |
| `CHEATS.PAK` | the Card Manager; the Cheats popup adds a game's new record at the end | the menu, the launcher |
| `LIBRARY.IDX` | the Card Manager; `LIBUPD.BIN` when folders changed | the menu |
| `GAMES.DB`, `ART.PAK`, `ONLINE.IDX` | the Card Manager (or `tools/omsat`) | the menu |
| `ONLINE.INI` | the menu | the menu |
| `SAVES/` | the launcher, Manage saves; `ACTIVE.TXT` (whose saves the console holds) by the launcher alone | the launcher, the menu |

The Card Manager has its own code for each of these (`manager/VibeMenuCardManager.Core/Formats`). A list of game paths that it doesn't know goes wrong when it renames a game.

## Adding a setting

1. `contract/settings.json`: the setting, where its line is to stand in the file, with its row in the Card Manager (`"manager"`). Then `cd tools && python -m omsat.gen_settings`. That is all for reading, keeping and writing it in both programs, and for the Card Manager's window. The code uses it as `s->key`. The keys under a game's `[section]` in `PERGAME.INI` (`src/pergame.c`) and `USEREDIT.INI` are not settings and don't stand in `settings.json`: `loader`, `cheats`, `saves` and `igr` are the name of a setting and of a game's own choice.
2. If the menu shows it: its row in `src/overlay.h`, what its keys do in `src/overlay.c` (`settings_key`), its label, the label's width (`setting_label_cap`) and its value (`setting_value`) in `views/ovdraw.c`, and the scripts in `app/fake/fakepad.c` that count presses down to a row below it.
3. If it takes effect at once: `apply_changed` in `views/gamelist.c`.

`host-tests/test_settings.c` and the Card Manager's `MenuSettingsTests.cs` each hold a whole file: the new line goes there too.

## Adding a filter

1. Its setting, as above, with `"menu": "Filter"`.
2. `src/overlay.h`: its row or rows (`OM_FLR_*`); `src/overlay.c` `filter_key`: what Left, Right and A do there. `views/ovdraw.c` `draw_filter`: the row.
3. `src/browse.c` `om_browse_set` keeps it, `src/libsort.c` `om_entry_passes` decides. What it needs of a game goes into `om_sortkey`, and every byte there is 2 KB of the Saturn's memory: `region` has three bits free.
4. `views/prefs.c`: `apply_sort_filter` hands it on; the "FILTER ON" line knows it.
