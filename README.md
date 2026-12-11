# Aether

Aether is a game menu for the Satiator on the Sega Saturn. It shows your games with cover art, keeps saves per game, launches games from any region, and takes your Saturn online with **Aether Online**.

Aether Card Manager is its PC app (Windows, macOS, Linux). It sets up the SD card and manages covers, names, backups and online discs.

![Aether in action](docs/images/demo.gif)

## Contents

- [Features](#features)
- [Getting started](#getting-started): [Putting games on the card](#putting-games-on-the-card), [Supported disc images](#supported-disc-images)
- [Aether Online (experimental)](#aether-online-experimental): [Online games](#online-games), [What you need](#what-you-need), [Set up the helper](#set-up-the-helper), [Play, watch or wait your turn](#play-watch-or-wait-your-turn), [Making online discs](#making-online-discs), [Glossary](#glossary)
- [Controls](#controls)
- [Command line](#command-line)
- [FAQ](#faq): [Getting started](#getting-started-1), [Card Manager](#card-manager), [On the console](#on-the-console), [Aether Online](#aether-online), [Troubleshooting](#troubleshooting)
- [Known issues](#known-issues)
- [Credits and licenses](#credits-and-licenses)

**Legal:** Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided. Sega Saturn and the game names belong to their owners; see [Credits and licenses](#credits-and-licenses).

## Features

- **New in 0.3: Aether Online (experimental).** A lobby, rooms and online games that every Saturn in a room starts together, over a NetLink or XBAND modem and a DreamPi. Idle players show in the lobby, a room's game loads with its own box art, and when a game ends every Saturn goes back to the room by itself. Nothing dials at power-on unless you turn on **Go online at start** (off by default). See [Aether Online](#aether-online-experimental).
- **New in 0.3:** the console keeps its game list up to date by itself. Games you add or remove, also inside folders, show up at the next start-up, with no slow rescan.
- **New in 0.3:** faster start-up and launches, a smoother start-up animation, and long names that scroll instead of being cut off.
- Cover art in the game list and on the loading screen
- Launch Options for each game: loader, saves, save slot, cheats, In Game Reset
- CWX and JHL loaders, with Auto picking one per game
- Saves kept per game on the SD card, plus a save manager for the console, cartridge and card
- About 10,600 public cheats for 600 games, on both loaders, with item checklists and your own cheats
- In Game Reset: A+B+C+Start in a game goes back to Aether
- Multi-disc games: one row per game, a Disc picker, a multi-disc sort, and disc swapping with the console lid
- Plays games from any region
- Themes
- Card Manager: game library, covers, database edits, PC backups, online discs, self-update, and feedback

<img src="docs/images/boot-scan.webp" width="400" alt="Starting up"> <img src="docs/images/games.webp" width="400" alt="The game list, with Aether Online at the top">

## Getting started

1. Download Aether Card Manager for your PC from the [Releases page](https://github.com/likeagfeld/Aether/releases).
2. Format the SD card as FAT32 or exFAT, and copy your games onto it (see [Putting games on the card](#putting-games-on-the-card)).
3. Open the Card Manager, pick the SD card and click **Prepare SD Card for Aether**.
4. Put the card in the Satiator and power on.

### Putting games on the card

Give each game its own folder, with all its tracks inside. You can put those folders straight on the card or group them into folders of your own, up to 8 levels deep:

```
SD card
├── NiGHTS into Dreams (USA)/           one disc: one folder
│   ├── NiGHTS into Dreams (USA).cue
│   ├── NiGHTS into Dreams (USA) (Track 1).bin
│   └── ...
├── Shooters/                           your own folder, shown as a folder in Aether
│   ├── Radiant Silvergun (Japan)/
│   │   ├── Radiant Silvergun (Japan).cue
│   │   └── Radiant Silvergun (Japan) (Track 1).bin
│   └── Batsugun (Japan)/
│       └── Batsugun (Japan).iso
├── Enemy Zero (USA)/                   several discs: all of them in one folder...
│   ├── Enemy Zero (USA) (Disc 1).cue
│   ├── Enemy Zero (USA) (Disc 1) (Track 1).bin
│   ├── Enemy Zero (USA) (Disc 2).cue
│   └── ...
├── Panzer Dragoon Saga (USA) (Disc 1)/ ...or one folder per disc
│   └── Panzer Dragoon Saga (USA) (Disc 1).cue, .bin
├── Panzer Dragoon Saga (USA) (Disc 2)/
│   └── ...
├── AetherOnlineGames/                  online games (made by the Card Manager, see Aether Online)
├── XBAND & NetLink/                    XBAND and NetLink discs, in Japan/ and USA/
├── Online Homebrew/                    NetLink homebrew
└── aether/                             made by the Card Manager: Aether itself, saves, covers (leave it alone)
```

- A folder with exactly one `.cue` or `.iso` in it, and no folders inside, shows as one game, named after the folder.
- Any other folder shows as a folder you can open. Its games are listed by file name.
- A game can also sit loose in a folder, next to other games. It is then listed by its file name.
- A multi-disc game's discs can share one folder or have one folder each, next to each other. Keep "Disc 1", "Disc 2" and so on in their names. The Card Manager links them into a set (it checks each disc's own header, so the right discs are paired); Aether then shows the set as one row with an "N discs" tag, and the console lid swaps discs.
- The three online folders are reached from the **Aether Online** row at the top of the list, not from the root. The Card Manager's **Gather from my folders...** moves the online discs you already have into them.
- Aether skips `/aether`, the root `/SAVES` folder (Satiator Menu Kai's saves), hidden files and the Satiator's own files (`menu.bin`, `autoboot.iso`, Rings' folders).
- After you add, remove or move games, just start the console: Aether finds the changes and updates its list. Then open the card in the Card Manager to give the new games their covers (it offers **Update card** when games have no cover yet) and to link new multi-disc sets.
- A big collection reads faster when it is split into folders. Keep any one folder, especially the root, to a few hundred items.

### Supported disc images

- **Works:** `.cue` with `.bin` or `.wav` tracks (MODE1/2048, MODE1/2352, MODE2/2352 and AUDIO; several tracks or files are fine), and plain `.iso` with 2048-byte sectors.
- **Not supported:** `.cdi`, `.chd`, `.mds`/`.mdf`, `.ccd`/`.img`/`.sub`, and zipped or 7z images. Convert them to CUE/BIN first: the Card Manager's **File > Convert disc images...** does CHD and CloneCD (`.ccd`/`.img`).

## Aether Online (experimental)

*Online play is brand new and still being tested, so expect a few rough edges. If something goes wrong, please tell us with **Help > Send feedback...** in the Card Manager or on the [issues page](https://github.com/likeagfeld/Aether/issues).*

![Aether Online in action](docs/images/online-demo.gif)

With a NetLink modem and a DreamPi, the **Aether Online** row at the top of the game list takes you online. A on it opens the Aether Online popup: **Connect** goes online, and the three online folders below it hold your online games, XBAND & NetLink discs and NetLink homebrew.

<img src="docs/images/online-popup.webp" width="480" alt="The Aether Online popup">

Online play runs at 14,400 bps on both XBAND and NetLink modems.

Online, you land in the **lobby**: rooms on the left, each with its game's cover, and free players on the right. **New room** opens a room of your own at once; pick its game in the room with Y, then Start. A on a room offers **Play**, **Watch** or **Cancel**. A room can be public or private (invite only), and holds up to 16 people: the game sets how many play, and the rest wait their turn or watch.

- **The room screen.** The seats, a numbered **NEXT UP** line and **WATCHING**, each with its count. Everyone shows signal bars and a ping, and long lists and names scroll.
- **Room settings.** **Room** (Public or Private) and **Delay** (the input delay) are rows at the top right of the room. The host moves up from the seats to reach them, seated or watching, and changes one with Left, Right or A. Everyone else sees them there.
- **Seats and Ready.** Take an open seat with A, then press Y when you're ready. The host picks the game, can move players between seats, and presses Start.
- **Everyone starts together.** After the host's Start, every Saturn in the room counts down 5 seconds, listing every seated player, and boots the game at the same time.
- **Play, watch or wait your turn.** See [below](#play-watch-or-wait-your-turn).
- **Leaving.** A+B+C+Start in a game leaves it; the game goes on for the others. The host's A+B+C+Start ends it for everyone and brings everyone back to the room.
- **Back to the room.** When a room's game ends, every Saturn goes back to the room by itself. B stays offline instead.
- **Host online.** A game in AetherOnlineGames starts from a room: its Launch Options' first row, **Aether Online**, opens a room of yours for it, going online first if you're offline (no question; the first time it asks for your name).
- **The link test.** The games in AetherOnlineGames start from a room, except R11's link test disc (SBLINK), which has a plain Launch; when it exits, Aether calls again as after a room's game.
- **Live seat swaps from your phone.** The helper serves a companion page at `http://<your-dreampi-ip>:7926/` (the setup wizard shows the exact link). The host can see the room and swap players in and out of seats, even while a game runs.

<img src="docs/images/online-lobby.webp" width="400" alt="The lobby, with room covers"> <img src="docs/images/online-join.webp" width="400" alt="Play, Watch or Cancel">
<img src="docs/images/online-room.webp" width="400" alt="A Bomberman room: ten seats, NEXT UP and WATCHING"> <img src="docs/images/online-room-next-up.webp" width="400" alt="A room with the NEXT UP line and WATCHING">

### Play, watch or wait your turn

In a room you can be in one of three places:

- **Play:** take an open seat with A, then press Y when you're ready.
- **Watch:** stay in the room without a seat. You keep watching, even when a seat frees up.
- **Wait your turn:** join the wait line, and you get the next free seat when a game ends.

Switch any time: press A on yourself and pick **Watch**, **Join the wait line** or **Leave the wait line** (on an open seat, **Take this seat**). The host can move people between seats and watching, even during a game from the phone page. Anyone who joins while a game is running watches until the next game.

### Online games

| Game | Players | Tested on a real Saturn |
|---|---|---|
| Saturn Bomberman | 2 to 10 (1 on each Saturn) | Not yet |
| Winter Heat 4P | 2 to 4 | Not yet |
| Die Hard Arcade 2P | 2 | Not yet |
| Guardian Heroes | 2 to 6 (1 on each Saturn) | Not yet |

The list and each game's tested status come from R11's switchboard; the Card Manager shows the same. Guardian Heroes is made only from the US Redump dump (TOSEC has only the European release). Every Saturn in the room needs the same online version of the game, watchers too. The online games are R11's [switchboard](https://github.com/R11/switchboard) discs. The Winter Heat (W17) and Die Hard Arcade (H8) XBAND patches, the NetLink tunnel and the matchmaking server service are by [eaudunord](https://github.com/eaudunord). More credits are in [CREDITS.md](CREDITS.md).

### What you need

- A Saturn NetLink or XBAND modem, and the Satiator with Aether 0.3.
- A DreamPi (or a PC running the NetLink tunnel) with the Aether helper, installed by the Card Manager (see [Set up the helper](#set-up-the-helper)). Aether dials **7926**, the same number as R11's switchboard.
- Your own disc image of each online game, turned into its online disc by the Card Manager.
- Most home routers need nothing set up. If other players can't link to you, forward UDP port 20011 to your DreamPi (or the PC running the helper).

### Set up the helper

The helper is a small program that answers your Saturn's call. It runs on your DreamPi or on a PC running the NetLink tunnel, and the Card Manager installs it for you. Like the rest of Aether Online, the setup is new and experimental.

**On your DreamPi**

1. Open Aether Card Manager and click **Set up Aether Online** in the sidebar (or **File > Set up Aether Online**).
2. Pick **DreamPi**, and enter its address, SSH port and login (on a stock DreamPi, user `pi`). Click **Connect and preview**.
3. The first time, check the DreamPi's fingerprint and click **Trust this computer**.
4. Read the preview of what will change (nothing has been changed yet), then click **Install**.
5. When it says **Aether Online is ready**, click **Test connection**: every line should be green.

![Set up Aether Online on a DreamPi](docs/images/setup-dreampi.gif)

**On this computer** (Windows, Mac or Linux)

1. Click **Set up Aether Online** in the sidebar.
2. Pick this computer's card (marked **This computer**). The wizard checks Python and the install folder; point it at your NetLink tunnel folder (the one with `netlink.py`).
3. Click **Preview**, read what will change, then click **Install**.
4. When it says **Aether Online is ready**, click **Test connection**.

![Set up Aether Online on this computer](docs/images/setup-this-computer.gif)

Afterwards, **Manage** shows the helper's status, and can test, update or uninstall it, or show its recent log. The helper is R11's switchboard helper: the Card Manager installs it and **Manage > Update helper** updates it from R11's switchboard, using a new version only after checking it still works with Aether. The helper keeps dial code 7926 in place, and the wizard shows your phone page's exact link.

**Two Saturns in one home.** Each Saturn needs its own DreamPi and helper. Both helpers use UDP port 20011, so the second one needs its own port (for example 20012) and a router forward for it. The setup wizard doesn't do this yet; ask on the [issues page](https://github.com/likeagfeld/Aether/issues) if you need help.

### Making online discs

**Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided.**

Online discs are made straight onto the SD card they go on. Put the card in your PC and open it in the Card Manager first: with no card open, **Make Aether Online discs...** asks you to insert it, and nothing is made until it's open.

Then pick a game, choose your own disc image of it, and click **Make disc**. The games and their patches come from R11's switchboard: the Card Manager lists only the games R11 marks ready for Aether, shows whether each has been tested on a real Saturn, and downloads a game's small patch once (never game data). It checks your image against the exact Redump or TOSEC dump the patch is for, and writes the online disc into the card's AetherOnlineGames folder when you click **Save changes**. Your image is never changed, and nothing is written to your PC. It takes a `.cue` with split or merged tracks, a CloneCD `.ccd`, or an `.iso`.

When R11 updates a game, the Card Manager shows **Update available** on Aether Online and in **Make Aether Online discs...**; **Update** remakes the disc from the same image of yours (it asks again if the file has moved), and the old disc is replaced only once the new one checks out.

<img src="docs/images/cm-make-discs.webp" width="640" alt="Make Aether Online discs">

### Glossary

These are the words the online screens use; press R on one in the menu to see its meaning there too.

| Term | Meaning |
|---|---|
| Lobby | Where you land online. Rooms on the left, free players on the right. |
| Room | Up to 16 people. The game sets how many play; the rest watch. |
| Host | Picks the game, starts and ends it, and can remove players. |
| Seat | A player slot in this game. A on an open seat takes it. |
| Ready | Set to start. |
| Watching | In the room but not playing this game. Watchers need the game too. |
| Private | Invite only. |
| Ping | The time for a press to reach a player and come back. Lower is better. |
| Bars | Link quality: 3 is good, 1 is laggy. |
| Input delay | Frames each press waits so every Saturn stays in step. |
| Adaptive delay | Rises when a link slows, and falls slowly when it is steady. |
| Fixed delay | Measured in the first minute of a game, then kept. |
| Delay at breaks | Changes only when play pauses, such as between rounds. |
| Host's save | The game uses the host's save. Yours isn't touched. |
| Other version | Your online version doesn't match the host's. |
| End for all | The host's A+B+C+Start ends the game for everyone. |
| Leave | Anyone else's A+B+C+Start leaves; the game goes on for the others. |
| Idle | A dropped player's character stands still. |
| Online version | A game patched for online play. |
| Classic games | NetLink and XBAND games patched for online play outside Aether's rooms. |

## Controls

| Button | In the game list |
|---|---|
| A | Open a folder, or open Launch Options for a game (A on Launch starts it). On Aether Online: the online popup |
| B | Back |
| X | Add to or remove from Favorites |
| Y | Sort (A-Z, genre, region, year, multi-disc) |
| Z | Filter |
| L / R | Page up / down |
| Start | Settings |
| L+R+Start | Diagnostics |
| A+B+C+Start (in a game) | In Game Reset: back to Aether |

| Button | Online |
|---|---|
| A | Open a room or invite a player. In a room: on an open seat, take it; on yourself, Watch, or join or leave the wait line; on another player (host), move or remove them; on Room or Delay (host), change it |
| Y | Ready / Not ready (in a seat) |
| Start | Start the game (host) |
| X | All players (lobby), watch (on a room), invite (host, in a room) |
| R | What a word means |
| B | Leave the room, cancel the countdown (host), back to the game list (lobby), or stay offline after a game |
| C | Disconnect (lobby) |
| A+B+C+Start (in a game) | Leave the game; the host ends it for everyone |

You can remap the buttons in Settings > Controls: press A or Right on an action, then the button you want (A, B, C, X, Y, Z, L or R). If another action had it, the two swap and a message says which one moved. Start, or 5 seconds without a press, cancels; Reset all, reached and run with the D-pad alone (Up from Play, then Right), puts every button back. Online and the popups follow your buttons too, and their hints show them. Start, the D-pad and the button combos above never change.

## Command line

Everything the Card Manager does to a card can also be done from a terminal, for scripts or a computer without a desktop. Download **Aether-0.3-release-files.zip** from the [Releases page](https://github.com/likeagfeld/Aether/releases) and unzip it: `release/` holds Aether's files and `tools/` the commands. You need Python 3.10 or later with Pillow (`pip install Pillow`). Run the commands from the `tools` folder. `python -m omsat --help` lists them all, and `python -m omsat <command> --help` explains one. In the examples the SD card is `E:`; on a Mac or Linux use its folder, such as `/media/you/SATIATOR`.

**Prepare a card, or update Aether on it.** This builds the game list and covers, then installs the menu, like **Prepare SD Card for Aether**. On a card that has Aether already, your settings, saves, favourites, edits, disc sets and covers are kept. Add `--covers-zip <the Rings cover zip>` or `--art-cache <a folder>` (looks covers up online) to give new games covers.

```
python -m omsat prepare E: --release ../release
```

**Rebuild after adding games.** The console finds new games by itself; a rebuild also gives them their covers and links new multi-disc sets, like **Save changes**. Run it after you add, move, rename or remove games.

```
python -m omsat rebuild E:
python -m omsat discset E: list                                    the multi-disc sets
python -m omsat discset E: link "Policenauts" "Policenauts/Disc 1.cue=1" "Policenauts/Disc 2.cue=2"
python -m omsat covers E: set "Shooters/Batsugun (Japan)/Batsugun (Japan).iso" cover.png
```

**Aether Online.** Online discs are made with the Card Manager (see [Making online discs](#making-online-discs)). `online-idx` updates the list of online games, `ONLINE.IDX`, with each game's seats from R11's switchboard (`--no-feed` works offline). `online-discs` makes the discs with R11's switchboard itself, at the version Aether pins: `online-discs kit` builds switchboard (needs Docker), and `online-discs make` runs its `mkonline.py` (the lockstep discs made from a retail image also need Sega's XBAND library files, `--lib`); copy each disc's folder into AetherOnlineGames and run `online-idx`. `online-idx` also writes `ONLINE.MAN`, the list of the card's switchboard discs with each Track 01's md5 that switchboard's lab mode checks; `online-man` writes it on its own (at the card's root on a card without Aether). Each Track 01's md5 is kept in `ONLINE.MD5` beside it, so later saves read only discs that are new or changed (`online-man --rehash` reads them all again). `gather` shows where your XBAND and NetLink discs belong, and `--apply` moves them.

```
python -m omsat online-idx E:
python -m omsat online-man E:
python -m omsat gather E: --apply
```

Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided. The helper is set up with the Card Manager (see [Set up the helper](#set-up-the-helper)); without the Card Manager, switchboard's own installer sets up R11's helper.

**Check a card.** `check` reads Aether's files on the card and says PASS or FAIL for each. `upgrade-db` rewrites an older card's GAMES.DB in the format the menu now reads.

```
python -m omsat check E:
python -m omsat upgrade-db E:
```

## FAQ

### Getting started

**1. What do I need?**

A Satiator with firmware 161 or newer, an SD card formatted FAT32 or exFAT, and a Windows, macOS or Linux PC. Windows can't format a card over 32 GB as FAT32, so use exFAT for big cards. For Aether Online you also need a NetLink and a DreamPi; see [What you need](#what-you-need).

**2. How do I set up a new SD card?**

Copy your games onto the card, open it in the Card Manager and click **Prepare SD Card for Aether**.

<img src="docs/images/cm-covers.webp" width="640" alt="Card Manager">

**3. Does it replace the Satiator menu?**

No. `/menu.bin` is never touched. Any existing `/autoboot.iso` is kept as `autoboot.iso.bak-<date>`.

**4. Windows or macOS won't open the Card Manager.**

The app isn't signed by a registered developer, so your system warns about it the first time. On Windows, click **More info > Run anyway**. On macOS, the app isn't notarized by Apple, so macOS says it can't verify it is free of malware. Click **Done** (not Move to Trash), open **System Settings > Privacy & Security**, click **Open Anyway** next to AetherCardManager and confirm. After that it opens normally.

If macOS says the app is damaged, run `xattr -cr /Applications/AetherCardManager.app` in Terminal, then open it again.

**5. I'm coming from Rings, the Satiator Menu or Satiator Menu Kai. What happens to my saves and settings?**

On the console, **Settings > Manage / Import Saves > Import from Rings / Kai** copies your Rings and Satiator Menu Kai saves into Aether. Settings don't carry over, so set them again in Aether.

### Card Manager

![Aether Card Manager](docs/images/cm-demo.gif)

**6. How do I add games?**

Copy each game's folder onto the card, laid out as in [Putting games on the card](#putting-games-on-the-card), and start the console: Aether adds them to its list by itself. To give them covers, open the card in the Card Manager and click **Update card**.

**7. A game says "Not in database". How do I fix its name?**

Select it and click **Add to database...**, or right-click it and choose **Match to game...**. Then click **Save changes**.

<img src="docs/images/cm-add-to-database.webp" width="400" alt="Add to database">

**8. How do I name homebrew or a translation and give it a cover?**

Use **Add to database...** for the name. For the cover, use **Change cover... > From file...**.

**9. How do I change or add a cover?**

Select the game, click **Change cover...**, pick one, then **Save changes**.

<img src="docs/images/cm-change-cover.webp" width="440" alt="Choose a cover">

**10. How do I make a multi-disc game swap discs?**

Keep all its discs on the card, then click **Save changes**. Aether shows the game as one row with an "N discs" tag; Launch Options has a **Disc** picker, and Y sorts multi-disc games together. In the game, open and close the lid when it asks for the next disc.

<img src="docs/images/multi-disc.webp" width="480" alt="A multi-disc game"> <img src="docs/images/cm-disc-sets.webp" width="640" alt="Disc sets in the Card Manager">

**11. Adding XBAND, NetLink and online homebrew games**

Online games live in three folders at the root of the SD card. On the console they're under the **Aether Online** row at the top of the game list, not in the main list.

| Kind | Folder | Example |
|---|---|---|
| The XBAND menu disc (Japan) and retail NetLink games | `XBAND & NetLink/Japan` or `XBAND & NetLink/USA` | `XBAND & NetLink/USA/Daytona USA CCE NetLink Edition/` |
| Classic games patched for XBAND or NetLink (such as eaudunord's Winter Heat W17 and Die Hard Arcade H8) | `XBAND & NetLink/Japan` or `XBAND & NetLink/USA` | `XBAND & NetLink/USA/Winter Heat W17/` |
| Online homebrew | `Online Homebrew` | `Online Homebrew/Coup/` |
| Aether Online games | `AetherOnlineGames` (made by the Card Manager only) | `AetherOnlineGames/Saturn Bomberman (USA) (1S)/` |

**In the Card Manager:** click **XBAND & NetLink** or **Online Homebrew** in the sidebar, then **Add games...** (or drag images onto the list), and click **Save changes**. The Card Manager reads each disc: one with XBAND or NetLink files goes into Japan or USA by its region, and one with no retail product code goes into Online Homebrew. Aether Online games are made with **Make Aether Online discs...** (see [Making online discs](#making-online-discs)); a disc that isn't one is refused there, or offered to XBAND & NetLink.

**By hand:** copy each game's folder into the right folder above, then open the card in the Card Manager and click **Save changes**.

**A disc in the wrong folder.** Aether goes by the folder, so a disc shows where you put it. **Gather from my folders...** finds the online discs on your card and moves them into the right folders. Nothing moves until you click **Save changes**, and your saves stay where they are. Homebrew has no XBAND files to detect, so put it in Online Homebrew yourself.

<img src="docs/images/cm-online.webp" width="640" alt="The online folders in the Card Manager">

**12. How do I update the card or the Card Manager?**

**Help > Check for updates...** updates the Card Manager (on macOS it opens the Releases page to download the new version). The Card Manager also tells you when a new version is out. When a card needs the new Aether, the main button reads **Update card**. It backs up your files to the PC first and keeps your saves, settings, title edits and your own cheats.

**13. How do backups and restore work?**

Each time you open a card, the Card Manager backs up your saves, edits and covers to the PC. To get them back, use **File > Restore from backup...**. **File > Open backups folder** shows where they are.

**14. Can I use light or dark mode?**

Yes: **View > Theme**, or the round button in the toolbar.

**15. How do I report a problem or suggest something?**

Use **Help > Send feedback...**. It fills in a GitHub issue for you, including the exact Aether build on your card, and nothing is sent until you submit it there.

<img src="docs/images/cm-send-feedback.webp" width="400" alt="Send feedback">

### On the console

**16. How do I launch a game, and what are Launch Options?**

Press A on a game to open Launch Options, then A on **Launch** to start it. The other rows set the loader, saves, slot, cheats and In Game Reset for that game. B closes and saves.

<img src="docs/images/launch-options.webp" width="480" alt="Launch Options">

**17. Auto, CWX or JHL?**

Leave it on Auto, which picks the right loader for each game: JHL for multi-disc games (so disc swapping works), for the games that only run on JHL, and for the games whose cheats only work on JHL; CWX for the rest. Launch Options shows why, for example "JHL (database)". If a game won't boot, try the other one.

**18. How do I get back to Aether from a game?**

Press A+B+C+Start (In Game Reset). In an online game, the same buttons leave the game.

**19. Why is there a short pause before a game starts?**

Aether is swapping that game's saves into the console's memory. Keep the power on.

**20. How do cheats work, and can I add my own?**

In Launch Options, open **Cheats**. A turns a cheat on or off, and X adds your own. Item lists open as a checklist: tick the items and pick an amount with Left/Right. Codes marked **Required** turn on by themselves with any other cheat.

Cheats work with both loaders.

**Cheats under JHL are experimental.** Some games overwrite the memory the cheats live in. When that happens, Aether switches the cheats off instead of letting the game crash; the game keeps running without them, and the next time you're back in Aether it tells you which game it was ("Cheats stopped in ..."). If a game's cheats keep stopping, try the CWX loader for it. Launch Options also tells you before launch when a game's cheats need CWX or aren't supported.

A few games can't use cheats at all; see [Known issues](#known-issues).

<img src="docs/images/cheats.webp" width="480" alt="Cheats"> <img src="docs/images/cheat-checklist.webp" width="480" alt="Item checklist with amounts">
<img src="docs/images/cm-cheats.webp" width="480" alt="Cheats in the Card Manager">

**21. How do I manage saves?**

Open **Manage saves** in Launch Options for one game, or **Manage / Import Saves** in Settings for every game. You can copy saves between the console, the cartridge and the card, back them up, or delete them.

If the loading screen says **UNFORMATTED SAVE MEMORY**, open Manage saves: on the Console tab (or the Cartridge tab, for a cartridge), press A twice to format it. Aether only offers this when the memory isn't formatted, so it never erases saves.

<img src="docs/images/manage-saves.webp" width="480" alt="Manage saves">

**22. How do I swap discs?**

Open the lid when the game asks for the next disc, then close it: the console boots the next disc. For games that exit when the lid opens (like Enemy Zero), the console's CD player appears: close the lid, then choose **Start Application** to boot the next disc. After that, A+B+C+Start no longer returns to Aether for the rest of that game: switch the console off and on to get back. Opening the lid at any other time exits the game.

**23. What is the "Pad" note?**

Some games need a particular controller, and the Pad note says which. If a 3D Control Pad in analog mode won't work with a game, Aether warns you before it launches.

**24. Can I play games from other regions?**

Yes.

**25. Can I change the music, sounds or screensaver?**

Yes. Settings has **Music**, **Sounds** and **Screensaver**.

<img src="docs/images/settings.webp" width="480" alt="Settings">

**26. What is the diagnostics screen?**

Hold L+R and press Start in the game list. It shows your firmware, BIOS, region and controller details, which are useful when you report a problem. The top line is your Aether build: include it in reports.

<img src="docs/images/diagnostics.webp" width="480" alt="Diagnostics">

**27. Can I use a 1MB/4MB RAM cart or an Action Replay?**

Yes. Aether detects the cartridge. A cartridge with save memory appears in Manage saves.

**28. Do NetLink and XBAND games work?**

They launch like any other game, from the XBAND & NetLink and Online Homebrew folders in the Aether Online popup. They connect the way they always have, outside Aether's rooms. Per-game NetLink settings aren't in this version.

**29. Why does the console ask me to set the clock?**

The console's internal battery is flat. Replace it (a CR2032 coin cell) and the clock will stay set.

### Aether Online

**30. What do I need to play online?**

A NetLink modem in the Saturn, a DreamPi (or a PC with the NetLink tunnel) with the Aether helper installed, and the online disc of the game, made by the Card Manager from your own disc image. Everyone in a room needs the same online disc.

**31. Why does the Card Manager make the discs instead of offering them to download?**

The games aren't ours to share. Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided. The Card Manager downloads a small patch for each game with the online changes and applies it to your own disc image, after checking that the image is the exact Redump or TOSEC dump the patch was made for. No game data is ever downloaded.

**32. Is there lag?**

A little: every Saturn runs the game in step, so each press waits a few frames for the other players' presses to arrive.

**33. How do I leave a game?**

Press A+B+C+Start. The game goes on for the others; if you're the host, it ends the game for everyone. Your Saturn goes back to Aether and rejoins the room; press B to stay offline instead.

**34. Can I watch instead of play? What is the wait line?**

Yes. Press A on yourself and pick **Watch**: you stay in the room without a seat, even when one frees up. To play next, pick **Join the wait line** instead: when a game ends, the next free seat is yours. You can switch any time, the host can move you between a seat and watching, and anyone who joins during a game watches until the next one. Watchers and the line need the online disc too. See [Play, watch or wait your turn](#play-watch-or-wait-your-turn).

**35. How do I install the helper with the Card Manager?**

On a DreamPi:

1. Click **Set up Aether Online** in the sidebar and pick **DreamPi**.
2. Enter its address, SSH port and login (on a stock DreamPi, user `pi`), then click **Connect and preview**.
3. The first time, check the fingerprint and click **Trust this computer**.
4. Read the preview (nothing has changed yet) and click **Install**.
5. When it says **Aether Online is ready**, click **Test connection**.

On a PC running the NetLink tunnel:

1. Click **Set up Aether Online** and pick the card marked **This computer**.
2. Point the wizard at your NetLink tunnel folder (the one with `netlink.py`).
3. Click **Preview**, then **Install**, then **Test connection**.

**Manage** in the same window updates, tests or uninstalls the helper. See [Set up the helper](#set-up-the-helper).

**36. Can I use R11's switchboard helper instead?**

Yes: Aether's helper is R11's switchboard helper, unmodified, at the version Aether pins. Aether and switchboard both dial 7926 and share one helper per household. If R11's helper is already on your DreamPi, the setup reuses it and doesn't install a second one.

**37. What is the phone page?**

The helper serves a page at `http://<your-dreampi-ip>:7926/` on your home network (the setup wizard shows the exact link). It shows your room, and lets the host swap players between seats and watchers, even while a game is running.

**38. Which games are tested on real hardware?**

The Card Manager shows it for each game in **Make Aether Online discs...**, and the [Online games](#online-games) table lists it. For now none of the online games is marked tested on a real Saturn yet.

**39. Where do the patches come from?**

From R11's [switchboard](https://github.com/R11/switchboard): it makes the online version of each game and publishes a small patch for it. The Card Manager downloads a game's patch when you make its disc, checks it, and keeps it for next time.

### Troubleshooting

**40. A game froze or won't come back: what do I send?**

Open an issue on the [issues page](https://github.com/likeagfeld/Aether/issues), or use **Help > Send feedback...**. Please include:

- **A photo of the screen.** If Aether shows **LAUNCH FAILED**, photograph the whole screen: the step, the EXC and PC lines, the rc and the rows of numbers at the bottom. If the game shows its own halt or error screen, photograph that.
- **The helper's log.** In the Card Manager, open **Set up Aether Online**, then **Manage > View recent log**, and copy it into the issue. By hand: on a DreamPi run `journalctl -u aether-sbhelper -n 200 --no-pager` (`-u sbhelper` if it uses R11's helper). On a PC, the log is `aether_service.log` in the `aether-sbhelper` folder (on Windows, `%LOCALAPPDATA%\aether-sbhelper`).
- **What happened:** the game, what you were doing, and the time.

**41. A game won't boot.**

In Launch Options, set Loader to JHL or CWX. If it still won't boot, turn its cheats off, then In Game Reset. If that doesn't help either, report it with **Help > Send feedback...**.

**42. Are there known issues?**

In Game Reset can't return from a few games, such as the Grandia translation. With In Game Reset off, CWX games reset instead of opening the CD player. Aether Online is experimental: Winter Heat can freeze at the start of an event. See [Known issues](#known-issues).

## Known issues

- **Aether Online is experimental.** Going online, the lobby, rooms, Saturn Bomberman and Winter Heat 4P have been played on real hardware; Die Hard Arcade, Guardian Heroes and the phone page have so far been tested only on emulated Saturns. Please report what you find with **Help > Send feedback...**.
- **Winter Heat can freeze at the start of an event.** Seen once on real hardware with three Saturns; under investigation. If it happens, see [what to send](#troubleshooting).
- **A game that won't come back to the room.** A fix for a return that could hang is in 0.3 but not yet tested on real hardware. If a return fails, the console restarts into Aether.
- Finding games added inside folders at start-up is new in 0.3 and not yet tested on real hardware.
- In Game Reset can't return to Aether from a few games, such as the Grandia English translation; they reset the console instead.
- A few games with a very large disc header can't use In Game Reset when forced to JHL, such as Rise 2, World Series Baseball and Worldwide Soccer. In those games, A+B+C+Start goes to the CD player. Auto runs them under CWX, where it works.
- With In Game Reset off, CWX games reset the console instead of opening the CD player.
- Cheats don't work in Saturn Bomberman (USA) or Worldwide Soccer (USA) with either loader: the game overwrites them. Launch Options shows "CHEATS NOT SUPPORTED FOR THIS GAME".

## Credits and licenses

See [CREDITS.md](CREDITS.md). License texts are in `LICENSES/`.

| Path | License |
|---|---|
| `menu/` | BSD-3-Clause (some files MPL-2.0; `menu/launcher/kai` GPL-2.0; `menu/lib/satiator` public domain; `menu/lib/saturn-io` MIT) |
| `online/` | BSD-3-Clause, from R11's switchboard (some files MIT); `online/switchboard` is R11's switchboard, unmodified |
| `manager/` | GPL-3.0-or-later |
| `tools/`, `contract/` | MIT |
