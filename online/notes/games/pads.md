# Pads, multitaps and the 3D pad

**What we do about it**
- Replace the game's one pad reading, not the players' code: each step gets all players' pads from the shared message. Find *every* reader: Virtua Fighter 2 has about a dozen.
- More than two players: the hook tells the game that a multitap is plugged in, only online. Saturn Bomberman and Death Tank Zwei get two six-player taps, Guardian Heroes and Fire Pro Wrestling S one, Winter Heat, Blast Chamber and NBA Jam TE one with four pads.
- The game may look at its own pads in the picture interrupt as well. Put the shared pads back there every field (NBA Jam TE: without it 1,912 of 3,000 steps differed).
- Empty places answer "no buttons" on every console, also when a real pad is plugged in there.
- With 4 bytes a pad (`LS_PADW 4`) the buttons are in the **upper** half. Duke Nukem 3D looked for A+B+C+Start in the lower one and nobody could leave.
- Up and down at once is a message of ours (`LS_PAD_SYNC`, `LS_PAD_ABSENT`) and must never come from a pad.

**The 3D pad in analog mode** reports another type (0x16):
| Game | State |
| --- | --- |
| Blast Chamber | hung on its first screen; fixed, plays with the D-pad |
| Street Fighter Alpha | the first check differed; fixed |
| Burning Rangers | the stick is sent too (4 bytes a pad) |
| Sega Rally Plus, Daytona | wheel and pedals are sent too: 7 bits of wheel, 5 of each trigger (4 bytes a pad); tried on the emulator |
| Sonic R, Duke Nukem 3D | works as a direction pad: Sonic R turns the stick into directions itself |
| Battle Garegga, Guardian Force, Cotton Boomerang, Fire Pro Wrestling S, Keriotosse | buttons work by reading |
| WarCraft II | supported by the port |
| Radiant Silvergun | only the digital pad's type is accepted |
| all others | **not checked** |

The usual test is one digital pad and one 3D pad in analog mode.
