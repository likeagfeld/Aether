# Game: Sega Rally Championship Plus

**Question:** Does the NetLink Edition's race for two to four consoles, each with a full screen, run with our own networking instead of Sega's?

**Verdict:** Works on the emulator: whole races from a room and back, with players swapped in the middle of a race.

**Setup:** The patch on `claude/sega-rally-three` (for two only: `claude/sega-rally-cars`), made from the NetLink Edition (USA). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** **Never done:** a real Saturn, a line slower than 15 ms, the courses besides Desert, car settings, records.

## Runs, newest first

### 2027-01-02: Does the car follow an analog stick as it was moved?

- **Ran on:** Emulator, a room of two over the emulated NetLink (14400, 15 ms); the stick positions recorded in a race on a real 3D pad, played back in every picture
- **Result:** Yes. In the race the game's steering value is the stick's of 7 steps before, 0 of 1,150 steps differ, and each stick position gives one steering value. The game takes the kind of pad only when a screen or a race starts: a pad switched to analog during a race steers as a D-pad until the next one. The original game has the same rule
- **Still open:** why one of two real races felt worse. The only difference found is the delay, 10 steps against 8; not proven
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/fix/rs`: go.sh, stick.py, race.py, o-b, o-late

### 2026-12-27: Can a watcher go through the players' views with L and R, and does the sound follow?

- **Ran on:** Emulator, rooms of five and of four consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive; each console's sound written to a file
- **Result:** Four playing, 4,900 steps: R four times and L twice, each time the right car, the same picture as on that player's console. The watcher into seat 4 at step 4415 saw car 4, and who gave the seat up went through the cars. 0 desyncs, equal digests. Sound compared by spectra over 2 s after each change: 8 of 10 most like the console of the player shown, 2 undecided between a car standing and one hardly driving; no gap, the music ran on. Three playing, player 2's line cut: after the helper said he left, R and L went between cars 1 and 3 only
- **Verdict:** works (emulator). Nobody has listened to it, and no real Saturn
- **Raw data:** `~/sblab/rally-cars`: v1, v3, sound2.py (the recordings are deleted); `claude/watch-view`, match id 77759515; needs the helper of `claude/helper-watch-view` to pass who left

### 2026-12-26: Does a real room of four run, with a fifth who takes over a seat?

- **Ran on:** Emulator, a room of five consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Four drove the battle on the Desert until the time was up, then the menu and into a second race, 12,500 steps. The watcher took player 4's seat at step 3513 and had that car full screen; who left kept watching it. 0 desyncs, equal digests on all five, everyone back in the room in 9 to 14 s. With five emulators the Mac made about 23 steps a second instead of 30, so this says nothing about speed
- **Verdict:** works (emulator). Not tried: a real Saturn
- **Raw data:** `~/sblab/rally-cars`: r6 (r5 the same, stopped in the second lap); match id 6001E306

### 2026-12-26: Can three or four people race each other, and is the race for two still the same?

- **Ran on:** Emulator. Three or four consoles compared at every held step; rooms of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** Everyone picks a car and has it full screen; race, result and into a second race with three and with four: no difference. COMPUTER CARS and ARCADE with three: the same. With four the menu leaves that page out. The first processor is busy for 41 to 61 % of a step on average with four, 88 % at most (the emulated SH-2's own timer): 30 pictures a second. The race for two was compared with the build before and is the same. Rooms: three playing with computer cars, seats 2 and 3 trading places at steps 3014 and 4014; two playing and a watcher, swaps at 2406 and 3207. 0 desyncs, equal digests, all back in the room in 9 to 14 s. **A room "of three" before that was none:** a wrong entry held the new id to two seats, so the third only watched, and everything still looked fine. The room rig now stops when the session's seats are not the ones asked for
- **Verdict:** works (emulator). Not tried: a real Saturn
- **Raw data:** `~/sblab/rally-cars`: five3, five2; `claude/sega-rally-three`, match id 6001E306

### 2026-12-26: Can two play against the computer's cars, and the arcade race together?

- **Ran on:** Emulator. Two consoles compared at every held step; rooms of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** After SLOWER CAR BOOST the menu asks COMPUTER CARS: OFF, ON, ARCADE. ON: the arcade race's own cars, four to six at once, on all four courses: whole race, result and a second race, 14,500 steps, no difference. ARCADE: Desert, Forest, Mountain, and Lakeside after a 1st place, each player with a clock, one through is enough for both: all four courses to the result, 18,600 steps, no difference. The scripted driver is too slow, so seconds were added by hand there, alike on both. Rooms: ARCADE with both driving and the watcher in for player 2 and back (steps 2813 and 3618), also until the time was up; the race with computer cars, both standing. 0 desyncs, equal digests, all back in the room
- **Third player car:** its physics alone cost 1.25 ms a step on average, 2.1 at most, of 33.4 ms. Drawing it and hits with it were not measured
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally-cars`: summary.txt, roomA to roomC; `claude/sega-rally-cars`, next match id 9EE6F8F9; all runs in the patch's NOTES.md

