# Tools: what the emulator can and cannot show

**Question:** Can two emulators run on one computer, and how fast is the player on a PC?

**Verdict:** One at a time for timing; the PC player works.

**Setup:** Mac and Windows.

**Read this first:** A busy computer makes failures that are not the disc's.

## Runs, newest first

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
