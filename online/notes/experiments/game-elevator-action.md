# Game: Elevator Action Returns

**Question:** Can two people play it together online?

**Verdict:** Works on the emulator: a game for two, the start of all six missions, and a room of three with a player swapped in play.

**Setup:** The patch on `claude/elevator-action`, made from Elevator Action^2 - Returns (Japan), the Redump image. Two or three consoles with scripted play, compared step by step, or in a real room with their own helpers.

**Read this first:** The first Elevator Action is on the disc too, for one player: player 1 plays it, the others watch. **Never done:** a real Saturn, a mission played through (the rig ended them), bosses, the ending, name entry, mission 6's read in the middle of play.

## Runs, newest first

### 2027-01-02: Does it hold over the adapter with a busier processor?

- **Ran on:** Emulator, rooms of two on the release discs of 590b5a64, the emulated adapter and the emulated NetLink (14400, 15 ms) with the same script; each link once more with extra load, about 2.2 ms of the first processor a picture on average. Pictures looked at, alike over both links
- **Result:** 503 fields for 500 steps over both; with load 504 over both. Delay 6 to 7 (NetLink 9), with load 7 to 8. Main stack: 2,180 bytes free at the least, 2,108 with load. With load one late scroll on one console over the adapter, the send ring at 48 bytes for a moment; none without. 0 desyncs, equal digests, everybody back in the room
- **Verdict:** works (emulator)
- **Raw data:** logs deleted after this entry; the scripts are in `~/sblab/fix`: run12.sh, plays12b.sh, sum.py, change.py

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** Missions 1 and 2: 503 fields for 500 steps, as over the NetLink; at most 14 bytes queued, 1 late scroll on one console; opening and title without a late one, delay 12 there (NetLink 10), 7 to 8 in play (10). Main stack at its lowest 2,176 bytes above the module's end. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-30: Does the fix for the full send ring cure the picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at a31fa5ba
- **Result:** In play 500 to 502 fields for 500 steps, late scrolls in 3 of 5 plays (1, 22 and 1 on a console). The opening and the title still break: a pass ends 3 lines before the picture there, so no status read makes a visit and the ring fills. In play a visit takes 8 bytes out and a step puts 7 in, so one late pass is hard to make up for. The dark floor's edge is right in 224 pictures. The H-BLANK line table was uniform while floors were dark, so it isn't what darkens mission 1, as an earlier entry says
- **Verdict:** better, the title is still broken (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, `report/numbers.txt`

### 2026-12-29: How full is the hook's send ring over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, a room of two; `claude/wifi-adapter` at 79948b34
- **Result:** A pass ends at line 49 (median) over the NetLink, 1 of 1,500 after line 160, no late scroll. The visits in the picture shut out the H-BLANK interrupt it counts lines with for its dark floors: the dark part is displaced (first adapter play, steps 5750 and 6000)
- **Verdict:** answered (emulator)
- **Raw data:** `~/sblab/visits`: `out2/`, `cols-all.txt`

### 2026-12-29: Why is the scroll still written late over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, rooms of two; `claude/wifi-adapter` at 79948b34
- **Result:** The game keeps V-BLANK-OUT shut in the SCU's mask, so the visit behind it hardly ever begins (2 in 1,536 fields). 42 % of the fields have two visits from the hook's wait, and the scroll is written behind them at line 107; the others have none and are on time
- **Verdict:** the row's setting can't work in this game (emulator)
- **Raw data:** `~/sblab/visits`: va-SB*, vn-SB*, `late.py`; sent as `out/`

### 2026-12-29: Is the picture whole with the visit behind V-BLANK-OUT?

- **Ran on:** Emulator, rooms of two: the emulated adapter, and the emulated NetLink at 14400, 15 ms; `claude/wifi-adapter` at 79948b34. Pictures every 250 steps, looked at at full size
- **Result:** Two players in mission 1, no pause. Console 1 has the picture broken in 8 of 26, console 2 in none. 1.03 fields a step, no exchange cut off, every press arrives, but the delay goes to 30 steps, over the NetLink 10: a visit in four fields of ten only. Back in the room from the running game
- **Verdict:** not cured on one console, and a long delay (emulator)
- **Raw data:** `~/sblab/adapter7`: ga-SBELEV, gn-SBELEV; `play4.py`, `count4.py`, `fold.py`, `gaps.py`

### 2026-12-29: Does it play over the WiFi adapter, and is the picture right?

- **Ran on:** Emulator, a room of two with the emulated adapter; `claude/wifi-adapter` at 74164543. The pictures were compared with a play over the emulated NetLink
- **Result:** Two players in mission 1, about a third of the pictures in PAUSE. Broken picture: the score line is there twice and CREDIT is gone, in nearly every picture from step 1250 on; some figures in stripes. 0 desyncs, back in the room
- **Verdict:** the picture is broken over the adapter (emulator)
- **Raw data:** `~/sblab/adapter7/a-SBELEV`; `all.py` lays its pictures out

### 2026-12-27: Does the finished disc run in a room, with a swap in play and a lost call?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 4,100 steps into mission 1. The watcher in for player 2 at step 2600 and out at 3401. Player 2's line cut at 4102: back in the room by itself after 15 s. 0 desyncs, equal digests, the others back in the room in 9 to 14 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/elevator/r1`; match id D1FF0866

### 2026-12-27: Do two consoles stay in step?

- **Ran on:** Emulator, two consoles compared at every held step, one drive 300 ms slower. No modem line model
- **Result:** 16,005 steps: a game for two, game over, a second game with player 2 joining in play. 16,005 steps: the start and some play of all six missions. 6,605 steps of the first Elevator Action. No difference. Found on the way: part of the hook lay where mission 3's map is loaded, and one console stopped there; moved
- **Verdict:** in step (emulator)
- **Raw data:** `~/sblab/elevator`: summary.txt; the patch's NOTES.md
