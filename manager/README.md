# The Card Manager

C# (.NET 10) with an Avalonia window. It puts Aether on a player's SD card, keeps the card's game list and covers up to date, and makes Aether Online discs.

| Project | What it is |
|---|---|
| `VibeMenuCardManager.Core` | everything that needs no window: file formats, scanning, building and saving a card, online discs |
| `VibeMenuCardManager.UI` | the window (`AetherCardManager`) |
| `VibeMenuCardManager.Cli` | `vmcm`, the same work from a command line, for scripts |
| `VibeMenuCardManager.Tests` | the tests of all three |

## Where things are in Core

- `Card/`: the card. `CardScanner` finds the games. `CardBuild` makes the game list and covers of a new card. `CardReader` opens an existing card as a `CardLoad`, on which every edit is staged; `CardSave` writes the edits, a function a step, and undoes all of them if one fails.
- `Formats/`: one file for each file format on the card.
- `Install/`: puts the menu itself on a card (`InstallRun`).
- `Online/`: the list of online games, making their discs (`OnlinePatcher`), the room program in them (`RoomDisc`, `RoomUpdates`), and `Setup/`, the helper on a DreamPi or a computer.
- `Saves/`: the save browser and the import from Rings and Kai. The import does exactly what the console's does and has its parts: `SaveImporter` is `menu/launcher/pgsimp.c`, `ImportGame` and `ImportHighSlot` are `pgsimpgame.c`, `ImportSlot` is `pgsimpslot.c`, `SaveFiles` is `pgsimpfile.c`.
- `Match/`, `Art/`, `Disc/`, `Music/`, `Backup/`, `Update/`, `About/`: matching a disc to a game, covers, disc images, the menu's music, backups on the PC, the app's own update, credits and logs.

## Where things are in the window

- `MainWindow/`: the main window, one file a job; `MainWindow.cs` is its start, `MainWindow.Layout.cs` puts its parts together.
- `OnlineSetup/`: "Set up Aether Online", one file a step.
- Every other window is a file of its own; `Theme*.cs` and `Palette.cs` are the colours.

An edit in the window changes only the `CardLoad`; `Stage()`, called before the change, is what Ctrl+Z goes back to. `CardEdits` says what is staged: `CountChanges` for the Save button, `Describe` for the question before the save. The card is written at Save changes, after `CardWriteGuard` has asked.

## Words

- Entry: a game in the database (`GAMES.DB`), one for all its discs. The player's edits of it are a `UserEditRecord`, kept in `USEREDIT.INI`.
- Own entry: one the player made for a game the database doesn't know (`OwnEntries`, `new=1`).
- Rename (`GameRow.TitleOverride`): the name of one disc in the menu's list, not the entry's title.
- Key: what joins a disc to its entry. A disc without one has no entry, so nothing to edit there until it is matched or added.

## Adding a field to a game's entry

1. `Formats/UserEdits.cs`: the field in `UserEditRecord`, its line in `UserEdits.Fields`, and in `FromForm`. `UserEditsTests.No_field_is_forgotten` finds the field by itself and fails until it is kept everywhere.
2. `MainWindow.Details.cs`: its box, in `EntryBoxes` and with `AddField`; filled in `ShowDetails`, read in `CommitEntryEdit`.
3. `MainWindow.Database.cs`: the same field in the database entry dialog.
4. If the menu is to show it: `UserEdits.Apply`, which puts the edits into `GAMES.DB`.

## Adding a menu setting

`contract/settings.json`, from which `MenuSettings.List.cs` is made and the settings window has its rows: `menu/README.md`, "Adding a setting".

## Building and testing

- `sh tools/managertest.sh` runs all tests in Docker (about a minute); `sh tools/managertest.sh CardBuilderTests` runs those with that in their name.
- On Windows or with .NET 10 installed: `dotnet test manager/VibeMenuCardManager.Tests`.
- `release/package.ps1` makes the packages players download.
- `golden/`: what the console's C code answers, which the save import and the formats are compared with. When such a C file or a file in `tools/omsat` changes, a test asks for the fingerprint to be renewed.

## Things to keep

- The console and the Card Manager read and write the same files. `menu/README.md` lists them, with who writes which.
- Before every write the card is checked to be still the same one (`CardFs.Verify`, `CardTarget`).
- A message to the player is plain; the technical reason goes to the log (`AppLog.Say` takes both).
