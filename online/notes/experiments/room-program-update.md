# Launch: a new room program in a disc already made

**Question:** Does a made disc work after only its room program is replaced?

**Verdict:** Works on the emulator; not tried on hardware.

**Setup:** The released discs, updated with `mkdisc.py --room`; Aether on one emulated console with a scripted second player.

## Runs, newest first

### 2026-12-26: Does the "Starting" card stand until SEGA's licence screen, with no blue screen between?

- **Ran on:** Emulator, one console from an Aether room, room program of claude/room-labels a74ca31b
- **Result:** Yes in Saturn Bomberman, Street Fighter Alpha and Three Dirty Dwarves; the last did not show our picture during its own load. The question "1 player did not load" has Aether's look. First try of Three Dirty Dwarves waited for the second player: the helper did not know the disc's new id
- **Verdict:** works (emulator only)
- **Raw data:** \~/sblab/room-labels/p1-out, tdd-out
- **Source:** R11's own run

### 2026-12-24: Do discs with the first new room program start, play and come back?

- **Ran on:** Emulator, discs updated with the 176,220-byte room program of claude/room-screens
- **Result:** Blast Chamber, Street Fighter Alpha and Battle Garegga started from an Aether room, played and came back (Aether's HELLO 6.7-7.0 s after the leave was seen). Saturn Bomberman started; after a Reset its own lobby showed the new room screens. One HELLO a boot, now that the Satiator check is gone. "Set your 3D pad to digital for this game" shows in Street Fighter Alpha with one 3D pad on analog, and stays off when a normal pad is in port 2. "Starting ..." stays up while the save is fetched. The released Street Fighter Alpha disc shows no game title on its card; the updated one does. Both show about 1.3 s of bare blue background before the game loads
- **Verdict:** works (emulator only)
- **Raw data:** \~/sblab/room-update; claude/room-screens df29683a
- **Source:** R11's own run

### 2026-12-24: First try of the same run

- **Ran on:** The same setup
- **Result:** Broken off after Blast Chamber had started, played and come back: the test script had no entry for its own check
- **Verdict:** unclear
- **Raw data:** nothing kept
- **Source:** R11's own run
