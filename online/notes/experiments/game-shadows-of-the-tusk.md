# Game: Shadows of the Tusk

**Question:** Can two consoles play the card battles over our own networking, and can a watcher take over in the middle of one?

**Verdict:** Works on the emulator: a duel from a room and back, with players swapped in play.

**Setup:** The patch on `claude/shadows-of-the-tusk`, made from Shadows of the Tusk (Japan) V1.001. Two or three consoles with scripted presses, either compared step by step, or in a real room with their own helpers.

**Read this first:** The game's own online mode sends whole moves, which leaves a watcher with nothing to take over. Its normal menu has a two-player duel, Duel > Versus, so we play that with both pads and send no moves. Versus wants two players in the save, and only pad 1 can make them; the host's save goes to every console, so that is once. **Never done:** a real Saturn, a line slower than 15 ms, a duel to a leader's death, the story past its first duel.

## Runs, newest first

### 2026-12-30: Does it play it at full speed, with a whole picture over the adapter?

- **Ran on:** Emulator, rooms of two, the emulated adapter and the emulated NetLink with the same script; `claude/wifi-adapter` at b02c059f, a build for this test only from an image with a changed boot area, deleted since
- **Result:** Two plays over the adapter, 533 and 568 fields for 500 steps (NetLink 534 and 550), at most 14 bytes queued, no late scroll, delay 4 (NetLink 9 to 11), 0 desyncs, both back in the room. **Barely played:** both stayed in player 1's first turn, in menus and commands. Over the NetLink console 1 didn't leave once: the one-second press of the four buttons fell into the load after the duel; a second press wasn't tried. Stacks over the NetLink in play: main processor not below 06001D00, second processor down to 06000FF8
- **Verdict:** works as far as it was played (emulator)
- **Raw data:** `~/sblab/fix`: a-*, n-*, st-*, `report2/numbers.txt`

### 2026-12-26: Does a new player have every character, and does a duel stay in step?

- **Ran on:** Emulator, two consoles compared step by step, no save on either. No modem line model
- **Result:** 40 characters at 99 of 99 in the editor, the story from its prologue, an Ante duel (one console). Two new players and a Versus duel, 8,700 steps, no difference
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/unlocks/tusk`: summary.txt; `claude/unlocks` 5f144d28, match id 1FBA7B8E

### 2026-12-25: Three consoles in a room: does everyone stay in step when the watcher and a player trade places in a duel?

- **Ran on:** Emulator, three consoles with their own helpers, modelled 14400 line at 15 ms, Adaptive
- **Result:** 7,000 steps. The watcher took player 2's place and gave it back, then player 1's. 0 desyncs, every console's record of the pads equal. All three left with A+B+C+Start and were on their room screens after 9 to 14 s. A second room on the final disc, with the host's save shared: the same. In the very first room the swaps worked too, but nobody could leave: as in Worldwide Soccer 98, the menus and the duel make the call that watches for the buttons only with a call up. Fixed
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/tusk`: room1.log, room2.log, room2/report.json

### 2026-12-25: Is the rest of the game equal on both consoles?

- **Ran on:** Emulator, two consoles, one drive 300 ms slower a seek
- **Result:** With every step's memory compared: 9,000 steps of two new players and a duel, 20,000 of the story and its first duel, 9,000 of the character profiles, all equal. From a host's save with two players: both in the menu on both consoles, and a duel starts from them. With the host's own save written in play, one field of a menu list differs (a leftover from the stack); nothing else had followed from it 10,000 steps later. 24,000 steps of random presses, with a duel given up, a summoning and a duel against the computer, equal at every check. What broke it before: files coming in while the menus go on, SGL's random number moving once a picture during a load, and the story moving things in the vblank instead of its main loop (out of step at step 4,375)
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/tusk`: summary.txt, a1 to c1
