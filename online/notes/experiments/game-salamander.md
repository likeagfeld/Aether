# Game: Salamander Deluxe Pack Plus

**Question:** Can two people play Salamander, Life Force and Salamander 2 together online?

**Verdict:** Works on the emulator: all three games from the disc's own menu, and a room of three with a player swapped in play in each.

**Setup:** The patch on `claude/salamander`, made from Salamander Deluxe Pack Plus (Japan), the Redump image. Two or three consoles with scripted play, either compared step by step, or in a real room with their own helpers.

**Read this first:** X+Y+Z+Start goes from a game to its title and from there to the disc's menu, as A+B+C+Start does at home. In the long runs the rig held the lives. **Never done:** a real Saturn, Life Force's last stage, a lost call during a load, a 3D pad in analog mode, a full memory.

## Runs, newest first

### 2027-01-02: Does it hold over the adapter with a busier processor?

- **Ran on:** Emulator, rooms of two on the release discs of 590b5a64, the emulated adapter and the emulated NetLink (14400, 15 ms) with the same script; each link once more with extra load, about 2.2 ms of the first processor a picture on average. Pictures looked at, alike over both links
- **Result:** All three games: 500 fields for 500 steps over both; with load 500 to 501 over the adapter. Delay 3 (NetLink 9 to 10). No late frame change. Second stack: 724 bytes free at the least. The first adapter play missed the third game, the script stood in Life Force; repeated. 0 desyncs, equal digests, everybody back in the room
- **Verdict:** works (emulator)
- **Raw data:** logs deleted after this entry; the scripts are in `~/sblab/fix`: run12.sh, plays12b.sh, sum.py, change.py

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** All three games at 500 to 501 fields for 500 steps, as over the NetLink; at most 7 bytes queued, no late scroll, delay 3 to 5 (NetLink 9). Main stack about 1 MB above the module. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-30: Does the main processor's stack reach the adapter's module?

- **Ran on:** Emulator, room of two over the emulated NetLink, a log of all writes to 06000CC0-06001D00; `claude/wifi-adapter` at b02c059f
- **Result:** No, not in this play (two players, all three games, 10,800 steps): the main stack never came below 06001D00, the module ends at 06001C00. Second processor down to 06000F94; the module starts at 06001010. How far above 06001D00 the main stack stops wasn't measured. 0 desyncs, both back in the room
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: st-*

### 2026-12-30: Does the fix for the full send ring cure the picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at a31fa5ba
- **Result:** All three games: no late scroll in play, at most 7 bytes queued, 500 fields for 500 steps as over the NetLink (Salamander 2 had 758 to 797), delay 3 (NetLink 9), every held press arrives
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, `report/numbers.txt`

### 2026-12-29: How full is the hook's send ring over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, a room of two; `claude/wifi-adapter` at 79948b34
- **Result:** The send ring is full (over 46 bytes queued at V-BLANK-IN) in 35 to 75 % of the fields of Salamander and Lifeforce, and every late scroll is in such a field. Salamander 2 has it in two of three fields and no late scroll: it writes the scroll before our step, and gets slower instead (1.5 to 1.6 fields a step)
- **Verdict:** answered (emulator)
- **Raw data:** `~/sblab/visits`: `out2/`, `cols-all.txt`

### 2026-12-29: Is the picture whole with the visit behind V-BLANK-OUT?

- **Ran on:** Emulator, rooms of two: the emulated adapter, and the emulated NetLink at 14400, 15 ms; `claude/wifi-adapter` at 79948b34. Pictures every 250 steps, looked at at full size
- **Result:** All three games with two players, each a short piece. The score line stands there twice in 3 of 43 pictures on each console, all in play in Salamander and Lifeforce. In play 1.2 to 1.7 fields a step, over the NetLink 1.0; 24 % of the exchanges cut off; of 240 held fields 177 to 225 arrive in play, over the NetLink all; delay up to 30. Back in the room from the running game
- **Verdict:** better, not cured, and slower than over the NetLink (emulator)
- **Raw data:** `~/sblab/adapter7`: ga-SBSALA, gn-SBSALA; `play4.py`, `count4.py`, `fold.py`, `gaps.py`

### 2026-12-29: Does it play over the WiFi adapter, and is the picture right?

- **Ran on:** Emulator, a room of two with the emulated adapter; `claude/wifi-adapter` at 74164543. The pictures were compared with a play over the emulated NetLink
- **Result:** Two players in Lifeforce's first stage at the end; Salamander stayed at its title, Salamander 2 wasn't reached. Broken picture: the score line is there twice and text sits too low, from step 1250 on. 0 desyncs, back in the room
- **Verdict:** the picture is broken over the adapter (emulator)
- **Raw data:** `~/sblab/adapter7/a-SBSALA`; `all.py` lays its pictures out

### 2026-12-26: Does the finished disc run in a room through all three games, with swaps in play and a lost call?

- **Ran on:** Emulator, rooms of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Salamander, Life Force and Salamander 2 one after the other, 8,380 steps: the watcher in for player 2 at step 2151 and out at 4679, in for player 1 at 4982 and out at 7665. 0 desyncs, equal digests, all back in the room in 9 to 15 s. Player 2's line cut in Salamander and in the film: back on its room screens after 13 and 15 s, the others played on. Two rooms before that were in step too, but never left Salamander: after a swap the rig's step count stands still for some seconds, and the script's next press was skipped
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/salamander`: r4, r2, r3; match id 97EB05B8

### 2026-12-26: Do two consoles stay in step through all three games?

- **Ran on:** Emulator, two consoles compared at every held step, one drive 300 or 600 ms slower, uneven lines. No modem line model
- **Result:** The way through all three games and back to the menu, 11,500 steps; Salamander 64,000 (six stages), Life Force 66,000 (five stages and into the sixth), Salamander 2 81,999 (the whole first round with its last boss): no difference left. Found on the way: both consoles stopped when the film played to its end, and the pad was dead during loads; both fixed
- **Verdict:** in step (emulator)
- **Raw data:** `~/sblab/salamander`: summary.txt; the patch's NOTES.md
