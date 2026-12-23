# Press tables into real play: hand-over

For the rig that takes over the proof that each game's press table ends in real play on the rebuilt disc.
Nothing here has run on a real Saturn.

## What is in this folder
- `hwdrive.py`: the session driver. One copy beside each helper; it talks only to its own helper (the companion
  page's state and actions, and the helper's `ctl` socket: a helper started with `--debug-remote`). No helper change.
- `hwread.py`: pairs the two helpers' logs by session and prints one row a start (digests, differing checks, mode,
  delay, returns).
- `quiet.py`: refuses a step on a busy PC.
- `tables/`: `bomberman.json` (tried once, see below) and `probe.json` (pad path probe, not a play table).
- `tests/`: unit tests on the helper tests' simulated consoles (`python -m unittest` in `tests/`, Python 3.7+).

## The table format
```
{"play_from": RUN, "seats": {"1": [[RUN, "BUTTONS", FIELDS], ...], "2": [...]}, "note": "...", "game": "..."}
```
- RUN: the lockstep run, as the helper counts our seat's runs from the session's start.
- BUTTONS: names joined by `+` from B C A START UP DOWN LEFT RIGHT L Z Y X R. FIELDS: runs held, 1 to 255.
- `play_from`: the run at which play begins. The loader refuses a table whose START does not end 45 runs before it,
  a press before run 30, rows that overlap, and A+B+C+START anywhere (the leave is `ctl menu`, never a press).

## How a table is run through the helper
`hwdrive.py --plan PLAN.json --page http://ADDR:7926 --sock .../sbhelper_ctl.sock --out results.jsonl --tables tables`
on each side, with a plan like
`{"peer": "OTHER NAME", "first_host": true, "passes": 1, "games": [{"id": "MATCH ID", "table": "bomberman",
"play_s": 400, "guest_leaves": false}]}` (`first_host` false on the other side). The host's driver creates the room,
picks the game and starts it; each driver sends its own seat's rows with `ctl pad BUTTONS FIELDS` when its helper's
run count is within 8 of the row's run (it asks 4 times a second), so a press lands within about 8 runs of its row,
not on it. A rig that steps frames can apply each row exactly at its run instead; the table is the same.
By hand: `sbhelper.py ctl pad START 4`, `sbhelper.py ctl status`, `sbhelper.py ctl menu`.

## What was tried (emulator pair; no timing figures: the PC was overloaded)
The disc was Saturn Bomberman with match id 20EB4DDD, an earlier build: NOT the rebuilt disc (3C247F6C in the rebuild
feed). Every run number below is that build's and has to be taken again on the rebuilt disc.
1. `probe.json` on Saturn Bomberman: four presses, two a seat, each landed within 6 runs of its row (the helper's
   answers). The pad digest of bundles 0-599 differed from the digest five sessions without presses share, and was
   equal on both helpers: the pads reached both consoles. The guest's `ctl menu` was taken as its player's leave.
2. `bomberman.json`, paced by hand, one run: 27 presses from the boot movie to a running 5-bomber battle (2 players,
   3 computer players, Normal stage, default rules). Seat 2 picked its own character with its own pad. START was
   pressed twice, on the movie and on the title. Read from the emulated RAM at about run 19250, on both sides:
   0x060C17DC = 2, the scene pointer 0x060C0FE8 = 0x0602F75C, the word at 0x060C0630 = 0x01AB and equal to the low
   word of 0x06006144. Not done: compact timing, presses inside the battle, a second run from a fresh start.
3. Death Tank Zwei: not started. The rig's existing script for it presses Start in play, so it cannot be reused.

## What "in play" must mean
A match or stage is running, with both seats' pads applied by the game. A title screen, a menu, a character select or
a demo does not count, and neither does elapsed time. Start may be pressed in menus to get there; never once play
has begun. Tables stay out of save and option screens.

## What we need back, per game
1. The table that reaches play on the rebuilt disc (this format), with presses for both seats inside play.
2. `play_from`: the run at which play starts.
3. The per-run checks of that run as a reference, with the seed, the delay and the host save it was made with.
4. A screenshot in play, and the play signal that was read (address and value).
5. Whether the table depends on a movie's length, the drive, the clock, the save or the region.