### 2026-12-26: Are Lakeside and the Stratos open, and does a race with them stay in step?

- **Ran on:** Emulator, two consoles compared step by step, no save on either. No modem line model
- **Result:** Both are on the menus. Stratos against Delta on Lakeside, the whole race to the result, 12,000 steps, no difference in what the race counts. A first run stopped at step 5,544 on the digits of the lap gap, which each console draws for its own car; the comparison now leaves them out
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/unlocks/rally`: summary.txt (r5), r5.png; `claude/unlocks` 9f085d33, next match id 19DA08F9

### 2026-12-25: Is our Rally quicker or slower to respond than the retail disc over a call?

- **Ran on:** Emulator, two consoles, each with its own modem line to its own bridge, no internet delay between them. The retail NetLink Edition calling directly; ours in a room, Adaptive. Same presses, same line model. Counted from the frame a button is held to the frame the car's own input shows it, from one minute into the race
- **Result:** Line 14400 at 15 ms one way: retail 15.5 to 16 frames (41 presses, one more short run the same), ours 12 (11 to 13, 43 presses). The other console shows it at the same time, to within a frame or so. Nobody stood still, both 30 steps a second. Line 14400 at 60 ms with 1% of the frames sent again: ours 26 to 27, at worst 34 (49 presses), with 4 pauses of under 0.1 s on one console. Retail got no race there in 2 tries: once its menus froze twice for 20 s or more, once it lost the call at the course select
- **Verdict:** works; ours is about 4 frames quicker on the ordinary line. One full run per disc and line, and the Mac dipped to about 55 frames a second for some seconds while each game started
- **Raw data:** `~/sblab/rally-delay-2026-12-25` (watch logs); scripts in `~/sblab/newgame/callrig`

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places mid-race?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 12,002 steps through a race, its result and a second race. The watcher took player 2's place, gave it back, took player 1's, gave it back. 0 desyncs, every console's record of the pads equal. Each time the console showed its new car full screen within 4 s; the one who left kept watching the same car. All three left with A+B+C+Start and were on their room screens after 9 to 14 s. The final disc once more for 2,608 steps with one swap: the same
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: room1 to room3

### 2026-12-25: Is the race equal on both consoles at every step?

- **Ran on:** Emulator, two consoles, one drive 400 or 200 ms slower a seek, player 2 on a 3D pad with analog steering and pedals
- **Result:** Title, demo, menus, a whole race, result, second race, 12,002 steps: both cars equal at every step. Pause, restart and exit by either player: equal, 4,302 steps. Before the fix the title's demo ran 8 steps apart, because it waits for each console's own drive. A rematch in the disc's own online menus split the two consoles, so the race now ends in the normal game's result and menus
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: summary.txt, b1 to d1

### 2026-12-25: One race through the normal menus, each player's own full screen

- **Ran on:** Emulator, two consoles, digital pads, no line delay modelled beyond 5 fields each way
- **Result:** 2 Player Battle, both players choose their car, course, laps and options as in the normal game; then one 3 lap desert race until the time ran out, 11,002 steps. Each console showed its own car full screen and saw the other one. The lap times on both consoles agreed, and both came to the result screen with its rematch question. Memory was compared at the first race step only: both cars equal, apart from the mark for the console's own car and its view. Two earlier attempts stopped at boot, because of our own test disc and pad reading
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/rally`: summary.txt, a1 to a4
