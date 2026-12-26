# Rooms: connection tags and the ping limit

**Question:** Does a room show how each player is connected, and does the host's ping limit keep a too distant player out of the seats?

**Verdict:** Works in the emulator with the menu; not tried on a real Saturn, nor on a disc.

**Setup:** One emulated Saturn with the menu as the host, a scripted player through a second helper.

## Runs, newest first

### 2026-12-26: The tags again, after they stopped using the menu's text slots

- **Ran on:** Emulator, menu and helper of claude/room-labels 113f21f3 (menu before a 1 px shift of the seat labels)
- **Result:** Tags right in the lobby, a room for two, a room for ten and the player card. Before the change a room with ten tagged players lost P10 and the headings of its lists; found and proven by the drawing test, with two players in the emulator it doesn't show
- **Verdict:** works; ten players only in the drawing test
- **Raw data:** \~/sblab/room-labels/label-out
- **Source:** R11's own run

### 2026-12-26: A limit of 200 ms against a player at 255 ms

- **Ran on:** The same setup, claude/room-labels before 8d254f32
- **Result:** The player was put in WATCHING, and the host read "TWELVELETTER: 255 ms, the limit is 200"
- **Verdict:** works
- **Raw data:** \~/sblab/room-labels/limit-out
- **Source:** R11's own run
