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
- `app/`: what touches the console or the card: start-up (`main.c`), card access (`sd.c`), sound (`audio*.c`: `audiomusic.c` reads the music, `audioplay.c` plays it), launching, settings on the card (`persist.c`).
- `ui/`: drawing: sprites (`v1.c`), text (`uitext.c`), background and panels (`vdp2theme.c`), cover art (`art.c`), the pad.
- `app/` for Aether Online: `onnet.c` is the program's entry and its keys; `onlink.c` runs the link once a frame and `onglue.c` is the link's state; `onmodem.c` is the call, `onidx.c` the card's reads and when they may be asked, `onprefs.c` its settings. `onparts.h` says which is where.
- `pop/`: `pmain.c` is POPUP.BIN's entry; each popup is drawn by its own `*view.c` with what is in `popaint.c`; `psave*.c` is Manage saves without its picture. `pdiag*.c` is the diagnostics screen, DIAG.BIN's.
- `views/`: the screens. `gamelist.c` is the main loop and the keys; `frame.c` draws one frame; `listrows.c`, `details.c` and `status.c` are its parts; `launchpanel.c`, `launchask.c` and `launchgame.c` start a game; `viewstate.h` is what they share. The start-up is `interstitial.c` with its picture in `istlscene.c`; a launch's loading screen is `loading.c` with `preload.c` (its film read ahead), `loadfilm.c` (the film), `loadsteps.c` (the launch) and `loaddraw.c`. `ondraw.c` draws Aether Online's screens: a file each for the lobby, the room, the lists, the dialogs and going online, `onpaint.c` and `onsignal.c` under them, `onviews.h` says which is where.
- `lib/`: other people's code (`satiator`, `saturn-io`); `spikes/`: old hardware trials, not built into anything.

## Building and testing

- `sh tools/hosttest.sh` runs every host test in Docker (2 minutes the first time); `sh tools/hosttest.sh test_browse` runs one in a second. No test covers `views/gamelist.c` and its parts, apart from a few that read the source.
- `sh tools/sbuild.sh --app` builds the disc image, `--launcher` the launcher. Both need the image in `docker/README.md`.
- `--app-fake` builds a menu that carries its own small card and a pad script, for an emulator without a Satiator: `cd tools && python -m omsat.fakecard --help`.
- A new `.c` file in `src/`, `ui/`, `app/` or `views/` is built without being listed. One of ONLINE.BIN's goes into `ONLINE_APP`, `ONLINE_MSRC` or `ONLINE_VIEWS` (else it lands in the menu); a view also into `ONVIEWS` in `host-tests/Makefile`. One in `pop/` goes into `POP_OS`, and into `DIAG_SRCS` if it is DIAG.BIN's. In `tools/sbuild.py`, `COLD_OS` lists the files built for size: put it there unless it runs every frame.

## The files on the card (`/aether`)

| File | Written by | Read by |
|---|---|---|
| `SETTINGS.INI` (its settings: `contract/settings.json`) | the menu, the Card Manager | both |
| `FAVS.TXT`, `RECENT.TXT` | the menu; the Card Manager when it renames or moves games | both |
| `PERGAME.INI` | the menu, the Card Manager | both |
| `USEREDIT.INI` | the Card Manager | both; the menu (`LIBUPD.BIN`) only the sections `[MATCH]` and `[DISCSETS]` |
| `CHEATS.PAK` | the Card Manager; the Cheats popup adds a game's new record at the end | the menu, the launcher |
| `LIBRARY.IDX` | the Card Manager; `LIBUPD.BIN` when folders changed | the menu |
| `GAMES.DB`, `ART.PAK`, `ONLINE.IDX` | the Card Manager (or `tools/omsat`) | the menu |
| `ONLINE.INI` | the menu | the menu |
| `SAVES/` | the launcher, Manage saves; `ACTIVE.TXT` (whose saves the console holds) by the launcher alone | the launcher, the menu |

The Card Manager has its own code for each of these (`manager/VibeMenuCardManager.Core/Formats`). A list of game paths that it doesn't know goes wrong when it renames a game.

## Adding a setting

1. `contract/settings.json`: the setting, where its line is to stand in the file, with its row in the Card Manager (`"manager"`). Then `cd tools && python -m omsat.gen_settings`. That is all for reading, keeping and writing it in both programs, and for the Card Manager's window. The code uses it as `s->key`.
2. If the menu shows it: its row in `src/overlay.h`, what its keys do in `src/overlay.c` (`settings_key`), its label, the label's width (`setting_label_cap`) and its value (`setting_value`) in `views/ovdraw.c`, and the scripts in `app/fake/fakepad.c` that count presses down to a row below it.
3. If it takes effect at once: `apply_changed` in `views/gamelist.c`.

`host-tests/test_settings.c` and the Card Manager's `MenuSettingsTests.cs` each hold a whole file: the new line goes there too.

## Adding a filter

1. Its setting, as above, with `"menu": "Filter"`.
2. `src/overlay.h`: its row or rows (`OM_FLR_*`); `src/overlay.c` `filter_key`: what Left, Right and A do there. `views/ovdraw.c` `draw_filter`: the row.
3. `src/browse.c` `om_browse_set` keeps it, `src/libsort.c` `om_entry_passes` decides. What it needs of a game goes into `om_sortkey`, and every byte there is 2 KB of the Saturn's memory: `region` has three bits free.
4. `views/prefs.c`: `apply_sort_filter` hands it on; the "FILTER ON" line knows it.
