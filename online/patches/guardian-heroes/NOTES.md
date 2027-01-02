# Guardian Heroes (USA): two to six players online

Disc: Guardian Heroes (USA) MK-81035 V1.002, Redump, Track 01 md5 bfd0671f56d4580627f3a607cf1044a8, 23 audio tracks.
The online disc is SBGH; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns, a MiSTer and emulated consoles** (Runs, below). Everything about the retail program was
read from its code unless a line says otherwise.

## What a session plays

VERSUS for up to six and the story for two, one player a console. Each joins with START; in the story player 2 does so at the
character select. Everybody has the plain button layout, whatever his save says. START of anyone skips the movies for all. When
a player sits at "You Lost..." the game waits for him.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py gh, rig/twocon.py gh)
/usr/bin/python3 -I mkgh.py "SRC.cue" OUT [--plain]                   # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_mkgh && /usr/bin/python3 prove_fail.py
GH_CUE="SRC.cue" /usr/bin/python3 -m unittest test_mkgh test_hook     # with the retail disc; test_hook needs the rig's build
```

## The disc

Every retail sector of Track 01 stays but BUP_CHK.BIN's when it outgrows them; the game reads its files in the root by name, so
they stay there, behind our own entries. GH/ holds 0KRNL.BIN, the program. `mkgh.py` lists what it changes. GHIP.BIN is the game's
IP at 0x2000 bytes with the hook behind it.

## Memory

- 0KRNL.BIN at 0x06004000; the modes' programs (GAME, VS, TVS, DEMO, VSTART, OPTION) load at 0x06060000.
- The hook is in the IP's tail from 0x06003320. Its movie code comes in with BUP_CHK.BIN and is copied over the IP's dead code at
  0x06002E00. The shared save is at 0x06002100. Both parts are nearly full; there was no room for `LS_LSR_GONE`.
- The game reads some memory it never writes, so `hook_boot` clears everything above 0x0601D6A4 and low RAM.

## The game and the hook

- **One step a game frame**, in the vblank-out's pad read, with every interrupt masked while it waits.
- **What the wait held up must not count**: a vblank-in and a vblank-out arrive at once when it ends. In a session the two
  only take turns: a vblank-out lets a frame go, and the first vblank-in after the main loop is done with it is a step.
  Without that the frame's work ran twice, the two processors' job list broke, and the story froze.
- **Lockstep starts at the first movie**, about 15 s after the boot; each console checks its own save before.
- **Movies** never wait: a step is taken when the shared pads are in. After it every console steps on until all are done.
- **The pads**: a six-player tap with the shared pads. An absent player's is idle, not "all buttons".
- **Random numbers** (0x0601D6A0) start from the clock on the retail disc, from the room's value in a session. The count
  0x0601D6B8 goes by steps.
- **Background reads** (0x06009262) are finished before they return: until Sega's library has done all its work, not at the
  last byte.
- The second processor takes jobs from a list both the main loop and the vblank-out write (0x2601DFD8).
- **The game keeps MACL across calls**: built with `-mhitachi`.
- **Leaving** works while a console waits for one who is gone, too, but not while the picture is off. A+B+C+START is the game's
  own reset, which saves first (0x06004A5A).

## Saves and unlocks

- `GUARDIAN_HE`, 0x488 bytes: options, buttons, fighters, stages, endings, continues. The online disc uses `GUARDIAN_ON`, so the
  retail save is never touched. The host's is kept in memory for the whole session; only the host's console writes back.
- **Everything is open**: a fresh save has all fighters, stages, endings and the last option tier, and the game no longer asks
  about locked stages and options, so an older save has those too.

## Runs

- Two real Saturns, 2026-12-14: versus in step with every fighter, and back to Aether.
- A MiSTer and an emulated console, 2026-11-24: three story sessions of up to 92,000 steps and versus for two, no split. Six
  seats with four modelled players, 2026-11-21: 38 minutes of versus, no split.
- One emulated console against itself with other timing: 130,000 steps of story, equal.
- Two emulated consoles, 2026-12-23: the intro skipped by either seat, with lost messages and a slow drive, and 6,000 steps, no
  split.

## Open

- The story past its first stages on real consoles.
- A session started without a second player's disc made a real Saturn reset once (2026-12-13).

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS). Tried 2027-01-02 on two emulated consoles, the line cut in the story's first scene: back in the
room within 17 s, after the loads up to there had passed in step. The disc for this needs a new id (pins.json has the new source sum only).
