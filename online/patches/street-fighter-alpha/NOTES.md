# Street Fighter Alpha (USA): two players online

Disc: Street Fighter Alpha - Warriors' Dreams (USA) T-1206H V1.000, Redump, Track 01 md5 bdc3ac318f0b249b07399d7a7c4eeea4,
49 audio tracks. The online disc is SBSFA; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything about the retail program was read
from its code unless a line says otherwise.

## What a session plays

The disc as at home from the intro on; VERSUS MODE is what was played. Options, rankings and unlocks are the host's, from the
shared save.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/lsharness.py sfa, rig/twocon.py sfa)
/usr/bin/python3 -I mksfa.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_sfa test_sfa_igr && /usr/bin/python3 prove_fail.py
SFA_CUE="SRC.cue" SFA_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_sfa test_hook  # with the retail and the built disc
```

## The disc

Every retail sector of Track 01 stays but BACKUP.Z's; the retail root becomes the folder SFA/
(`patches/common/disclayout.py`), its files are listed in the new root too: 240 records of the 255 the game's table holds.
1STREAD.PRG, the program, moves behind the last file with the hook at its end. BACKUP.Z, the save screen, gets our save name and
the open fresh save. SFAIP.BIN is the game's IP grown from 0x1800 to 0x2000 bytes, for the room program's two words only.

## Memory

- 1STREAD.PRG at 0x06008000-0x060567DB, then the hook, its variables and the shared save at 0x06057800; the scenes' programs
  load at 0x06058000, 0x06070000 and 0x002F0000. That gap stayed untouched over 24,000 fields of retail play (emulator).
- 0x06002000-0x06007FFF is the game's, so the IP's tail can't hold a hook, and **Aether's return code does not survive there**
  (The return, below).

## The game and the hook

- **One step a pass of the main loop**, after its frame wait (0x0600F2CC). `hook_boot` changes the program in RAM, only in a
  session and only if every word is the retail one.
- **Lockstep starts at the boot's scene 8** (0x06056630), about 13 s in: the logos before it end on another pass on every
  console. There the random word 0x0603613C gets the room's value and the pass count starts from 0.
- **The step waits for the music's command** (flag 0x06055E6C): intro and menus go on when the drive has taken it. If the drive
  never does, the step never ends; the retail game waits on it in places too.
- **The pads**: the hook writes both players' blocks (0x06039498, 0x060394A4) as the game's own routine would, an absent player
  as a pad with nothing held.
- The second processor unpacks files.
- A+B+C+START is the game's own reset (0x0600F164); in a session it leaves instead. In a load it counts when the load is over.

### The return

Aether's return code lives at 0x06002800-0x06002D47 and only runs while its sum is right. This game writes over it: the BIOS's
backup library at the boot, the disc reads' copy loop (0x060270B0) and the second processor's unpacker (0x06011734). So:

- `hook_boot` keeps a copy at 0x002FF400 (`sfa_igr.h`), read past the cache, and every leave puts it back just before the jump.
- Before that it waits until the second processor's job word 0x0603E2D0 is 0, or gives up after a while and lets the console
  reset.
- The copy's place is above every program that loads at 0x002F0000, and nothing read or wrote there in 5,000 steps (emulator).
  `rig/test_returncheck.py` checks a leave, with a build without the copy that must fail.

## Saves and unlocks

- `SF_ALPHA_00`, 0x7D4 bytes: options, buttons, rankings, versus records, and two sums at its end. The online disc uses
  `SF_ALPHA_ON`, so the retail save is never touched. The host's is kept in memory for the whole session; only the host's
  console writes back. The game reads it once, at the boot, and writes it from the BACKUP menu.
- **Everything is open in a fresh save**: `hook_fresh` sets M. Bison, Akuma, Dan (+0x76 to +0x78) and TEAM MODE (+0x79).

## Runs

- Two emulated consoles through two helpers, 2026-12-24: over 3,200 checks each in Adaptive and Per player, all equal.
- Two real Saturns, 2026-12-23: about 1,000 checks in each of two sessions, all equal but the very first: a 3D pad on one
  console changed it. That is fixed since.
- Leaves on the rig, 2026-12-22: five moments from step 15 to 4,942, all back to Aether.

## Open

- Not played in a session: arcade, training and team mode, the ending, and most characters. Their files may use the copy's place.
- Whether the select screen shows the opened characters was not looked at.
