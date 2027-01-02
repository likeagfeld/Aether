# Game: Duke Nukem 3D

**Question:** Can DukeMatch and two-player co-op be played over our own networking, without the disc's web page and mouse?

**Verdict:** Works on the emulator: co-op from a room and back, with players swapped in play; DukeMatch on two consoles.

**Setup:** The patch on `claude/duke-nukem-3d`, made from Duke Nukem 3D (USA). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** The retail game has a two-player mode only for its own online call, and starts it from a web page that wants a Saturn mouse. A session starts right in that mode's menu, with a pad. Each console sends once a picture what the game itself sent: the pad, the object it aims at and how long its last picture took, so both move at the speed of the slower one. **Never done:** a real Saturn, a line slower than 15 ms, a level played to its real exit.

## Runs, newest first

### 2027-01-02: Do sky and walls come apart while a step waits?

- **Ran on:** Emulator, one console, DukeMatch with random presses, 3,000 steps, in play 201 waits of 547 pictures in all, against the same presses without waits. Every picture was said to take the same time in both, or the two plays would differ by themselves
- **Result:** No. All 705 changes of the sky's position came with a new picture, with and without waits. 3 pictures of 6,374 do not occur in the play without waits; two of them are changes of most of the screen, and why was not looked at
- **Verdict:** works as it is (emulator)
- **Raw data:** `~/sblab/late2`: duke-0, duke-w, `duke.py`; about the test: [backdrop and figures apart](backdrop-apart.md)

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places in play?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 5,500 steps of co-op. The watcher took player 2's place and gave it back, then player 1's; the view went with the seat. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 9 to 14 s. In two rooms before, everything else worked but nobody could leave: the patch looked for the four buttons in the wrong half of a 32-bit pad, and the test for it took the game for one with 16-bit pads. Both fixed
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/duke`: room1.log to room3.log, room3/report.json

### 2026-12-25: Is the game equal on both consoles?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek
- **Result:** Players and objects compared at every step, random presses. 14,000 steps of co-op, with deaths, restarts, quitting, "play again?" and new games among them; 5,000 of DukeMatch; a level's end, the totals and the next level in both modes (the end set off by hand): everything that counts equal. What differs is only for the eye: the picture an object was last drawn with, the angle a flat object faces, a mark on the player a console shows
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/duke`: summary.txt, a3 to c2
