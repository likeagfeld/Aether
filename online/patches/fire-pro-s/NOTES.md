# Fire Pro Wrestling S (Japan): two to six players online, in English

Disc: Fire Prowrestling S - 6Men Scramble (Japan) (2M) T-4308G V1.005, Redump, Track 01 md5 737e83c03bb52f42a2d1e734cda1117b,
one audio track. No other pressing and no patched image. The online disc is SBFPS; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read
from its code unless a line says otherwise.

## What a session plays

The game's own modes for a six-player tap, one player a console; seats without a player are the computer's. The text is
kactusken's English translation with real names and everything unlocked. **The openings can't be skipped**: the title's pictures
load only in them. There are no saves in a session.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py fps, rig/twocon.py fps)
/usr/bin/python3 -I mkfps.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_fps test_late && /usr/bin/python3 prove_fail.py
FPS_CUE="SRC.cue" /usr/bin/python3 -m unittest test_mkfps             # with the retail disc
```

## The disc

- **English**: `mkfps.py` applies `kactusken-v0.1-real-names-unlocked.xdelta` with our own decoder (`common/vcdiff.py`) and
  checks that the result is kactusken's release. It changes 1ST.BIN, 2ND.BIN and FPS.SBL where they stand.
- Every retail sector of Track 01 stays otherwise; the retail root becomes the folder FPS/, and its 17 files are listed in the new
  root too. FPSIP.BIN is the game's IP at 0x2000 bytes with the hook behind it.
- 2ND.BIN also changes on the disc: the title never runs into the attract mode, and PRESS START shows steadily.

## Memory

- 1ST.BIN at 0x06004000. Its match monitor, 0x06016398-0x06016E7F, is used by nobody: the hook's variables are there. The hook is
  in the IP's tail from 0x06002E40.
- `hook_boot` clears everything above 0x06056254 and low RAM. Aether's return code at 0x06002800-0x06002D47 stays.

## The game and the hook

- **One step a pad step** (0x060055F8), which runs in the vblank-out when a frame is due, at most 60 a second. The hook shows it a
  six-player tap on port 1 with the shared pads; seats without a player are empty connectors. The hook waits there with
  interrupts masked.
- **Random numbers** (0x06056250) and the frame count they are mixed with start from the room's value.
- **Backup RAM is off** in a session: the game is told there is no device.
- **A late step**: a vblank-in held up by the wait sent the frame twice, without sprites the second time. `hook_getper` clears
  the flag before it lets interrupts through (`test_late.py`).
- **Switching the picture on** in the vblank gave one console a step without a frame. `hook_disp_on` clears the frame first.
- **The openings** count frames only, so they end together. Music streams from the disc (FPS.STR); its answers are never
  asked for.
- A+B+C+START is the game's own restart; in a session it leaves instead.
- If a split ever shows in the check's part `fields` first, look at the picture being switched off (0x0600443C): a very late
  vblank-in there could give one console a step more. It was forced once, never seen.

## Runs

- Two emulated consoles, one with a slower drive, 2026-12-25: loads and matches, every check equal.
- Two emulated consoles through two helpers, 2026-12-24: over 2,200 checks each in Adaptive and Per player, all equal.
- Two real Saturns, 2026-12-14: about 4,800 frames, a match, and back to Aether.

## Open

- What the second processor does was not read.
- More than two consoles in one match on real Saturns.

## Credits

- **kactusken**: the English translation v0.1 (github.com/kactusken/Fire-Pro-Wrestling-S-Six-Men-Scramble-English),
  MIT; his licence is `LICENSE-kactusken.txt`, his xdelta is shipped unchanged.
- **Malenko**: the first English patch (v0.91, 2022), which pioneered translating the game.
- **32bits**: the research into the game's hidden content that the Unlocked patch builds on.
- **The user** (LikeAGFeld): the port's choices: every six-player mode online, no saves online, the English
  Real Names (Unlocked) build, the name "Fire Pro Wrestling S (Aether)".
- **R11**: the switchboard and the lockstep transport this disc runs on, and the hook's home.
