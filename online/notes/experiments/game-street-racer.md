# Game: Street Racer Extra

**Question:** Can up to eight people race each other online, each with a full screen?

**Verdict:** Works on the emulator: whole races for two and for eight, and a room of three with seats traded in play.

**Setup:** The patch on `claude/street-racer`, made from Street Racer Extra (Japan). Two or three consoles with scripted presses, either compared step by step (seats 3 to 8 by the script alone), or in a real room with their own helpers.

**Read this first:** The retail game splits the screen in up to eight. The game keeps its number of views for the rules; only while the picture is made it is told there is one, the own player's. A race waits for every person's car, so after 20 seconds without a button the computer drives it until one is pressed; in menus an idle player's pad follows the first active one's after 30 seconds. **Never done:** a real Saturn, more than three consoles, a race driven by people to its end, loading a save, the podium and the ending.

## Runs, newest first

### 2026-12-31: One play over the adapter, beside the NetLink

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at 7b2f1fde
- **Result:** The race at 1,000 fields for 500 steps, as over the NetLink; V-BLANK-OUT late in 5 and 11 fields of the play; in the opening movie the ring was over 46 for 1 and 2 fields and one exchange was cut. Main stack about 1 MB above the module. 0 desyncs, everybody back in the room, pictures whole
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix`: a-*-11, n-*-11, `report4/`

### 2026-12-29: How full is the hook's send ring over the adapter?

- **Ran on:** Emulator with Farkus's log of every visit, a room of two; `claude/wifi-adapter` at 79948b34
- **Result:** At most 14 bytes queued in the race, no late scroll, none cut
- **Verdict:** answered (emulator)
- **Raw data:** `~/sblab/visits`: `out2/`, `cols-all.txt`

### 2026-12-29: With the WiFi adapter's longer visit, are exchanges still cut off, and does it cost pictures?

- **Ran on:** Emulator, rooms of two with their own helpers: the emulated adapter, and the emulated NetLink at 14400, 15 ms; `claude/wifi-adapter` at d5776287
- **Result:** None cut off in the menus and in the race; 10 and 11 while the opening movie played. Before: 2,780 and 2,152 in one play. In the race 30 steps a second with both, in the menus 60. B held arrives in 239 of 240 fields with both. 0 desyncs, back in the room
- **Verdict:** works (emulator). Not tried: a real adapter, a real Saturn
- **Raw data:** `~/sblab/adapter7`: `final.py`, `fcount.py`, `rate.py`; the plays fa-SBSTREET, fn-SBSTREET. The discs are deleted

### 2026-12-26: Does a race run in a room of three, with seats traded in play?

- **Ran on:** Emulator, three consoles with their own helpers, all playing, modelled 14400 line at 15 ms, Adaptive
- **Result:** Championship with five of the computer's cars, 5,000 steps, 30 steps a second in the race. Seats 2 and 3 traded places at step 2800 and back at 3602, and each console showed the car of its seat. Equal digests, 0 desyncs, all back in the room in 9 to 14 s. A first room stayed in the menus (script) and does not count
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/street/room1` (report.json), r.png; `claude/street-racer`, match id ACC84B4C

### 2026-12-26: Do two consoles stay in step through whole races for two and for eight?

- **Ran on:** Emulator, two consoles compared at every step, one drive 300 ms slower, one console losing 40 % of its fields. No modem line model
- **Result:** Championship for two and for eight, a whole race of one lap, points, tables and into the second race: 7,000 steps each, no difference. Rumble to its end, Head to Head, Practice with playback, the file manager's save, options: no difference. The laps were set to one by the rig, and the computer drove the cars to the finish. What the own view's drawing leaves behind is not compared
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/street`: summary.txt; the patch's NOTES.md
