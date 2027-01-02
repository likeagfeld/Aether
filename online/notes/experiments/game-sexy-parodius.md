# Game: Sexy Parodius

**Question:** Can two people play it together online?

**Verdict:** Works on the emulator: all stages and the ending, and a room of three with a player swapped in play.

**Setup:** The patch on `claude/sexy-parodius`, made from Sexy Parodius (Japan), the Redump image. Two or three consoles with scripted play, either compared step by step, or in a real room with their own helpers.

**Read this first:** Both ships share the picture, as at home. In the long runs the rig held the lives, called stage ends early and marked all missions done, so the bosses of stages 3 to 7 were not played. **Never done:** a real Saturn, seat 1 given up in play, a 3D pad in analog mode, a full memory.

## Runs, newest first

### 2027-01-02: Does it hold over the adapter with a busier processor?

- **Ran on:** Emulator, rooms of two on the release discs of 590b5a64, the emulated adapter and the emulated NetLink (14400, 15 ms) with the same script; each link once more with extra load, about 2.2 ms of the first processor a picture on average. Pictures looked at, alike over both links
- **Result:** 501 fields for 500 steps over both; with load 502 over the adapter, 501 over the NetLink. Delay 4 to 5 (NetLink 11), with load 8 (NetLink 10). No late frame change. Second stack: 736 bytes free at the least. 0 desyncs, equal digests, everybody back in the room
- **Verdict:** works (emulator)
- **Raw data:** logs deleted after this entry; the scripts are in `~/sblab/fix`: run12.sh, plays12b.sh, sum.py, change.py

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** First mission at 501 fields for 500 steps, as over the NetLink; at most 14 bytes queued though 185 and 178 visits were cut, no late scroll, delay 5 (NetLink 10). Main stack about 1 MB above the module. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-30: Does the main processor's stack reach the adapter's module?

- **Ran on:** Emulator, room of two over the emulated NetLink, a log of all writes to 06000CC0-06001D00; `claude/wifi-adapter` at b02c059f
- **Result:** No, not in this play (two players, first mission, 6,000 steps): the main stack never came below 06001D00, the module ends at 06001C00. Second processor down to 06000FA0; the module starts at 06001010. How far above 06001D00 the main stack stops wasn't measured. 0 desyncs, both back in the room
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: st-*

### 2026-12-30: Does the fix for the full send ring cure the picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at a31fa5ba
- **Result:** No late scroll, at most 14 bytes queued, 501 fields for 500 steps as over the NetLink, delay 5 to 7 (NetLink 9), every held press arrives
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, `report/numbers.txt`

### 2026-12-29: Why is the scroll still written late over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, rooms of two; `claude/wifi-adapter` at 79948b34
- **Result:** In a third of the fields of play the scroll is written at line 80 to 150. The visit behind V-BLANK-OUT begins 45 lines after that interrupt (median), 7 of 10 such visits are cut at the limit of 48 lines. A masked status read in V-blank began 45 visits, none before a late write. Over the NetLink no late write in 501 fields. The checks that differ begin at steps where we set the lives; without that after step 4350 none came
- **Verdict:** the visit begins too late behind the game's own V-BLANK-OUT routine (emulator)
- **Raw data:** `~/sblab/visits`: va-SB*, vn-SB*, `late.py`; sent as `out/`

### 2026-12-29: Is the picture whole with the visit behind V-BLANK-OUT?

- **Ran on:** Emulator, rooms of two: the emulated adapter, and the emulated NetLink at 14400, 15 ms; `claude/wifi-adapter` at 79948b34. Pictures every 250 steps, looked at at full size
- **Result:** Two players in stage 1. The picture is broken in 9 and 6 of 24. 1.36 fields a step, over the NetLink 1.0; 35 % of the exchanges cut off; of 240 held fields 215 to 234 arrive; delay 13 to 18. Two of 1,373 checks differed, the first at step 4400, where we also set the lives; cause not found. Back in the room from the running game
- **Verdict:** not cured, and slower than over the NetLink (emulator)
- **Raw data:** `~/sblab/adapter7`: ga-SBPARO, gn-SBPARO; `play4.py`, `count4.py`, `fold.py`, `gaps.py`

### 2026-12-29: Does it play over the WiFi adapter, and is the picture right?

- **Ran on:** Emulator, a room of two with the emulated adapter; `claude/wifi-adapter` at 74164543. The pictures were compared with a play over the emulated NetLink
- **Result:** One player alone in the special stage: the script took the wrong mode. Broken picture: the score line is there twice, the background is torn, in most pictures from step 750 on. 0 desyncs, back in the room
- **Verdict:** the picture is broken over the adapter (emulator)
- **Raw data:** `~/sblab/adapter7/a-SBPARO`; `all.py` lays its pictures out

### 2026-12-26: Does a console whose line is cut in play come back to the room by itself?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Player 2's line cut in stage 1 at step 3002: back on its room screens after 14 s, no button pressed. The other two played on, 0 desyncs
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/lost-call/SBPARO`; `claude/sexy-parodius`, match id 75161DBC

### 2026-12-26: Does it run in a room, with a player swapped in play?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Title, OPTION, 2 PLAYERS and into the first stage to CONTINUE, 6,500 steps. The watcher took player 2's ship at step 3600 and gave it back at 4610. Equal digests on all three, 0 desyncs, all back in the room in 9 to 15 s
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/shooter/room1` (report.json), r.png; `claude/sexy-parodius`, match id C75951A2

### 2026-12-26: Do two consoles stay in step through the whole game?

- **Ran on:** Emulator, two consoles compared at every held step, one drive 300 or 600 ms slower, 5 to 10 % of the fields empty on one. No modem line model
- **Result:** No difference in five runs: missions 1 and 2 with their bosses and into 3 (37,900 steps); game over and a second game (13,000); every stage for about 2,000 steps, the last mission, ending and name entry (30,000); the special stage with its boss (24,300); demo and ranking (9,000). Before the shared wait a file read in the background split them
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/shooter`: summary.txt; the patch's NOTES.md
