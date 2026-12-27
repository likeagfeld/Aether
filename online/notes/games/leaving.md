# Leaving, and the way back to Aether

A+B+C+Start leaves in every game today (`LS_LEAVE_SET` in `common/lsnet.h`), held for two fields.

**What we do about it**
- `ls_leave_watch()` counts the buttons, tells the helper first, then `ls_sysres()` goes back through Aether's return code; without Aether it starts the disc again.
- **The game's own reset is off online**: one player's press would otherwise reach every console.
- During loads and waits no step runs, so the picture interrupt looks too: `LS_LEAVE_QUIET` (Virtua Fighter 2, Fighting Vipers, Cotton Boomerang), `LS_WAIT_LEAVE` (Guardian Heroes, The Legend of Oasis), own code in Burning Rangers.

**Traps we have met**
| Trap | Game | Fix |
| --- | --- | --- |
| The game writes over Aether's return code at 0x06002800 | Street Fighter Alpha; Astal | keep a copy, put it back just before leaving (`LS_GUARD_PREP`, `sfa_igr.h`) |
| The game leaves the console on its other clock; Aether's picture shook | Winter Heat, Burning Rangers, WarCraft II, Fighters Megamix, Die Hard Arcade | Aether's return sets it back; without Aether, `LS_LITE_PREP` does |
| **Our own code or save lies over Aether's return code** (0x06002800 to 0x06002D47). The emulator can't show it: there is no Aether in it | Sonic R's first build | `python3 -m unittest test_igr_ranges` in `patches/common/tests` after `build.sh`; never skip it |
| The drive's "disc changed" mark is still up after our loader, and the game leaves for the console's menu | Decathlete, Sega Rally Plus, Daytona | `hook_boot` clears it |
| A+B+C is a move and Start pauses | Radiant Silvergun, Death Tank Zwei | two fields held; another set of buttons is prepared (`LS_ABCS_PLAY`) |
| The hook watched the wrong bits | Three Dirty Dwarves | its pads have a format of their own |

**When the call drops in play (2026-12-26)**

`LS_DROP_RESETS` takes the console back to the room program by itself. In the discs of `claude/lost-call` and the three newer games it was tried in a room with the line cut. The older discs below were only read, not tried:

| What happens now | Games |
| --- | --- |
| Back to the room program by itself | Bomberman, Keriotosse, Fire Pro, The Legend of Oasis, Cho Aniki, Cotton Boomerang, Street Fighter Alpha, Three Dirty Dwarves |
| Plays on alone, not stuck; A+B+C+Start is the game's own reset to its title, not the way to the room | Fighters Megamix, Fighting Vipers, Virtua Fighter 2, Guardian Heroes, Guardian Force, Battle Garegga, DoDonPachi, Burning Rangers, Winter Heat |
| Plays on alone; what A+B+C+Start does then is not known | Radiant Silvergun, Blast Chamber, Death Tank Zwei |
| Plays on alone, no reset of its own | Die Hard Arcade |
| Its own way: A+B+C+Start leaves within 12 s; by itself: not known | WarCraft II |

**Rule:** nobody is stuck in the 13 that play on, so their discs stay as they are. Put `LS_DROP_RESETS` in whenever one of them changes anyway, and try it with `--cut` (step 25b in new-game.md).

**Open:** Street Fighter Alpha can't leave during a load. In The Legend of Oasis and Guardian Heroes a wait can't be left while the picture is off. On real Saturns all 22 came back from an idle game on 2026-12-23; leaving in the middle of a load was not tried there.
