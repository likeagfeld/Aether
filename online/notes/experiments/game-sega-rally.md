# Game: Sega Rally Championship Plus

**Question:** Does the NetLink Edition's race for two consoles, each with a full screen, run with our own networking instead of Sega's?

**Verdict:** Works on the emulator, one race.

**Setup:** The first cut of the patch on `claude/sega-rally` (local), made from the NetLink Edition (USA). Two consoles with scripted presses; no helper and no room yet.

**Read this first:** **Never done:** a real Saturn, a room, the rematch, returning to the menus after a race, a 3D pad's analog steering, a 60 ms line.

## Runs, newest first

### 2026-12-25: One race through the normal menus, each player's own full screen

- **Ran on:** Emulator, two consoles, digital pads, no line delay modelled beyond 5 fields each way
- **Result:** 2 Player Battle, both players choose their car, course, laps and options as in the normal game; then one 3 lap desert race until the time ran out, 11,002 steps. Each console showed its own car full screen and saw the other one. The lap times on both consoles agreed, and both came to the result screen with its rematch question. Memory was compared at the first race step only: both cars equal, apart from the mark for the console's own car and its view. Two earlier attempts stopped at boot, because of our own test disc and pad reading
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: summary.txt, a1 to a4
