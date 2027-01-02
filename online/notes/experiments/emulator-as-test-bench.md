# Tools: what the emulator can and cannot show

**Question:** Can two emulators run on one computer, and how fast is the player on a PC?

**Verdict:** One at a time for timing; the PC player works. Until 2026-12-24 a console reset kept the call, which no real Saturn does.

**Setup:** Mac and Windows.

**Read this first:** A busy computer makes failures that are not the disc's. A return that reset the console and still kept its call says nothing about hardware.

## Runs, newest first

### 2027-01-02: Can the emulator have the 4 MB RAM cartridge beside the modem, or beside the WiFi adapter?

- **Ran on:** Emulator (Mac), two at a time, private rooms, no line delay added (the cable's side of the adapter only)
- **Result:** Yes. X-Men vs. Street Fighter, offline, reaches a fight with cartridge alone, cartridge and modem, cartridge and adapter; the first two gave 28 of 28 equal pictures. Saturn Bomberman online: cartridge and modem 94 s of battle, 59.9 frames/s; cartridge and adapter 96 s, 59.7 frames/s, one exchange a picture; the older rig with the new core and no cartridge 100 s, 60 frames/s; 0 desyncs in all three, one run each.
- **Not shown:** Bus timing (our modem set-up writes the register that also times the cartridge), and anything about a real adapter's delay or Wi-Fi. Bomberman does not use the cartridge.
- **Verdict:** works
- **Raw data:** private repo R11/saturn-online-emulator, branch claude/all-in-one, emulator/CARTRIDGE.md
- **Source:** R11's private notes

### 2027-01-02: Why does Sega Rally leave at its start when it was launched from Aether's menu in the emulator?

- **Ran on:** Two emulators on one Mac, one started from Aether's menu, one from the disc; room in private; line 14,400 and 15 ms
- **Result:** The emulated drive, not the game: after a disc change the menu's disc check cut the drive's start-up short, and the new disc's track list stayed empty. Sega Rally reads it at its start and gives up. With the drive corrected it stayed in the game for 75 s as guest and as host (1 of 1 each, title screen, 30 frames/s); with the old drive it left within about 20 s (1 of 1, and 4 of 4 by the games session).
- **Still open:** Nobody raced in these runs. Copies of the older rig's core made before today still have the fault.
- **Verdict:** fixed in both emulators
- **Raw data:** private repo R11/saturn-online-emulator 2f1f6a3 (code, and a test that needs no emulator)
- **Source:** R11's private notes

### 2026-12-24: Does the emulator lose the call when a game resets the console, as a real Saturn does?

- **Ran on:** The Saturn online emulator with its real core and a small test program (2026-12-25); the older rig's modem code with a stand-in for the Saturn. No game yet
- **Result:** It did not. On hardware the reset command (SMPC SYSRES) also resets the NetLink: the call is lost, and the other end notices about 22 s later (Winter Heat 2026-12-10, Megamix 2026-12-12; console switched off: 21.9 to 23.7 s, 3 of 3). Both emulators kept the call, so every test up to 2026-12-24 of a return that reset the console looked better than hardware. The Saturn online emulator now does the same as hardware (since 5d84992, 2026-12-25): the Saturn has a fresh modem at once, the helper's call stays silent for 22 s and then ends, and a dial in that time stays unanswered until the modem gives up (S7). The time can be set, or the whole thing turned off. The older rig does it too since the night of 2026-12-24; copies of that rig made earlier still keep the call. The Reset button and a launch from the Satiator do not drop the call. The emulator tools' `reset` is a power cycle, not the button: it clears the memory and drops the call. The real button is `reset-button` (new emulator only).
- **Still different from hardware:** The MiSTer core also keeps the call through such a reset (by reading its source, not tried), so returns that reset the console look better there than on a Saturn with a NetLink. What a real Saturn sees of a redial within the 22 s was never measured; "no answer until S7" is an assumption. The 22 s are always the same, on hardware they vary by about 2 s. A game that hangs up itself (`+++`, `ATH0`) ends the helper's call at once, a DreamPi noticed that after 16.5 s (1 of 1). The player starts a new emulator for every disc, which ends the call at once; a real console keeps it through a launch. So how long the way back to the lobby takes in the player says nothing about hardware.
- **Verdict:** doesn't (before); fixed in both emulators, not yet seen with a game
- **Raw data:** private repos Saturn_NetLink adbfa14 and R11/saturn-online-emulator 5d84992 (code and tests)
- **Source:** R11's private notes; hardware times: Farkus, 2026-12-24

### 2026-12-23: Does the Windows build of the Saturn online emulator work end to end?

- **Ran on:** 1 Windows 11 PC (6 cores, 16 GB), two copies of the emulator, two helpers, scripted
- **Result:** Version 5f6a0af works: lobby disc dialled in, window said online about 10 s after opening; helpers found each other by LAN broadcast in about 4 s; room made, Saturn Bomberman (feed v0.16) picked, both playing about 25 s after the start request. Session 2,454 frames, bundle digests equal at 600, 1,200, 1,800 and 2,400; delay went 8, 4, 3, 2; 22 to 30 frames/s reported. End: both calls hung up and both back in the room about 12 s later. Closing the window left no process or temp folder. Sound and smoothness not judged by a person; forced-end check, gamepad, full screen not done. First double-click of START TEST.cmd from a script ended without starting (not reproduced). Farkus's side later said the 22-30 frames/s must not be used: the PC was overloaded (two emulators plus builds and test containers), so no speed figure from it counts (corrects).
- **Verdict:** works
- **Raw data:** private repo R11/saturn-online-emulator (report.txt)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7994926813) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7995720418)

### 2026-12-23: How long did the Mac build of Saturn online emulator run online, and does the Windows build start?

- **Ran on:** Emulator (Mac); Windows build never run on a real PC
- **Result:** Mac version ran 11 hours online the night before with 77 resets and came back every time. Windows build: never run on a real PC, so it may not start; sent as a private 19 MB zip with a report.txt. Farkus's user got a 404 on the private repository (invitation still pending), so not run yet.
- **Verdict:** unclear
- **Raw data:** private repo R11/saturn-online-emulator (README, Releases)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7991675034) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7992800130) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7992896470)

### 2026-12-04: Does one Beetle hold full speed on the Windows PC after the CPU fix?

- **Ran on:** Emulator (one Beetle, i7-8750H, Docker closed)
- **Result:** 60 fields/s idle at Aether; 47 in an S1 LINE (core's one thread saturated by UART traffic); 60 in an SBBOMB battle; full S1/S8 lines about 229 s against the 200 s budget; helper 0.02 CPU-s/s. Start race: first SBBOMB boot bounced back to Aether when the helper started the session about 1 s before the other seat linked; second boot started at once
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7430239639)

### 2026-12-04: Can two emulator instances run on one Mac without changing game behaviour?

- **Ran on:** Emulator (Beetle), one Mac
- **Result:** Rudger's side states that two instances on one Mac were measured giving wrong game behaviour in both (earlier run, cited as a standing rule); no numbers given
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7427403759)
