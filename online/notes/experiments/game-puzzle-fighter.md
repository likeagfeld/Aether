# Game: Super Puzzle Fighter II Turbo

**Question:** Can two people play each other online?

**Verdict:** Works on the emulator: a whole match, and a room of three with a player swapped in play.

**Setup:** The patch on `claude/puzzle-fighter`, made from Super Puzzle Fighter II Turbo (USA), the Redump image. Two or three consoles with scripted random play, either compared step by step, or in a real room with their own helpers.

**Read this first:** Both players share the picture, as at home. **Never done:** a real Saturn, seat 1 given up in play, two people in ARCADE, a save read again in the next session.

## Runs, newest first

### 2027-01-02: Does it hold over the adapter with a busier processor?

- **Ran on:** Emulator, rooms of two on the release discs of 590b5a64, the emulated adapter and the emulated NetLink (14400, 15 ms) with the same script; each link once more with extra load, about 2.2 ms of the first processor a picture on average. Pictures looked at, alike over both links
- **Result:** 533 fields for 500 steps over both; with load 533 over the adapter, 534 over the NetLink. Delay 4 (NetLink 9 to 10), with load 3 (NetLink 9). No late frame change. Main stack: 26,908 bytes free at the least, second 796. 0 desyncs, equal digests, everybody back in the room
- **Verdict:** works (emulator)
- **Raw data:** logs deleted after this entry; the scripts are in `~/sblab/fix`: run12.sh, plays12b.sh, sum.py, change.py

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** A match for two at 534 fields for 500 steps (NetLink 532); at most 14 bytes queued, no late scroll, delay 4 to 5 (NetLink 10). Main stack 27,052 bytes above the module's end. The held presses weren't measured: the log read an old address. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-30: Does the main processor's stack reach the adapter's module?

- **Ran on:** Emulator, room of two over the emulated NetLink, a log of all writes to 06000CC0-06001D00; `claude/wifi-adapter` at b02c059f
- **Result:** No, not in this play (one round for two, 5,000 steps): the main stack never came below 06001D00, the module ends at 06001BA8. Second processor down to 06000FDC; the module starts at 06001010. How far above 06001D00 the main stack stops wasn't measured. 0 desyncs, both back in the room
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: st-*

### 2026-12-29: How full is the hook's send ring over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, a room of two; `claude/wifi-adapter` at 79948b34
- **Result:** In a match for two at most 14 bytes are queued, no late scroll, no exchange cut. The first try never left the menus; the pictures showed it
- **Verdict:** answered (emulator)
- **Raw data:** `~/sblab/visits`: `out2/`, `cols-all.txt`

### 2026-12-29: Does it play over the WiFi adapter, and is the picture right?

- **Ran on:** Emulator, a room of two with the emulated adapter; `claude/wifi-adapter` at 74164543. The pictures were compared with a play over the emulated NetLink
- **Result:** Two players in VERSUS, the first round not finished. The picture is the same as over the NetLink. 0 desyncs, back in the room
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/adapter7/a-SBPUZZ`; `all.py` lays its pictures out

### 2026-12-26: Does a console whose line is cut in play come back to the room by itself?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Player 2's line cut in a VERSUS match at step 3903: back on its room screens after 15 s, no button pressed. The other two played on, 0 desyncs
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/lost-call/SBPUZZ`; `claude/puzzle-fighter`, match id 4E1F8A33

### 2026-12-26: Does a match run in a room, with a player swapped in play?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Title, VERSUS, player select and into a match, 6,000 steps. The watcher took player 2's place at step 3905 and gave it back at 4709. Equal digests on all three, 0 desyncs, all back in the room in 9 to 15 s. The first room showed a real fault: the presses never arrived and nobody could leave. The hook took a port with a pad straight in it for an empty one; the step-by-step rig puts its own pads in and can't see that
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/spf/room1` (report.json), r.png; `claude/puzzle-fighter`, match id FFC65DFB

### 2026-12-26: Do two consoles stay in step through a whole match?

- **Ran on:** Emulator, two consoles compared step by step, one drive 300 ms slower, one console sent nothing in 5 % of the fields. No modem line model
- **Result:** 32,000 steps: a match over three rounds, back to the title, demos and rankings, the program's memory equal at all 30,600 steps compared. Before the fixes a slower drive split them where a scene waits for its music, and with every step late the screen stayed black. Once, at step 14,438, one value differed for a moment: a local variable the game never set, which nobody reads; left out since. SAVE DATA in the BACKUP menu works
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/spf`: summary.txt (a5 to a7, sv), s7.png
