# Game: Batsugun

**Question:** Can two people play it together online?

**Verdict:** Works on the emulator: a whole game, and a room of three with a player swapped in play.

**Setup:** The patch on `claude/batsugun`, made from Batsugun (Japan), the Redump image. Two or three consoles with scripted play, compared step by step, or in a real room with their own helpers.

**Read this first:** The patch of 2026-12-13 hung on its first screen, on the online disc only. The best explanation, from reading and a small SH-2 simulator: the game copies its list of pictures 0x80 bytes too short, so the list's end never arrives and the picture chip runs on into what lay in its memory. The builder makes the copy long enough, and the online disc starts. It was not tried with only that change taken out. **Never done:** a real Saturn, later stages and the ending in play, other screen modes, arranged music, play without a session.

## Runs, newest first

### 2027-01-02: Does it hold over the adapter with a busier processor?

- **Ran on:** Emulator, rooms of two on the release discs of 590b5a64, the emulated adapter and the emulated NetLink (14400, 15 ms) with the same script; each link once more with extra load, about 2.2 ms of the first processor a picture on average. Pictures looked at, alike over both links
- **Result:** 500 fields for 500 steps over both; with load 519 over the adapter, 517 over the NetLink, a wait of 229 fields between stages in both. Delay 3 to 4 (NetLink 10). About 6,500 frame changes asked for, none late. Second stack: 460 bytes free at the least. 0 desyncs, equal digests, everybody back in the room
- **Verdict:** works (emulator). The emulator had one to three slow moments in the NetLink plays
- **Raw data:** logs deleted after this entry; the scripts are in `~/sblab/fix`: run12.sh, plays12b.sh, sum.py, change.py

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** Into stage 2: 516 fields for 500 steps, the clear of stage 1 with its wait in it, as over the NetLink; at most 14 bytes queued, no late scroll, delay 4 to 5 (NetLink 10). Main stack about 1 MB above the module. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-30: Does the main processor's stack reach the adapter's module?

- **Ran on:** Emulator, room of two over the emulated NetLink, a log of all writes to 06000CC0-06001D00; `claude/wifi-adapter` at b02c059f
- **Result:** No, not in this play (two players, into stage 2, 9,500 steps): the main stack never came below 06001D00, the module ends at 06001C00. Second processor not in the range; the module starts at 06001010. How far above 06001D00 the main stack stops wasn't measured. 0 desyncs, both back in the room
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: st-*

### 2026-12-30: Does the fix for the full send ring cure the picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at a31fa5ba
- **Result:** No late scroll in play, at most 14 bytes queued, 500 fields for 500 steps as over the NetLink, delay 5 (NetLink 9), into stage 2
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, `report/numbers.txt`

### 2026-12-29: How full is the hook's send ring over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, a room of two; `claude/wifi-adapter` at 79948b34
- **Result:** At most 14 bytes queued, the visit always 2 lines behind V-BLANK-OUT, none cut, no late scroll
- **Verdict:** answered (emulator)
- **Raw data:** `~/sblab/visits`: `out2/`, `cols-all.txt`

### 2026-12-29: Is the picture whole with the visit behind V-BLANK-OUT?

- **Ran on:** Emulator, rooms of two: the emulated adapter, and the emulated NetLink at 14400, 15 ms; `claude/wifi-adapter` at 79948b34. Pictures every 250 steps, looked at at full size
- **Result:** Two players through stage 1 and to stage 2's boss, lives held at 3 (0x060B139C, 0x060B139E). Every picture whole, 1.0 fields a step, no exchange cut off, delay 5, over the NetLink 9. Back in the room from the running game
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/adapter7`: ga-SBBATS, gn-SBBATS; `play4.py`, `count4.py`, `fold.py`, `gaps.py`

### 2026-12-29: Does it play over the WiFi adapter, and is the picture right?

- **Ran on:** Emulator, a room of two with the emulated adapter; `claude/wifi-adapter` at 74164543. The pictures were compared with a play over the emulated NetLink
- **Result:** Two players in the first stage. Broken picture: HIGH is there twice and the bar at the bottom is gone, in most pictures from step 2500 on. 0 desyncs, back in the room
- **Verdict:** the picture is broken over the adapter (emulator)
- **Raw data:** `~/sblab/adapter7/a-SBBATS`; `all.py` lays its pictures out

### 2026-12-27: Does the finished disc run in a room, with a swap in play and a lost call?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 3,800 steps into stage 1. The watcher in for player 2 at step 2310 and out at 3111. 0 desyncs, equal digests. Player 2's line cut at 3811: on the room screens by itself within 10 s, back in the room after 45, because the first redial rings for 30 s. The others back in the room by A+B+C+Start in 9 to 14 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/batsugun/r1`; match id 05BBECC6

### 2026-12-27: Do two consoles stay in step through a game?

- **Ran on:** Emulator, two consoles compared at every held step, one drive 300 ms slower. No modem line model
- **Result:** 11,005 steps: stage 1 with its boss, continue run out, game over, a second game. SPECIAL VER. from the option menu, 3,605 steps. No difference
- **Verdict:** in step (emulator)
- **Raw data:** `~/sblab/batsugun`: summary.txt; the patch's NOTES.md
