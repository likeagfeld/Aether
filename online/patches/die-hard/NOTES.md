# Die Hard Arcade (USA): two players online

Disc: Die Hard Arcade (USA) MK-81057 V1.001, Redump, Track 01 md5 cf92e7e4283e4b00a74855d5ec98a35f, 42 audio tracks.
The online disc is SBDHL; its match id is in `tools/mkonline.py`.

**State: plays in step on a real Saturn, a MiSTer and emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

The arcade game for two at the same time, as at home; player 2 joins with START. DEEP SCAN and OPTIONS are on the title's menu.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py dh, rig/twocon.py dh)
/usr/bin/python3 -I mkdh.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
DH_CUE="SRC.cue" /usr/bin/python3 -m unittest test_hook               # needs the retail disc and the rig's build
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder DH/ (`patches/common/disclayout.py`), and the game
reads its files there: it uses the folder it was booted from. 0.BIN, the program, is changed in RAM only. DHIP.BIN is the
game's IP at 0x2000 bytes with the hook behind it.

## Memory

- 0.BIN at 0x06004000, its variables 0x06096D9C-0x060CB46F, then its heap. It clears its variables only, so `hook_boot` clears
  everything above them and low RAM.
- The hook is in the IP's tail from 0x06002E40, its variables at 0x06002200.

## The game and the hook

- **One step a frame wait** (0x06029E24), which every loop calls, 60 or 30 times a second.
- **Lockstep starts when the main loop has set up its heap** (0x060971B8): the LOADING screen before takes as many steps as each
  drive needs.
- **Reading ahead from the disc** (0x0600A0E4) depends on the drive, so it is off in a session: areas load when they are
  entered, with no step.
- **The pads**: the vblank-out reads them every field; in a session it only takes this console's, and the step runs the game's
  own read (0x060158C8) twice on the shared pads: once for the latest state, once for the step's presses, credits and joins.
- **Random numbers** (0x0601627C) start from the step count, which starts from the room's value in a session.
- The title does not run into the attract mode in a session.
- The game picks a table by the console's region; in a session it is always the American one.
- The second processor only counts its idle time.
- No reset by buttons was found in the game.

## Saves and unlocks

None: the game never uses backup RAM, and nothing is locked.

## Runs

- A MiSTer with an emulated console, 2026-11-26: 87,000 steps in 36 minutes, no split; players and games were changed from the
  room's page.
- Two emulated consoles on a modelled modem line, 2026-11-26: 42,000 steps, no split. From press to screen 11 to 14 frames
  on a short line, 17 to 18 on a long one; the disc before it, on Sega's own networking, took 17 to 18 and 29 to 30.
- One emulated console against itself with other timing: 20,000 steps equal.
- Two real Saturns, 2026-12-11: started, played and returned.

## Open

- The attract's streaming (0x0600A60A) follows each console's drive; no effect on the game was found.
- A session with a Japanese or European console was not tried.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the second scene: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
