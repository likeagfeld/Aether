# How Sega's own online versions work: Decathlete and Sega Rally

Read on 2026-12-25 in the programs of Decathlete for SegaNet (Japan) and Sega Rally Championship Plus (Japan), and in the maker's handbook for the network code both discs carry. Nothing was run for this page. **Read** = seen in the program. **Guess** = not proven. Only ideas come from here; none of that code goes into our patches.

Not read: Sega Rally's NetLink Edition (USA), because the disc image couldn't be reached. An earlier look found the same four bytes per message there as in Rally Plus.

## The answers

| | Decathlete | Sega Rally Plus |
| --- | --- | --- |
| Players | 2 | 2 |
| What is sent | 4 bytes: the pad and a running count (read) | 4 bytes: steering, buttons and both triggers, so the 3D pad works fully (read) |
| How often | Once per game step. The only rate setting found is 60 a second; events not measured | Once per game step in the race; steps per second not settled |
| How long an input is held | Measured once when the call starts, half the round trip plus a little, then the same for the whole session and for both players (read) | The same |
| Who decides | The network code, not the game | The same |
| Message late or damaged | It is sent again and the game stands still until it is there. No input is skipped or made up (read) | The same |
| Line lost | Up to four redials, then an error screen and out (read) | Redials the same; the game itself sets up no error handling (read) |
| Random numbers | One shared start value, fetched once at the start (read) | No shared start value is fetched (read). Probably nothing in a two-car race needs one (guess) |
| Loads | Waits and fades keep exchanging messages (read) | Meeting points: both send "ready" until both are, then each sends its own car and settings and both store both (read) |
| Check that both games agree | **None.** The count is sent but never compared (read) | None found |
| Leaving | A reset or an open tray tells the partner; two minutes without a press from either side ends the game (read) | RESET is caught, a goodbye goes out ten times, then the game hangs up (read) |

**Rally's full screen (read).** Each console calculates both cars in full, from the same pair of messages. Only the view differs: the view and display routines exist once per player, and each console leaves out the other player's. The choice hangs on one mark, "I am player 2". Nothing about positions is sent. Whether the other player's camera is still worked out somewhere is not settled.

The handbook recommends exactly this for split-screen games. It also warns that the two consoles then need different times to draw, so the game must never count pictures. It recommends a check word in every message, which neither game appears to use.

## Decathlete next to our Winter Heat patch

**Carries over**
- The place for the step: both games use the same Sega library with the same wait for the next picture (read).
- The random numbers: same routine, with its state at the same address (read).
- Everything shared by our patches: rooms, delay, checks, leaving, the shared save.
- Probably easier than Winter Heat: no separate event programs were found on the disc, and the online mode's steps run through only four loops (read).

**Has to be found again**
- Whose turn it is. Sega's version does not use it: the player who is alone on the track waits as long as in a head-to-head event (read). With our Winter Heat rule that delay goes away.
- What the game does once per picture instead of once per step. That was most of the work in Winter Heat.
- The save, the space for our code, waits for the drive, and how many players the normal game takes.

About 35 places in the program ask "is this online?", nearly all in menus and options. They show what Sega locked, not what we have to lock.

**Estimate (guess):** the frame of the Winter Heat patch carries over, the addresses do not. The turn rule and the work done per picture are the real job.

## Sega Rally next to Burning Rangers and Touge King

- **Burning Rangers:** the same idea. In ours each console works out both cameras, because that game's play depends on the camera, and shows its own. Rally skips the other view, which is cheaper. That is only safe where nothing in the game reads the camera.
- **Touge King:** it also shows each player their own view, but how was never read, so there is nothing to compare yet.
- **For our own Rally patch:** start from two-player mode, calculate both cars, draw one. Whether the normal disc can draw one full screen in that mode has to be looked at first.

## Worth taking

| Idea | From | Why | Basis |
| --- | --- | --- | --- |
| Say goodbye when RESET is pressed | Rally | Our partner notices a reset after about 22 seconds; there it is at once | Read. That it fits all our games is a guess |
| Calculate everything, draw only your own view | Rally | Full screen for split-screen games | Read |
| Apply each player's own button layout before sending | Rally | With the host's save shared, guests may be playing with the host's layout | Read. Which of our games it helps is a guess |
| Send steering and triggers as values | Rally | Racing games need the 3D pad | Read |

Not worth taking: ending the game after two minutes without a press, and meeting points at loads. In a step-by-step game a console that is still loading already holds the others.

## Where ours is already better

- More than two players, and players can change seats. (read)
- The delay follows the line during play. Theirs stays at the value from the start, and the game slows down in a bad spell. (read; the slowdown measured earlier on the emulator with two other games using the same network code)
- Ours still works on long lines. Theirs didn't open a session from about 90 ms one way. (same earlier measurement)
- A check notices when two consoles differ. (read)
- The player whose turn it is has no added delay in Winter Heat. (read)
- One shared save, so records and unlocked things agree. (read)

How the delay itself compares in these two games has not been measured.
