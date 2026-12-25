# Tools: what the emulator can and cannot show

**Question:** Can two emulators run on one computer, and how fast is the player on a PC?

**Verdict:** One at a time for timing; the PC player works. Until 2026-12-24 a console reset kept the call, which no real Saturn does.

**Setup:** Mac and Windows.

**Read this first:** A busy computer makes failures that are not the disc's. A return that reset the console and still kept its call says nothing about hardware.

## Runs, newest first

### 2026-12-24: Does the emulator lose the call when a game resets the console, as a real Saturn does?

- **Ran on:** Both emulators' modem code, tested with a stand-in for the Saturn; no game and no real core yet
- **Result:** It did not. On hardware the reset command (SMPC SYSRES) also resets the NetLink: the call is lost, and the other end notices about 22 s later (Winter Heat 2026-12-10, Megamix 2026-12-12; console switched off: 21.9 to 23.7 s, 3 of 3). Both emulators kept the call, so every test up to 2026-12-24 of a return that reset the console looked better than hardware. The Saturn online emulator now does the same as hardware (branch claude/sysres-hangup, not merged): the Saturn has a fresh modem at once, the helper's call stays silent for 22 s and then ends, and a dial in that time stays unanswered until the modem gives up (S7). The time can be set, or the whole thing turned off. The same change for the older rig is written and tested, but not put in yet: there the call still survives. The Reset button and a launch from the Satiator do not drop the call.
- **Still different from hardware:** What a real Saturn sees of a redial within the 22 s was never measured; "no answer until S7" is an assumption. The 22 s are always the same, on hardware they vary by about 2 s. A game that hangs up itself (`+++`, `ATH0`) ends the helper's call at once, a DreamPi noticed that after 16.5 s (1 of 1). The player starts a new emulator for every disc, which ends the call at once; a real console keeps it through a launch. So how long the way back to the lobby takes in the player says nothing about hardware.
- **Verdict:** doesn't (before); fixed in the new emulator, not yet seen with a game
- **Raw data:** private repos Saturn_NetLink f8fe301 and R11/saturn-online-emulator afdca8b (code and tests)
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
