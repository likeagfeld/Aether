# Changelog

## 0.3 (unreleased)

### Aether Online (experimental)
- A lobby, rooms and online games that every Saturn in a room starts together, over a NetLink or XBAND modem and a DreamPi (or a PC running the NetLink tunnel), at 14,400 bps.
- Saturn Bomberman (2 to 10 players, 1 on each Saturn), Winter Heat 4P (2 to 4), Die Hard Arcade 2P (2) and Guardian Heroes (2 to 6, 1 on each Saturn): R11's switchboard discs.
- Play, watch or wait your turn: seats, a NEXT UP line and watchers, in public or private rooms of up to 16.
- When a game ends, every Saturn goes back to the room by itself.
- Idle players show in the lobby, and a room's game loads with its own box art.
- Nothing dials at power-on unless **Go online at start** is turned on (off by default).
- A phone page to see your room and swap players between seats and watchers.

### On the console
- The game list keeps itself up to date: games added or removed, also inside folders, show up at the next start-up.
- Faster start-up and launches, a smoother start-up animation, and long names that scroll.

### Aether Card Manager
- **Set up Aether Online** installs, tests, updates and removes the helper on a DreamPi or this computer, and shows its recent log.
- **Make Aether Online discs...** makes a game's online disc from your own disc image, straight onto the open SD card. The games, their patches and whether each has been tested on a real Saturn come from R11's switchboard.
- The XBAND & NetLink and Online Homebrew folders, with Add games, drag and drop, and **Gather from my folders...**.

## 0.2 (2026-11-30)

### On the console
- Manage Saves can format a console memory or a cartridge that has never been formatted. The loading screen now tells you when that is needed, instead of skipping your saves without saying why.
- Save folders in Manage Saves show the game's name, as the game list does, instead of its product code.
- Import from Rings / Kai runs in the save manager's popup: pick the games, watch the progress and the folder being read, stop it with B, and see the result. Large cards no longer look frozen while it reads.
- The diagnostics screen (hold L+R, press Start) loads from its own file on the menu disc, DIAG.BIN, which leaves room for more in the popups. If it is missing, the menu says so and carries on. The first popup opened after a diagnostics visit takes a moment longer to load.
- Fixes: the import's first skipped save is shown in full, and the "Import…" label no longer shows as "???".
- **Cheats under JHL:** cheats now run with the JHL loader too, so games that need JHL (such as multi-disc sets) can use them. Only a game whose master code sits in its own program still needs CWX, and Launch Options says so.
- **Cheats for any game:** add your own codes to any game, not only the ones with a cheat list; they run through the standard master code.
- **Multi-disc games are one row:** a set shows once, named by its folder (or its first disc's name without "(Disc 1)"), with an "N discs" tag. Launch Options has a Disc row to pick which disc starts (alternate versions too), remembered per game. Favorites, Recently Played and the game count treat the set as one game. Y Sort has a new "Multi-disc" view that lists only multi-disc games.
- **A larger cheat list:** Pseudo Saturn Kai's full 2024 tables, each game's cheats going only to the disc version they were made for, plus the public Action Replay lists of libretro-database (CC-BY-SA-4.0), GameHacking.org, the erings emulator (GPL-3.0) and CMGSCCC.com's archived pages: 134 more games (598 in all); names with tabs or accented letters are cleaned instead of dropped, and more cheats for most others. A card update keeps your on/off choices, even for cheats the new list renames.
- **Cheat choices:** a public cheat that comes in many copies, one for each character, item or value, is now one cheat with a checklist: Dragon Force's 1,905 cheats become 69, each general a choice, and Panzer Dragoon Saga's 56 "50 of each item" cheats become one list. In the cheat list it shows "Have items · 4 on ›"; press A to open it, tick any number of choices, and for a count, use Left/Right to set the amount each one gives (1, 10, 50, 99 or the list's own). The Card Manager has the same checklist, with an Amount per item, Search, and Tick all / Clear. The launcher arms every ticked choice, within the 30-code limit. A card update keeps your ticks and amounts, and every cheat you had on before stays on.
- **Your own cheats, without a size limit:** up to 255 cheats and 512 codes on any game (every game keeps room for 50 of your own), and no limit on the cheat file. A save on the console only adds the one game's new list to the end of the file, so a power cut never loses what was saved before.
- Cheats and Manage Saves open only as popups now. The launcher's own copies of them are gone, so every game launch reads 26 KB less. If POPUP.BIN is missing from the menu's disc, the menu says so (copy Aether's files again) instead of opening nothing.

### Aether Card Manager
- **Disc sets:** a new editor for multi-disc games. Choose which image is which disc, and which of two versions of a disc launches. You can also tag discs whose headers carry no disc number. "Disc sets to review" lists the sets that need a look.
- **Organize on card:** a disc set can be gathered into one folder, with a "Disc N" folder for each disc. The files are moved, never copied, and nothing is deleted. A PC backup is taken first, and anything that goes wrong is undone, even after a power cut.
- **Saves:** see each game's saves on the card, by slot and generation, under the game's real name. Import saves from Rings and Kai on the PC, with the console's own rules: nothing on the card is ever overwritten, and you pick the games.
- **Cheats:** view, switch on and off, add and edit a game's cheats, with the same rules and checks as the console's cheat editor.
- **Disc info:** a window for each image with its disc header, tracks, file sizes and database entry, including the loader hint and compatibility notes.
- **Safer saves and updates:** Save changes, Prepare and Update check the card's free space and look for files open in other programs before writing anything, and say what to do. A progress bar shows each step, how many files are done, the current file and, when it can be measured, the time left. Cancel stops Save changes, Prepare and Update while that is still safe; it is greyed out while the new files are put in place.
- **Menu settings on the PC:** change the console menu's settings (theme, sound, sorting, filters, loader, saves, cheats, buttons and more) and each game's launch options (saves, save slot, cheats, in-game reset), with the menu's own choices and defaults.
- **Covers:** export every cover on the card to PNG files, or import a folder of images; they are matched to games by file name or product code.
- **Convert disc images:** turn CHD (with your own copy of chdman) and CloneCD images into CUE/BIN files the Satiator can play.
- **Themes:** make a menu theme from any picture, with a preview, and use it straight away.
- The cheat editor's messages read in normal sentence case.
- README: the macOS Sequoia steps for opening the app the first time.

## 0.1 (2026-11-27)

The first release.

- A game menu for the Satiator on the Sega Saturn, with cover art in the game list and on the loading screen.
- Launch Options for each game: loader (CWX or JHL, with Auto picking one per game), saves, save slot, cheats and In Game Reset.
- Saves kept per game on the SD card, with a save manager for the console, a cartridge and the card.
- Cheats, with an editor on the console for adding your own.
- In Game Reset: A+B+C+Start in a game goes back to Aether.
- Disc swapping with the console lid for multi-disc games.
- Plays games from any region.
- Themes, favorites, recently played, and sorting and filtering by name, genre, region and year.
- Aether Card Manager for Windows, macOS and Linux: sets up the SD card, and manages the game library, covers, names and database entries. It also keeps PC backups of your saves and settings, updates itself, and lets you send feedback.
