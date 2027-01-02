# Game: X-Men vs. Street Fighter

**Question:** Can two people play it together online, with the 4 MB RAM cartridge beside the modem?

**Verdict:** Works on the emulator: versus and arcade, a room of three with a player swapped in a fight, a cut line; and between a MiSTer with modem and cartridge in its test core and an emulated console. Over the emulated WiFi adapter too.

**Setup:** The patch on `claude/xmvsf`, made from X-Men vs. Street Fighter (Japan) (3M), the Redump image. Two or three consoles with a script that follows the game's state, compared step by step, or in a real room with their own helpers.

**Read this first:** The first game that needs a cartridge. The room program says so in its HELLO, the helper keeps a console without it out of the seats. **Never done:** a real Saturn, the arcade's last opponent and ending, a save read again in the next session.

## Runs, newest first

### 2027-01-02: Does it play over the WiFi adapter with the cartridge in the slot?

- **Ran on:** Emulator, rooms of two over the emulated adapter, the 4 MB cartridge in the slot, Adaptive; a disc for both ways online from `claude/xmvsf`
- **Result:** 3,607 and 3,617 steps of versus, 0 desyncs, equal digests, 59.9 pictures a second, delay 8 falling to 3, both back in the room after 6 and 14 s. One picture all black, on both consoles at the same step, not again in about 300
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/xmvsf`: o-ad1, o-ad2, o-ad4, aroom.sh

### 2027-01-02: Does a console without the cartridge stay out?

- **Ran on:** Emulator, a room of two, line 14400 and 15 ms, one console without the cartridge; `claude/xmvsf` at 2cef07fb, with `claude/ram-cartridge` joined
- **Result:** The start is refused ("Not enough players with the game for it"). The host's screen: "ROOM2 needs the 4 MB cartridge", the other one's: "You need the 4 MB cartridge"
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/xmvsf`: o-n, photo.sh

### 2027-01-02: Does it play in a real room, with a seat traded and a line cut?

- **Ran on:** Emulator, rooms of two and three, modem and cartridge at once, modelled 14400 line at 15 ms, Adaptive
- **Result:** Two consoles: 4,504 steps of versus, both back in the room after 14 and 11 s. Three: 5,202 steps, the watcher in for player 2 at step 2411, back in the room after 9 to 14 s, delay 11 to 12. Player 2's line cut in a fight: back in the room by itself after 14 s, the others played on. 0 desyncs, equal digests each time
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/xmvsf`: o-a, o-b, o-c, r1.py, r2.py

### 2027-01-02: Do a MiSTer and an emulated console play it together?

- **Ran on:** The MiSTer session's test core with modem and 4 MB cartridge, and an emulated console, a private test network
- **Result:** About 4 minutes of versus, a match to the K.O. and the next one begun: 0 desyncs in 3,594 checks, 58 to 60 pictures a second in the fights, delay 6 to 8. A+B+C+Start took the MiSTer back to its room in 28 s. 744 waits before the first fight, with the disc on which the select screen stood still for every load
- **Verdict:** works (MiSTer and emulator)
- **Source:** R11's private notes

### 2027-01-02: Do two consoles stay in step, also with a slower drive and a second player who joins?

- **Ran on:** Emulator, two consoles compared at held steps (the arcade program's memory), one drive 400 to 600 ms slower
- **Result:** 24,005 steps of versus, two matches to the end and a third begun; 9,005 steps of arcade, the second player joining at step 2,600; 9,912 steps of arcade alone: no difference. 250 pictures for 250 steps in the fights
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/xmvsf`: sv.py, e1.sum, t-e3, t-e8

### 2027-01-02: What is the grid of digits that flickers over the picture in some fights?

- **Ran on:** Emulator, one arcade run with a picture at every fourth step, and the retail game with one at every third field
- **Result:** A flash shows a plane that only the demo movie's end blanks, and a session leaves the movie out. 21 of 2,603 pictures had it, the retail game none of 8,666; with the plane blanked by the hook none of 1,652
- **Verdict:** fixed
- **Raw data:** `~/sblab/xmvsf`: grid.py, t-e4, t-e8, o-ra, o-rv
