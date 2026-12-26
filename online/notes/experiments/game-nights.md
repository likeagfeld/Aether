# Game: NiGHTS into Dreams

**Question:** Can two people play NiGHTS against Reala online, each with a full screen?

**Verdict:** Works on the emulator: whole matches, the 3D pad's stick, a room of three with a player swapped in play.

**Setup:** The patch on `claude/nights`, made from NiGHTS into Dreams (USA, with 3D Control Pad). Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** The retail game has this match on a split screen only, and only after Reala was met. Both consoles calculate everything, each draws its own player's half over the whole screen. **Never done:** a real Saturn, seat 1 given up in play, most one-player dreams, the credits.

## Runs, newest first

### 2026-12-26: Does a match run in a room, with a player swapped in play?

- **Ran on:** Emulator, a room of three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** From the menus into 2P VS and to NIGHTS WIN, 5,000 steps at about 60 a second. The watcher took Reala's place at step 2008 and gave it back at 3221. Equal digests on all three, 0 desyncs; everybody saw the player of the seat they held; all back in the room by A+B+C+Start in 10 to 15 s. The build before it did the same (swaps at 2013 and 3212)
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/nights/room2` (report.json), r2.png; `claude/nights` b624b47d, match id 1A85B79A

### 2026-12-26: Do two consoles stay in step through whole matches?

- **Ran on:** Emulator, two consoles compared step by step. No modem line model
- **Result:** Title, new diary, 2P VS, a match to its result, CONTINUE and into a second match with pauses: 7,305 steps, no difference in objects, players, pads and times. With a 3D pad's stick for player 1: 1,305 steps, no difference. With one drive 300 ms slower: the whole match 4,505 steps, Spring Valley 2,399, Twin Seeds 3,203, no difference. Before the fix the match started apart that way: the game moves its objects in the vblank while a course loads. One-player Spring Valley from the title on, 2,400 steps, no difference. An early build split at step 3,501: one console waited a picture longer for its own screen, and the wait counted as a step; fixed
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/nights`: summary.txt (v3, an, cd, a1)
