# Game: Virtua Racing

**Question:** Can two people race each other online, each with a full screen?

**Verdict:** Works on the emulator: whole races and a room of three with a player swapped in play. One stop in the options menu is not explained.

**Setup:** The patch on `claude/virtua-racing` made from Virtua Racing (USA). Two consoles with scripted presses, compared step by step.

**Read this first:** **Open:** in the first of 15 rooms one console stood still for good in OPTIONS when the marker had just moved to RECORDS, and A+B+C+Start did nothing. It did not come back. **Never done:** a real Saturn, courses other than Amazon Falls for two, Grand Prix, seat 1 given up in play.

## Runs, newest first

### 2027-01-02: Does it hold over the adapter with a busier processor?

- **Ran on:** Emulator, rooms of two on the release discs of 590b5a64, the emulated adapter and the emulated NetLink (14400, 15 ms) with the same script; each link once more with extra load, about 2.2 ms of the first processor a picture on average. Pictures looked at, alike over both links
- **Result:** Race: 1,334 to 1,336 fields for 500 steps over the adapter, 1,310 to 1,314 over the NetLink; with load 1,355 and 1,318 to 1,323. Menus, loads left out, about 22 % slower over the adapter. Delay 2 (NetLink 4 to 6), with load 3. No late frame change. Second stack: 656 bytes free at the least. The first adapter play with load is void: the load also slowed the adapter's own code, visits were cut and the delay went to 30; repeated with that code left out. 0 desyncs, equal digests, everybody back in the room
- **Verdict:** works (emulator). Over the NetLink the emulator made only 48 to 52 pictures a second in the race, twice: the counts are in the Saturn's pictures, real time was not tested there
- **Raw data:** logs deleted after this entry; the scripts are in `~/sblab/fix`: run12.sh, plays12b.sh, sum.py, change.py

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** The race runs as fast as over the NetLink (1,317 fields for 500 steps, 1,313); at most 30 bytes queued. **MODE SELECT and OPTIONS run slower:** 115 fields for 100 steps, 88 to 101 over the NetLink. 406 late register copies outside the race (NetLink 27 and 28), all but 2 with the same value. Main stack about 1 MB above the module. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-30: Does the fix for the full send ring cure the picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at a31fa5ba
- **Result:** NetLink only, for the late register copies: 31 and 29, all outside the race; over the adapter it was 407 and 408
- **Verdict:** the visits cause most of them (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, `report/numbers.txt`

### 2026-12-29: How full is the hook's send ring over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, a room of two; `claude/wifi-adapter` at 79948b34
- **Result:** At most 30 bytes queued in the race, no late scroll there; some 190 late register copies at screen changes in the menus
- **Verdict:** answered (emulator)
- **Raw data:** `~/sblab/visits`: `out2/`, `cols-all.txt`

### 2026-12-29: With the WiFi adapter's fix, does every press arrive, in the menu and in a race?

- **Ran on:** Emulator, rooms of two with their own helpers: the emulated adapter, and the emulated NetLink at 14400, 15 ms; `claude/wifi-adapter` at d5776287
- **Result:** B held for 240 fields on each console: 240 of 240 in MODE SELECT (three plays) and in the race, as over the NetLink; before the fix 128 and 181. 0 bad of 75,268 exchanges on both consoles in the play with the whole race. In the race 24.2 steps a second, over the NetLink 23.2. 0 desyncs, back in the room from OPTIONS and from a race. The computer drove both cars
- **Verdict:** works (emulator). Not tried: a real adapter, a real Saturn
- **Raw data:** `~/sblab/adapter7`: `final.py`, `fcount.py`, `rate.py`; the plays fa-SBVRACE, fa-SBVRACE-watch, fa-SBVRACE-options, fn-SBVRACE. The discs are deleted

### 2026-12-26: Does a console whose line is cut in play come back to the room by itself?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Player 2's line cut in a race for two at step 3600, and in another room in OPTIONS at RECORDS: back on its room screens after 15 s, no button pressed. The other two played on, 0 desyncs
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/lost-call/SBVRACE`; `claude/virtua-racing`, match id 54511DA7

### 2026-12-26: Does the finished disc run in a room, with a player swapped in play? And what stopped the first one?

- **Ran on:** Emulator, rooms of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Both driving on Amazon Falls, 6,600 steps: the watcher took player 2's car at step 4609 and gave it back at 5409, each console showed the car and place of its seat, equal digests, 0 desyncs, all back in the room in 9 to 14 s. **The first room stopped:** the host's console stood still at step 2107 in OPTIONS, about 40 steps after UP had moved the marker to RECORDS. Looked for in 14 more rooms (three with 80 such moves each) and on two compared consoles (about 60 moves, and 27,000 steps of random presses): no other stop. Cause unknown
- **Verdict:** works (emulator), with one stop not explained
- **Raw data:** `~/sblab/vr`: room1 (report.json), r.png, hunt.sh; `claude/virtua-racing`, match id 5C86C883

### 2026-12-26: Do two consoles stay in step through a race for two?

- **Ran on:** Emulator, two consoles. No modem line model
- **Result:** Two whole races with results, names and ranking, one drive 300 ms slower, 19,000 steps: 0 desyncs by the hook's own check. Without the delay, 10,800 steps: players, cars, times and records equal at every step. After the start the game's own driver steered both cars
- **Verdict:** in step (emulator); not a finished disc
- **Raw data:** `~/sblab/vr`: summary.txt; the patch's NOTES.md
