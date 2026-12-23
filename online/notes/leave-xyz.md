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
Pads without X/Y/Z: the phone page's "Leave the room".
