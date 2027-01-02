# Aether

Aether is a game menu for the Satiator on the Sega Saturn. It shows your games with cover art, keeps saves per game, launches games from any region, and takes your Saturn online with **Aether Online**.

Aether Card Manager is its PC app (Windows, macOS, Linux). It sets up the SD card and manages covers, names, backups and online discs.

Website, with a guided setup for Aether Online: [aetheronline.duckdns.org](https://aetheronline.duckdns.org)

![Aether in action](docs/images/demo.gif)

## Contents

- [Features](#features)
- [Getting started](#getting-started): [Putting games on the card](#putting-games-on-the-card), [Aether as your main menu, or from another menu](#aether-as-your-main-menu-or-from-another-menu), [Supported disc images](#supported-disc-images)
- [Aether Online (experimental)](#aether-online-experimental): [What you need](#what-you-need), [Set up the helper](#set-up-the-helper), [Making online discs](#making-online-discs), [Playing](#playing), [Online games](#online-games), [Aether Online Lite](#playing-without-a-satiator-aether-online-lite), [Glossary](#glossary)
- [Controls](#controls)
- [Command line](#command-line)
- [FAQ](#faq): [Getting started](#getting-started-1), [Card Manager](#card-manager), [On the console](#on-the-console), [Aether Online](#aether-online), [Troubleshooting](#troubleshooting)
- [Known issues](#known-issues)
- [Credits and licenses](#credits-and-licenses)

**Legal:** Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided. Sega Saturn and the game names belong to their owners; see [Credits and licenses](#credits-and-licenses).

## Features

- **New in 0.3: Aether Online (experimental).** Lobbies and rooms over a NetLink modem and a DreamPi. Everyone in a room starts the game together and comes back to the room after. See [Aether Online](#aether-online-experimental).
- **New in 0.3: Aether Online Lite.** Online discs also play from a burned CD-R or another drive, in the same rooms. See [Aether Online Lite](#playing-without-a-satiator-aether-online-lite).
- **New in 0.3:** an online helper for your DreamPi or PC that the Card Manager installs and that keeps itself up to date.
- **New in 0.3:** the console keeps its game list up to date by itself. Games you add or remove, also inside folders, show up at the next start-up, with no slow rescan.
- **New in 0.3:** Aether can stay next to another menu, such as Satiator Menu Kai or Rings, and be launched from it (not yet tried on real Saturns). See [Aether as your main menu, or from another menu](#aether-as-your-main-menu-or-from-another-menu).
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

1. Download Aether Card Manager for your PC from the [Releases page](https://github.com/likeagfeld/Aether/releases). Take the newest release's file for your PC: **AetherCardManager-win-x64-...zip** for Windows, **AetherCardManager-osx-arm64-...zip** for a Mac with Apple silicon (**-osx-x64-** for Intel) and **AetherCardManager-linux-x64-...tar.gz** for Linux. ARM PCs use the `win-arm64` or `linux-arm64` file. Unpack it into a folder of its own.
2. Format the SD card as FAT32 or exFAT, and copy your games onto it (see [Putting games on the card](#putting-games-on-the-card)).
3. Open the Card Manager, pick the SD card and click **Prepare SD Card for Aether**. If the card has no Satiator menu (`/menu.bin`), it offers to add the official one; a `menu.bin` already on the card is never changed.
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
├── Classic Online/                     classic online discs, in Japan/ and USA/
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

### Aether as your main menu, or from another menu

Aether can start at power-on by itself, or sit next to another menu such as Satiator Menu Kai or Rings and be launched from it. Launching it from another menu is new and has not yet been tried on real Saturns.

| | Aether is your main menu | Launched from another menu |
|---|---|---|
| Aether's image | `/autoboot.iso` | `/aether/Aether.iso` |
| `/autoboot.iso` | Aether | your other menu (Kai, Rings...) |
| At power-on | Aether starts | your other menu starts; open the `aether` folder in its list and pick `Aether.iso` |

Either way, Aether's game list, settings, saves and covers are in `/aether`.

The Card Manager asks which one you want the first time it prepares a card. **Update card** keeps your choice after that. To change it, open the card and use the button at the bottom of the left pane: **Launch from another menu instead...** or **Make Aether the main menu...**. When Aether becomes the main menu, your other menu is kept as `autoboot.iso.bak-<date>`, and switching back offers to put it back.

Saves made by games you launch from your other menu stay with that menu. **Settings > Manage / Import Saves > Import from Rings / Kai** copies them into Aether. Launched this way, Aether leaves the saves in the console alone after the first launch: **Saves Per Game** starts off, and **Settings** turns it on. If Aether was your main menu before with **Saves Per Game** on, that first launch files the console's saves on the card once; nothing is lost.

Both ways need the Satiator's own `/menu.bin`, which starts `/autoboot.iso`. The Card Manager never changes one that is there. If the card has none, it offers to download the official Satiator menu (version 71) and checks it before writing it.

### Supported disc images

- **Works:** `.cue` with `.bin` or `.wav` tracks (MODE1/2048, MODE1/2352, MODE2/2352 and AUDIO; several tracks or files are fine), and plain `.iso` with 2048-byte sectors.
- **Not supported:** `.cdi`, `.chd`, `.mds`/`.mdf`, `.ccd`/`.img`/`.sub`, and zipped or 7z images. Convert them to CUE/BIN first: the Card Manager's **File > Convert disc images...** does CHD and CloneCD (`.ccd`/`.img`).

## Aether Online (experimental)

*Online play is new, so expect a few rough edges. Tell us what goes wrong with **Help > Send feedback...** in the Card Manager or on the [issues page](https://github.com/likeagfeld/Aether/issues).*

![Aether Online in action](docs/images/online-demo.gif)

Play Saturn games online in lobbies and rooms, over a NetLink modem. Aether Online is built on the edge model designed by **eaudunord**, and it uses his NetLink tunnel and matchmaking server.

**Getting online**

1. Set up the helper on your DreamPi or PC with the Card Manager.
2. Make the online discs of your games with the Card Manager.
3. On the Saturn, open **Aether Online** at the top of the game list and pick **Connect**.

The [website](https://aetheronline.duckdns.org) asks three questions and gives you the steps for your setup.

### What you need

- A NetLink modem, and a Satiator with Aether.
- A DreamPi, or a PC running eaudunord's NetLink tunnel, with the Aether helper on it.
- Your own disc image of each game you want to play online.
- Most routers need nothing. If other players can't link to you, forward UDP port 20011 to your DreamPi or PC. Forward nothing else, and give the DreamPi SSH keys or a new password.

The **Aether WiFi Adapter Tool** in your AetherOnlineGames folder updates the Aether WiFi adapter in controller port 2. On an adapter that was set up over Bluetooth, it can also put BlueRetro back. The Card Manager puts it on every card.

### Set up the helper

The helper answers your Saturn's call. The Card Manager installs it.

**On a DreamPi**

1. Click **Set up Aether Online** in the sidebar (or **File > Set up Aether Online**) and pick **DreamPi**.
2. Enter its address, SSH port and login (user `pi` on a stock DreamPi), then click **Connect and preview**.
3. The first time, check the fingerprint and click **Trust this computer**.
4. Look over what will change, then click **Install**.
5. When it says **Aether Online is ready**, click **Test connection**. Every line should be green.

![Set up Aether Online on a DreamPi](docs/images/setup-dreampi.gif)

**On a Windows PC**

1. Click **Set up Aether Online**, pick **Windows PC** (marked This computer) and click **Install**.
2. Confirm your modem's COM port. The Card Manager sets up eaudunord's latest NetLink tunnel in its own folder and leaves your own setup alone.

You don't install Python on Windows: the Card Manager downloads its own during this set-up, so the PC needs the internet for it.

The **Online helper** button at the top starts and stops it; **⚙** changes the COM port and shows the log. Close your own netlink.py first if it's using the port.

**On a Mac or Linux PC**

The same two steps, with the **Mac** or **Linux** card (marked This computer) and the modem's port. Nothing else needs installing and your password is never asked for. It starts by itself when you log in; the **Online helper** button stops and starts it, and **⚙** changes the modem's port. On Linux, if your account may not use the modem yet, the Card Manager shows the one command that allows it.

<img src="docs/images/cm-online-helper.webp" width="480" alt="The Online helper button and its settings">

The helper updates itself every 15 minutes, only between games, and only to a version that works with your Aether. On Windows the tunnel follows eaudunord's latest. **Manage** tests, updates or uninstalls it.

**Two Saturns in one home:** the second helper needs its own UDP port (such as 20012) and its own router forward.

### Making online discs

**Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided.**

Open your SD card in the Card Manager, click **Make Aether Online discs...**, pick a game and your own disc image (Redump, or TOSEC of the same release), then **Make disc** and **Save changes**. The disc goes into the card's AetherOnlineGames folder. Only a small patch is downloaded. When a game's patch is updated, the Card Manager shows **Update available**; **Update** remakes the disc from your image. A lobby update needs no remake: when one is out, a tick box under **Save changes** reads **Update the lobby on 1 disc** (or however many), and **Save changes** does it.

<img src="docs/images/cm-make-discs.webp" width="640" alt="Make Aether Online discs">

### Playing

Press A on **Aether Online** at the top of the game list. **Connect** goes online; the folders below it hold your online games, classic online discs and NetLink homebrew.

<img src="docs/images/online-popup.webp" width="480" alt="The Aether Online popup">

- **Lobby:** rooms on the left, each with its game's cover, and free players on the right. **New room** opens your own room. A on a room offers **Play**, **Watch** or **Cancel**.
- **Room:** up to 16 people, 12 for WarCraft II. The game sets how many play; the rest wait their turn or watch. **Room** (Public or Private) and **Delay** (the input delay) are at the top right for everyone to see; the host changes them.
- **Delay:** the host changes it with A, Left or Right on **Delay**, or on the phone page. The room keeps it until the host changes it again.
  - A new room starts on **Adaptive**: one delay for the whole room.
  - **Per player:** each player's delay follows their own link, not the slowest one. It is built on the edge model designed by eaudunord. A change to or from it starts with the next game. What to expect is under [Known issues](#known-issues).
  - Fixed and At breaks are in the [Glossary](#glossary).
- **Same version:** everyone in a room needs the same version of the game's online disc, watchers too. With another version you can't play that game (Other version in the [Glossary](#glossary)); **Update** in the Card Manager remakes your disc. A disc shows its version on its own screens, the ones Lite players use, as `Game 1A2B3C  Lobby 261222`: Game is that game's patch, Lobby the lobby and room program on every disc. Both have to match.
- **Seats:** take an open seat with A. A green dot on a seat means that player is ready. The host picks the game with Y, can move players, and presses Start.
- **Start:** every Saturn counts down 5 seconds and boots the game together. In a game that uses the host's save, the save is sent before play begins, and a big one is slow. If the room asks the host about a player who hasn't loaded, answer **Wait**.
- **Leaving:** A+B+C+Start leaves the game, in every game; it goes on for the others. The host's A+B+C+Start ends it for everyone. While a game is still starting it does nothing: press it again once the game runs.
- **After a game:** every Saturn goes back to the room by itself. B stays offline instead.
- **Host from the game list:** a game in AetherOnlineGames has **Aether Online** as the first row of its Launch Options. It opens a room for that game.
- **Not online yet?** That row goes online first. The first time, it asks for your name.
- **Phone page:** the helper serves a page at `http://<your-dreampi-ip>:7926/` (the setup wizard shows the link). The host can see the room and swap players in and out of seats, even during a game.
- **Play, watch or wait your turn:** in a room you can take a seat, watch (you keep watching even when a seat frees up), or join the wait line to get the next free seat when a game ends. Press A on yourself to switch. Anyone who joins during a game watches until the next one.

<img src="docs/images/online-lobby.webp" width="400" alt="The lobby, with room covers"> <img src="docs/images/online-join.webp" width="400" alt="Play, Watch or Cancel">
<img src="docs/images/online-room.webp" width="400" alt="A Bomberman room: ten seats, NEXT UP and WATCHING"> <img src="docs/images/online-room-next-up.webp" width="400" alt="A room with the NEXT UP line and WATCHING">

### Online games

| Game | Players | Lite | Played on real Saturns |
|---|---|---|---|
| Saturn Bomberman | 2 to 10 (1 on each Saturn) | ✓ | ✓ |
| Winter Heat | 2 to 4 | ✓ | ✓ |
| Die Hard Arcade | 2 | ✓ | ✓ |
| Guardian Heroes | 2 to 6 (1 on each Saturn) | ✓ | ✓ |
| Keriotosse | 2 to 4 | ✓ | ✓ |
| Fire Pro Wrestling S | 2 to 6 (1 on each Saturn) |  | ✓ |
| WarCraft II | 2 | ✓ | untested |
| Three Dirty Dwarves | 2 to 3 | ✓ | ✓ |
| Radiant Silvergun | 2 |  | ✓ |
| Death Tank Zwei | 2 to 7 (1 on each Saturn) | ✓ | ✓ |
| Fighters Megamix | 2 | ✓ | ✓ |
| Blast Chamber | 2 to 4 | ✓ | ✓ |
| Burning Rangers | 2 | ✓ | ✓ |
| Cho Aniki | 2 | ✓ | ✓ |
| The Legend of Oasis | 2 | ✓ | ✓ |
| Battle Garegga | 2 |  | untested |
| Cotton Boomerang | 2 | ✓ | untested |
| DoDonPachi | 2 | ✓ | untested |
| Fighting Vipers | 2 | ✓ | untested |
| Guardian Force | 2 | ✓ | untested |
| Street Fighter Alpha | 2 | ✓ | untested |
| Virtua Fighter 2 | 2 |  | untested |
| Decathlete | 2 |  | untested |
| Sega Rally Champ. Plus | 2 to 4 |  | untested |
| Virtual-On | 2 |  | untested |
| Astal | 2 |  | untested |
| Duke Nukem 3D | 2 |  | untested |
| Sonic R | 2 to 5 (1 on each Saturn) |  | untested |
| NiGHTS into Dreams | 2 |  | untested |
| Manx TT SuperBike | 2 |  | untested |
| Street Racer Extra | 2 to 8 (1 on each Saturn) |  | untested |
| Virtua Racing | 2 |  | untested |
| Super Puzzle Fighter II | 2 |  | untested |
| Sexy Parodius | 2 |  | untested |
| Salamander Deluxe Pack | 2 |  | untested |
| Batsugun | 2 |  | untested |
| Elevator Action Returns | 2 |  | untested |

**Played on real Saturns** means we've played a clean game of it on two real Saturns. It isn't a promise that every mode works. **Untested** games haven't been played through on two real Saturns yet. **Lite** games also play without a Satiator (see [below](#playing-without-a-satiator-aether-online-lite)). Lite is new for every game but Saturn Bomberman, Blast Chamber and Burning Rangers: it works in our emulator tests, but hasn't been tried on a real Saturn yet. Everyone in a room needs the same online disc, watchers too. Guardian Heroes needs the US Redump dump (TOSEC only has the European release).

Aether Online is by FARKUS & Rudger. It is built on the edge model designed by eaudunord, and it uses his NetLink tunnel and matchmaking server. Burning Rangers' two-player mode builds on Bo Bayles' restored co-op patch and smooth camera. More in [CREDITS.md](CREDITS.md).

### Playing without a Satiator (Aether Online Lite)

A burned CD-R on a modded Saturn, a Rhea or Phoebe, a MODE, a Fenrir, or a Satiator on another menu can join the same rooms as Aether players. The online disc dials in by itself, asks your name and shows that game's rooms; in a Lite room, Y is Ready. Games with a ✓ under Lite can do it.

![A Lite Saturn Bomberman disc: connecting, the lobby and a room with its cover](docs/images/lite-demo.gif)

To make one, open the Card Manager (no SD card needed) and click **File > Aether Online Lite: make a disc for another drive or burning...**. Pick the game and your own disc image, click **Make disc**, then choose where to save it. You get a folder like `Saturn Bomberman (Aether)` with a .cue and its .bin files; tick **One .bin file** for drives that need a single file. Burn the .cue to a CD-R, or copy the folder to your drive's SD card. When a patch is updated, **Check for updates in a folder...** in the same window finds your Lite discs and remakes them.

<img src="docs/images/cm-lite.webp" width="400" alt="The Lite window: Saturn Bomberman picked"> <img src="docs/images/cm-lite-done.webp" width="400" alt="The Lite window: the disc saved">

From a terminal, `vmcm` does the same:

```
vmcm make-online "Saturn Bomberman (USA) (1S).cue" --out D:\Burn [--single-bin]
vmcm lite-updates D:\Burn [--apply --image "Saturn Bomberman (USA) (1S).cue"]
```

You still need a NetLink and the helper. When a game ends, the disc reboots back into the room. It's one game per boot: to change games, leave, swap discs and connect again.

### Glossary

These are the words the online screens use; press R on one in the menu to see its meaning there too.

| Term | Meaning |
|---|---|
| Lobby | Where you land online. Rooms on the left, free players on the right. |
| Room | Up to 16 people, 12 for WarCraft II. The game sets how many play; the rest watch. |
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
| Per player delay | Each player's delay follows their own link, not the slowest one. |
| Host's save | The game uses the host's save. Yours isn't touched. |
| Other version | Your online version doesn't match the host's. |
| End for all | The host's A+B+C+Start ends the game for everyone. |
| Leave | Anyone else's A+B+C+Start leaves; the game goes on for the others. |
| Idle | A dropped player's character stands still. |
| Online version | A game patched for online play. |
| Classic games | NetLink games patched for online play outside Aether's rooms. |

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
| Y | Pick or change the game (host, in a room) |
| Start | Start the game (host) |
| X | All players (lobby), watch (on a room), invite (host, in a room) |
| R | What a word means |
| B | Leave the room, cancel the countdown (host), back to the game list (lobby), or stay offline after a game |
| C | Disconnect (lobby) |
| A+B+C+Start (in a game) | Leave the game; the host ends it for everyone |

You can remap the buttons in Settings > Controls: press A or Right on an action, then the button you want (A, B, C, X, Y, Z, L or R). If another action had it, the two swap and a message says which one moved. Start, or 5 seconds without a press, cancels; Reset all, reached and run with the D-pad alone (Up from Play, then Right), puts every button back. Online and the popups follow your buttons too, and their hints show them. Start, the D-pad and the button combos above never change.

## Command line

Everything the Card Manager does to a card can also be done from a terminal, for scripts or a computer without a desktop. Download the newest release's **Aether-...-release-files.zip** from the [Releases page](https://github.com/likeagfeld/Aether/releases) and unzip it: `release/` holds Aether's files and `tools/` the commands. You need Python 3.10 or later with Pillow (`pip install Pillow`). Run the commands from the `tools` folder. `python -m omsat --help` lists them all, and `python -m omsat <command> --help` explains one. In the examples the SD card is `E:`; on a Mac or Linux use its folder, such as `/media/you/SATIATOR`.

**Prepare a card, or update Aether on it.** This builds the game list and covers, then installs the menu, like **Prepare SD Card for Aether**. On a card that has Aether already, your settings, saves, favourites, edits, disc sets and covers are kept. Add `--covers-zip <the Rings cover zip>` or `--art-cache <a folder>` (looks covers up online) to give new games covers.

```
python -m omsat prepare E: --release ../release
```

Add `--mode other-menu` to launch Aether from another menu, or `--mode main` to make it the main menu; without it the card keeps its current way. `--official-menu` adds the official `/menu.bin` to a card that has none.

**Rebuild after adding games.** The console finds new games by itself; a rebuild also gives them their covers and links new multi-disc sets, like **Save changes**. Run it after you add, move, rename or remove games.

```
python -m omsat rebuild E:
python -m omsat discset E: list                                    the multi-disc sets
python -m omsat discset E: link "Policenauts" "Policenauts/Disc 1.cue=1" "Policenauts/Disc 2.cue=2"
python -m omsat covers E: set "Shooters/Batsugun (Japan)/Batsugun (Japan).iso" cover.png
```

**Aether Online.** Make online discs with the Card Manager (see [Making online discs](#making-online-discs)). `online-idx` updates the card's list of online games (`--no-feed` works offline). `gather` shows where your classic online discs belong, and `--apply` moves them. To build the online discs yourself, see [online/README.md](online/README.md).

```
python -m omsat online-idx E:
python -m omsat gather E: --apply
```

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

No. The Satiator's own menu (`/menu.bin`) starts Aether, and an existing one is never touched. As the main menu, Aether keeps any existing `/autoboot.iso` as `autoboot.iso.bak-<date>`; you can also keep your other menu and launch Aether from it. See [Aether as your main menu, or from another menu](#aether-as-your-main-menu-or-from-another-menu).

**4. Windows or macOS won't open the Card Manager.**

The app isn't signed by a registered developer, so your system warns about it the first time. On Windows, click **More info > Run anyway**.

On macOS, the app isn't notarized by Apple, so macOS blocks it. Open **Terminal** and run this (use the app's real path if you didn't put it in Applications):

```
xattr -cr /Applications/AetherCardManager.app
```

Then open the app again. After that it opens normally. If you'd rather not use Terminal, click **Done** (not Move to Trash) on the warning, then look in **System Settings > Privacy & Security** for an **Open Anyway** button next to AetherCardManager. macOS doesn't always show it, which is why the command comes first.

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

**11. Adding classic online and online homebrew games**

They go in these folders on the SD card and show under the **Aether Online** row on the console.

| Kind | Folder | Example |
|---|---|---|
| Retail NetLink games | `Classic Online/Japan` or `Classic Online/USA` | `Classic Online/USA/Daytona USA CCE NetLink Edition/` |
| Classic games patched for online play (such as Winter Heat W17 and Die Hard Arcade H8) | `Classic Online/Japan` or `Classic Online/USA` | `Classic Online/USA/Winter Heat W17/` |
| Online homebrew | `Online Homebrew` | `Online Homebrew/Coup/` |
| Aether Online games | `AetherOnlineGames` (made by the Card Manager only) | `AetherOnlineGames/Saturn Bomberman (Aether)/` |

**In the Card Manager:** click **Classic Online** or **Online Homebrew**, then **Add games...** (or drag them in) and **Save changes**. Classic online discs are sorted into Japan or USA for you. A card from an older version has its old folder for these renamed to `Classic Online` at the next **Save changes**.

**By hand:** copy the game's folder into the right folder above.

**Wrong folder?** **Gather from my folders...** moves online discs into the right place (not homebrew, which you place yourself).

<img src="docs/images/cm-online.webp" width="640" alt="The online folders in the Card Manager">

**12. How do I update the card or the Card Manager?**

**Help > Check for updates...** updates the Card Manager (on macOS it opens the Releases page to download the new version). The Card Manager also tells you when a new version is out. An update replaces only the Card Manager's own files: anything else in its folder stays where it is, and if you changed one of its files, your copy is kept beside the new one. When a card needs the new Aether, the main button reads **Update card**. It backs up your files to the PC first and keeps your saves, settings, title edits and your own cheats.

**Coming from an older Card Manager (0.2, or a 0.3 beta)?** Its update button opens the Releases page and installs nothing. Download this version by hand once from the [Releases page](https://github.com/likeagfeld/Aether/releases), unpack it into a new, empty folder and start it from there. From this version on, updates work as described above.

Your Card Manager settings and PC backups are kept outside its folder, so a new version has them at once, also when you unpack it into a new folder. **File > Import settings from an older version...** takes them from somewhere else, such as a copy from another PC: it never replaces a newer file or a setting you already chose, and tells you what it imported.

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

The menu music is a separate one-time download. The Card Manager offers it when it prepares a card and keeps it on your PC for later cards. A card without it works, and the menu says "Music not installed" once; **Menu settings** in the Card Manager adds it later.

<img src="docs/images/settings.webp" width="480" alt="Settings">

**26. What is the diagnostics screen?**

Hold L+R and press Start in the game list. It shows your firmware, BIOS, region and controller details, which are useful when you report a problem. The top line is your Aether build: include it in reports.

<img src="docs/images/diagnostics.webp" width="480" alt="Diagnostics">

**27. Can I use a 1MB/4MB RAM cart or an Action Replay?**

Yes. Aether detects the cartridge. A cartridge with save memory appears in Manage saves.

**28. Do classic NetLink games work?**

They launch like any other game, from the Classic Online and Online Homebrew folders in the Aether Online popup. They connect the way they always have, outside Aether's rooms. Per-game NetLink settings aren't in this version.

**29. Why does the console ask me to set the clock?**

The console's internal battery is flat. Replace it (a CR2032 coin cell) and the clock will stay set.

### Aether Online

**30. What do I need to play online?**

A NetLink modem, a DreamPi or PC with the helper, and online discs made from your own images. See [What you need](#what-you-need).

**31. Why does the Card Manager make the discs instead of offering them to download?**

The games aren't ours to share. Aether does not include or download any games. To make Aether Online discs you must supply your own legally obtained game disc images; only patches are provided.

**32. Is there lag?**

A little: every Saturn runs the game in step, so each press waits a few frames for the other players' presses.

**33. How do I leave a game?**

Press A+B+C+Start, in any game. While a game is still starting it does nothing, so press it again once the game runs. The game goes on for the others; if you're the host, it ends for everyone. Your Saturn goes back to the room; press B to stay offline instead.

**34. Can I watch instead of play? What is the wait line?**

Yes. Press A on yourself and pick **Watch**, or **Join the wait line** to get the next free seat. Watchers need the online disc too. See [Playing](#playing).

**35. How do I install the helper?**

Click **Set up Aether Online** in the Card Manager. See [Set up the helper](#set-up-the-helper).

**36. What is the phone page?**

A page the helper serves at `http://<your-dreampi-ip>:7926/` on your home network. It shows your room and lets the host swap players between seats and watchers, even during a game.

**37. Which games have been played on real Saturns?**

The ones ticked in the [Online games](#online-games) table: we've played a clean game of each on two real Saturns. The rest are marked untested. The Card Manager shows it per game too.

**38. Where do the patches come from?**

From this repository's feed ([online/aether](online/aether/games.json)). The Card Manager downloads a game's patch when you make its disc.

**39. What's the difference between Aether Online and Aether Online Lite?**

Aether Online runs from the Aether menu on a Satiator: one lobby for all your online games, and the console swaps discs for you. Lite is the online disc on its own, on any drive; it shows only that game's rooms, and you swap discs yourself to change game. Both play in the same rooms.

**40. Which games work with Aether Online Lite?**

The ones with a ✓ under Lite in the [Online games](#online-games) table. More can be added without a new Aether release.

**41. Do I still need a NetLink and a DreamPi for Lite?**

Yes: a NetLink in the Saturn and the helper on a DreamPi or PC.

**42. How do I make a Lite disc and keep it updated?**

In the Card Manager, **File > Aether Online Lite: make a disc for another drive or burning...**, or `vmcm make-online`. To update, use **Check for updates in a folder...** in the same window, or `vmcm lite-updates`. See [Aether Online Lite](#playing-without-a-satiator-aether-online-lite).

**43. How do I set my name in Aether Online Lite?**

In the Lite lobby, choose **Change your name**. Up and Down change the letter, Left and Right move, and A is done. The helper keeps the name, so it stays across reboots and disc swaps, and Aether uses the same one.

**44. Can I burn a Lite disc?**

Yes. Burn its .cue to a CD-R; a burned disc only boots on a modded or chipped Saturn.

### Troubleshooting

**45. A game froze or won't come back: what do I send?**

Open an issue on the [issues page](https://github.com/likeagfeld/Aether/issues), or use **Help > Send feedback...**. Please include:

- **A photo of the screen**, especially a **LAUNCH FAILED** or error screen (the whole screen, including the numbers).
- **The helper's log:** Card Manager **Set up Aether Online > Manage > View recent log**. By hand: on a DreamPi run `journalctl -u aether-sbhelper -n 200 --no-pager`. On a Windows PC, **⚙ > Show log** has **Copy** and **Save**; the file is `%LOCALAPPDATA%\aether-netlink\logs\aether-netlink.log`. On a Mac or Linux PC it's the same **⚙ > Show log**; the file is `logs/aether-netlink.log` in `~/Library/Application Support/aether-netlink` (Mac) or `~/.local/share/aether-netlink` (Linux).
- The game, what you were doing, and the time.

**46. A game won't boot.**

In Launch Options, set Loader to JHL or CWX. If it still won't boot, turn its cheats off, then In Game Reset. If that doesn't help either, report it with **Help > Send feedback...**.

**47. Are there known issues?**

In Game Reset can't return from a few games, such as the Grandia translation, and Aether Online is still experimental. See [Known issues](#known-issues).

## Known issues

- **Aether Online is experimental.** A ✓ under Played on real Saturns means a clean game on two real Saturns, not that every mode has been tested. Please report problems with **Help > Send feedback...**.
- **Winter Heat can freeze at the start of an event** (seen once). See [what to send](#troubleshooting).
- **An online game that can't get back to Aether stops on a solid orange screen.** Switch the Saturn off and on.
- **Three Dirty Dwarves can drop the call when the game starts.**
- **When a player leaves a Per player game, the others stand still for a couple of seconds.** Then they play on.
- **In a Per player game the delay rises for a minute or so after a loading screen.** Then it comes back down.
- **Per player with three or more players is a known limit.** It has been played on real Saturns with two players only. Every player's helper has to reach every other player's, so one poor link makes everyone wait. If a bigger game stutters, the host can pick Adaptive for the next game (see [Playing](#playing)).
- **A Per player game needs every player there from the start, with no empty seat between them.** If not, that game runs on Adaptive and nothing says so.
- **In a Per player game, a player whose link goes quiet for 3 seconds is out of that game.** Their Saturn goes back to the room, and their character stands idle for the others. If the host's link drops, the game ends for everyone.
- **If a player's helper is out of date, a Per player game doesn't start.** The room's news line and the phone page name who has to update; the box on the Saturn doesn't. The host can pick another Delay to play anyway.
- **A leave pressed while a game is still starting does nothing.** Press A+B+C+Start again once the game runs.
- **Games that share the host's save can take long to start.** If the room asks the host about a player who hasn't loaded, answer **Wait**.
- **After a dropped call, a guest's game can say it saved and keep nothing.** That lasts until the console is reset or the game is started again; what you earn before then is gone at power-off.
- Finding games added inside folders at start-up hasn't been tested on real hardware yet.
- In Game Reset can't return to Aether from a few games, such as the Grandia English translation; they reset the console instead.
- A few games with a very large disc header can't use In Game Reset when forced to JHL, such as Rise 2, World Series Baseball and Worldwide Soccer. In those games, A+B+C+Start goes to the CD player. Auto runs them under CWX, where it works.
- With In Game Reset off, CWX games reset the console instead of opening the CD player.
- Cheats don't work in Saturn Bomberman (USA) or Worldwide Soccer (USA) with either loader: the game overwrites them. Launch Options shows "CHEATS NOT SUPPORTED FOR THIS GAME".

## Credits and licenses

See [CREDITS.md](CREDITS.md). License texts are in `LICENSES/`.

| Path | License |
|---|---|
| `menu/` | BSD-3-Clause (some files MPL-2.0; `menu/launcher/kai` GPL-2.0; `menu/lib/satiator` public domain; `menu/lib/saturn-io` MIT) |
| `online/` | BSD-3-Clause, by Rudger (some files MIT; the WiFi adapter's link `patches/common/p2link.h` and the files that include it GPL-3.0-only, and so is every program built with it: see `LICENSES/SATURNET.txt`): `sb/`, `patches/`, `helper/`, `tools/mk*.py`, `aether/` |
| `manager/` | GPL-3.0-or-later |
| `tools/`, `contract/` | MIT |
