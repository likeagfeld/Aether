# Guardian Force (Japan): two players online

Disc: Guardian Force (Japan) T-9905G V1.002, Redump, Track 01 md5 bcfc800d2697f324f4092d0f3c0b1286, one audio track (the
warning). The online disc is SBGFORCE; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read from its code
unless a line says otherwise.

## What a session plays

The arcade game for two at the same time, as at home; player 2 joins with START at any time, and credits are the game's own.
Options are the host's, from the shared save. The 3D pad's buttons and D-pad work in a session (the retail game takes digital
pads only).

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py gf, rig/twocon.py gf)
/usr/bin/python3 -I mkgf.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_gf && /usr/bin/python3 prove_fail.py
GF_CUE="SRC.cue" /usr/bin/python3 -m unittest test_gf test_hook       # with the retail disc; test_hook needs both builds
```

## The disc

Every retail sector of Track 01 stays; the retail root becomes the folder GF/ (`patches/common/disclayout.py`). `mkgf.py`
lists each changed word of KERNEL.BIN and why: **the changes must be on the disc**, because the game loads KERNEL.BIN again at
every return to the title. 0.BIN stays retail. GFIP.BIN is the game's IP grown from 0x1800 to 0x2000 bytes with the hook
behind it.

## Memory

- 0.BIN at 0x06005000 loads KERNEL.BIN to 0x06016000 and one scene at a time to 0x06064000 (title, stages, ranking, endings).
  0x06004000-0x06004FFF is shared by all scenes: players, options, scores, credits.
- The kernel's heaps are 0x00200000-0x002A2FFF and 0x060B8000-0x060EFFFF. It never clears them, so `hook_boot` clears low RAM
  and everything above 0.BIN's variables.
- The hook is in the IP's tail from 0x06003310: 0.BIN writes up to 0x06003307 after the boot (seen on the rig). Its variables
  and the save are in the IP's security code, 0x06002100-0x060027F7. Aether's return code at 0x06002800-0x06002D47 stays.

## The game and the hook

- **One step a game frame**: every scene's loop calls the kernel's frame function 0x06016950, whose slSynch is the hook's.
- **The vblank reads the pads**, every field, into three words the frame function joins (0x06016A20). In a session that read
  is off and the step writes all three with the shared pad, which joined give exactly that pad.
- **The vblank also counts coins into credits**, one a field (0x0602F1C4): in a session once a step.
- **Random numbers**: 55 longs at 0x06051390, set to a fixed start at every scene change. Left alone.
- **A stage's pictures stream from the disc** (MCV_ST?.BIN) as fast as each drive can, but the game waits, without a step,
  until the bytes it needs are in. After 180 tries it goes to the BIOS's CD player.
- Music is sequenced. Only the ending asks whether it is over (0x06076278).
- A+B+C+START is the game's own reset (0x0601E884); in a session it leaves instead.
- No clock or beam position is read by the kernel or the scenes; the second processor does Sega's library work only.

### Pad read

0x0601E0A8 takes the word of each player's digital pad (id 0x02), active low: `R L D U St A C B | R X Y Z L 1 1 1`. Players 1
and 2 are the first two such pads at each scene's start. In a session `hook_per` shows the game two, on every console.

## Saves and unlocks

- `GUARD_FORCE`, 0x1D0 bytes: five score tables and 16 option bytes. The online disc uses `GUARDF_ON`, so the retail save is
  never touched. The host's save is kept in memory for the whole session; only the host's console writes back.
- Mono or stereo (option +2) is each console's own setting, in a session too; only the sound driver gets it.
- **Nothing is locked.**

## Runs

- Two emulated consoles, one with a slower drive, 2026-12-24: the ending, credits, ranking and title; all 4,500 checks equal.
- Two emulated consoles, 2026-12-13: a session in step.
- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.

## Open

- Whole stages with a slower drive, and a very slow stream (the 180 tries).

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the practice stage: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
