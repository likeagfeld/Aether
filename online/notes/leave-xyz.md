# X+Y+Z+Start leaves, A+B+C+Start resets together: the survey

A trial, not a rule. Today any A+B+C+Start leaves the online game. The idea: holding X+Y+Z+Start for about half a
second leaves, and A+B+C+Start is the game's own soft reset again, on every console at the same run.
Read from the hooks and each game's NOTES.md (2026-12-23); nothing here was run. "?": the notes do not say.
"(general)": known of the game, not from the notes.

- **T**: the reset goes to the game's title. Every console has the same pads at the same run, so the combo is let
  through and all of them reset on that run.
- **R**: the reset leaves through the BIOS, where Aether's guard takes it. The helper's room Restart does it instead:
  every console leaves and the same game starts again.

| Game | Own reset | Goes to | Treatment | X/Y/Z in the game, notes |
|---|---|---|---|---|
| Battle Garegga | 0x0601CA14, either pad | title (inferred) | T | mapped; rapid fire |
| Blast Chamber | all players' combo | BIOS, a save on the way | R | ? |
| Saturn Bomberman | 0x060293A4, 0x0600627C | BIOS | R | 1-byte wire without X/Y/Z: each console judges its own pad |
| Burning Rangers | 0x0601E246 | title (inferred) | T | X/Z navigation, Y camera |
| Cho Aniki | mode 99 in play | title (probably); BIOS at the title | T in play, nothing at the title | ?; no save |
| Cotton Boomerang | 0x060089D0 | ? | T if title | ? |
| Death Tank Zwei | none online | - | none | A+B+C+Start is that player's self-destruct |
| Die Hard Arcade | none found | - | R or none | key config |
| DoDonPachi | 0x060230C0, P1 or P2 | title, or the CD player when a flag is set | T, checking the flag | ? |
| Fighting Vipers | 0x060228DA | ? (title likely) | T | used (general) |
| Fire Pro S | 0x06004558, "restart" | ? | T or R | reads X/Y/Z/L/R |
| Guardian Force | 0x0601E884 | ? | T if title | custom keys |
| Guardian Heroes | any seat, 0x06004A5A | title in play, BIOS at the title | T in play, nothing at the title | Z and others |
| Keriotosse | kernel 0x06004448 | ? | T if title | ? |
| Legend of Oasis | held combo; Game Over too | title | T | all used; Z opens the menu |
| Fighters Megamix | 0x0602035A, P1 or P2 | replays the boot, then the title | T, hardest | used (general) |
| Radiant Silvergun | none found; A+B+C while paused calls 0x060657F4 | quit to title (probably) | none or R | weapons |
| Street Fighter Alpha | 0x0600F164 | BIOS | R | attacks (general) |
| Three Dirty Dwarves | title soft reset | BIOS | R | ? |
| Virtua Fighter 2 | 0x0600432E | ? (title likely) | T | used (general) |
| WarCraft II | 0x0604AA04 | BIOS | R | not lockstep: its leave is separate code |
| Winter Heat | 0x06025228, any player | title | T | ? |

What a reset must leave equal: the random state (Guardian Heroes seeds from the clock at boot; Megamix, Fighting
Vipers and VF2 arm at the title's init), pass counts, the title's countdown, movie sync, the shared save.

## Pads without X, Y and Z

Only the Mega Drive 3-button pad (id 0xE1) has none (SMPC manual, table 3.14). The Mission Stick has A, B, C, X, Y, Z,
L, R and Start (its format sheet, table 1.1; with two sticks, X/Y/Z are the second one's triggers). The Arcade Racer
lacks only L and R (Sega's standards, 2.3.4). Both send the buttons in the same two bytes as the standard pad.

What each hook takes as this console's pad, from its decoder. "No": the hook reads no buttons from it, so that player
cannot play or leave with it today either.

| Game | 3-button pad | Mission Stick, wheel |
|---|---|---|
| Battle Garegga, Guardian Force, Fire Pro S | no | no (ids 0x02 and 0x16 only) |
| Blast Chamber | no | stick yes, wheel no (0x02 and 0x15 only) |
| Radiant Silvergun, Die Hard Arcade, Legend of Oasis | no | no (digital pads only) |
| Street Fighter Alpha | no | stick yes, wheel no (an analog device of 5 bytes) |
| Cotton Boomerang, DoDonPachi, Winter Heat, Keriotosse, Death Tank Zwei | no | yes |
| Fighting Vipers, Fighters Megamix, Virtua Fighter 2 | yes (any id) | yes |
| Guardian Heroes, Saturn Bomberman, Cho Aniki | yes (any device with data) | yes |
| Burning Rangers, Three Dirty Dwarves, WarCraft II | ? | ? |

So with X+Y+Z+Start, the 3-button pad needs another way out in six games, nine at most. The same one serves every game:
the phone page. The host's "End game" does it today. For anyone else, a "Leave the game" button would be a helper change
only: every hook that says LEAD 0x40 resets its console when the helper sends RESET. Whether today's "Leave the room"
brings a playing guest's console back is not checked.

## The leave flag and the console's reset

LEAD 0x80 (the helper idles the pad for good) comes from the pad sent with a run; the console's reset comes from
`ls_leave_watch`, two calls in a row. In every hook with a watch, one short press can therefore set the flag and not
reset the console. `claude/leave-flag-agree` fixes that for all games. What differs per game is whether both look at the
same reading:

| Game | Flag from | Reset from | Agree on the buttons? |
|---|---|---|---|
| Battle Garegga, Cotton Boomerang, DoDonPachi, Fighting Vipers, Fire Pro S, Guardian Force, Street Fighter Alpha, Virtua Fighter 2 | the step's pad | the same value | yes |
| Blast Chamber, Burning Rangers, Cho Aniki, Die Hard Arcade, Guardian Heroes, Radiant Silvergun | the step's pad | the same port, read at a field | yes, at another moment |
| Keriotosse, Legend of Oasis, Three Dirty Dwarves | presses added up over fields, the combo only if one field had it all | the field's pad | yes |
| **Saturn Bomberman** | presses added up over fields (`G.local`) | the field's pad | **no**: A+C, then B+Start in a later field of one run, sets the flag |
| **Death Tank Zwei** | presses added up over fields (`G.vbo_pad`) | the field's pad (`G.vbo_held`) | **no**, the same way |
| **Winter Heat** | Start now, with A, B, C from any field since the last step (`G.f_any`) | the field's pad | **no**, the same way |
| Fighters Megamix | the step's pad | no watch in its hook: only the helper's RESET | the flag alone decides |
| WarCraft II | its leave state, once decided | the same state, then the helper's RESET or 720 fields | yes |

The three "no" rows need the flag to come from the watch itself, not only a longer hold. They hold for X+Y+Z+Start too.
