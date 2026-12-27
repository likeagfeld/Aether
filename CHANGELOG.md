# Changelog

## 0.3 BETA 7 (unreleased)

### Aether Online (experimental)
- Lobby and rooms over a NetLink modem and a DreamPi or PC (14,400 bps): everyone starts together and returns to the room afterwards.
- Games: Blast Chamber, Burning Rangers, Death Tank Zwei, Die Hard Arcade, Fighters Megamix, Fire Pro Wrestling S, Guardian Heroes, Keriotosse, Radiant Silvergun, Saturn Bomberman, Three Dirty Dwarves, WarCraft II and Winter Heat. The README's table says which have been played on real Saturns.
- Aether Online Lite: the online discs also play from a burned CD-R or another drive, in the same rooms.
- Everyone plays with the host's save: a console the save did not reach no longer starts without it. It tries three times, then says so.
- The host's save travels packed, and is sent up again only when it has changed, so games that share one start sooner.
- Delay: a new room starts on Adaptive. The host can pick Fixed, At breaks or Per player, where each player's delay follows their own link, not the slowest one.
- A+B+C+Start leaves a game, in every game; the host's ends it for everyone. A player who left a room is no longer shown in it.
- Everyone in a room needs the same version of the game's online disc.
- Update the discs in the Card Manager. Update the menu too: without it there is no ping, and a ping limit doesn't count for you.
- A Saturn that loses its call during a game goes back to the room by itself in more games, the newer ones among them. In the others that player plays on alone.
- A watcher gets a port only once their game runs and is up to date. The room says who isn't ready yet, and the game never stands still for it.
- A WarCraft II room holds at most 12 people, watchers too. Every other room holds 16.
- The host can set a ping limit for the room, off by default. Two players on modems see about 230 ms, some 185 ms when both have a US NetLink on the new menu and discs. So with a host on a modem, 150 shuts out every modem player and 200 shuts out most of them.
- Play, watch or wait for the next game; public or private rooms; a phone page for seat swaps.
- Back from a room's game, Aether goes straight to the room without re-checking the game list.
- No dialling at power-on unless **Go online at start** is on.
- The lobby keeps one waiting entry on the community matchmaker instead of one per player; when that player leaves, the next takes over within seconds.
- Online discs boot through Aether's own loader and launcher; a launch, from the disc or from the Satiator, waits for a CD drive that has spun down after minutes in a room.
- A room offers only the games everyone in it has (a Lite disc has just its own game); a refused pick or Start names who lacks it.
- A player with no online games on their card no longer holds up a room: they sit out, are told why, and the others start without them. An SD card that isn't answering is said as that, and its player is back in once it answers.
- Every player shows what they are doing, in the players list, the room and on the phone page: in the lobby, in someone's room, loading, playing, returning, reconnecting, or offline after 30 seconds off the call.
- Alone in a room with a game picked, the room's news line says "<game> needs 2 players" until someone joins.
- In a room, **Z** (on a Lite disc, **C**) shows the room list without leaving your room; **B** goes back.

### On the console
- The game list updates itself at start-up, including games inside folders.
- Faster start-up and launches; long names scroll.
- Aether can be started from another menu (Kai, Rings) instead of being the main menu. The first start that way explains where saves are kept; Saves Per Game starts off there. Not yet tried on real Saturns.

### Aether Card Manager
- **Set up Aether Online** installs and updates the helper on a DreamPi or this computer.
- **Make Aether Online discs...** makes a game's online disc from your own image, straight onto the SD card, and shows **Update available** when a patch changes.
- Classic Online and Online Homebrew folders.
- **How should Aether start?** As your main menu, or launched from another menu, which keeps its own `/autoboot.iso`. Updates keep your choice.
- A card with no `/menu.bin` can get the official Satiator menu. A `/menu.bin` already on the card is never changed.
- A lobby update goes onto the online discs already on the card at **Save changes**, with no remake.
- **Aether Online Lite: make a disc for another drive or burning...** makes a Lite disc; **Check for updates in a folder...** remakes it when its patch changes.
- The menu music is a separate one-time download, offered when a card is prepared.
- An update replaces only the Card Manager's own files. Coming from 0.2 or an earlier 0.3 beta, download this version by hand once from the Releases page.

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
