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
| Leaving | The RESET button is switched off (read) and its press probably read by the game itself (guess). That or an open tray tells the partner; two minutes without a press from either side ends the game (read) | RESET is caught, a goodbye goes out ten times, then the game hangs up (read) |

**Rally's full screen (read).** Each console calculates both cars in full, from the same pair of messages. Only the view differs: the view and display routines exist once per player, and each console leaves out the other player's. The choice hangs on one mark, "I am player 2". Nothing about positions is sent. Whether the other player's camera is still worked out somewhere is not settled.

The handbook recommends exactly this for split-screen games. It also warns that the two consoles then need different times to draw, so the game must never count pictures. It recommends a check word in every message, which neither game appears to use.

## Decathlete next to our Winter Heat patch

**Carries over**
- The place for the step: both games use the same Sega library with the same wait for the next picture (read).
- The random numbers: same routine, with its state at the same address (read).
- Everything shared by our patches: rooms, delay, checks, leaving, the shared save.
- The online mode's steps run through only a few loops (read).

**Has to be found again**
- Whose turn it is. Sega's version does not use it: the player who is alone on the track waits as long as in a head-to-head event (read). With our Winter Heat rule that delay goes away.
- What the game does once per picture instead of once per step. That was most of the work in Winter Heat; here it is two counters.
- The save, the space for our code and waits for the drive. The normal game takes two players (read).

**What Sega really had to change**, and how much work that leaves us: [see below](#decathlete-online-against-the-normal-disc).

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

## Decathlete online against the normal disc

Compared on 2026-12-25: Decathlete for SegaNet (Japan, V1.100) against DecAthlete (USA, MK-81115, V1.000), routine by routine. Of the 1,091 routines in the USA main program, 873 are identical. Read only, nothing run. Each of the ten event files `P*.DAT` is a program of its own, not data; an earlier version of this page missed that.

Language and region: the texts and file names are the same but for the save's name; the online disc adds pictures for its own screens (`X*.DAT`). Test displays (processor load, polygon counts) were taken out. Many small differences come from building the program again and mean nothing.

### What Sega changed for online play (read)

| What | Normal game | Online |
| --- | --- | --- |
| Work done once per picture | The picture interrupt adds to two counters | Both are added in the main loop, once per step |
| Random numbers | The library's generator, which also runs on at every picture wait | A generator of the game's own, started from the shared value. The same places in the game draw from it, in the main program and in six events |
| Memory the game asks for | Handed out with whatever was in it | Cleared first |
| Pads | Read after the wait for the picture | Read before it, sent, then used |
| Waits | One picture | The same wait, plus one exchange. Five events (long jump, shot put, high jump, pole vault, javelin) got two such waits each before the picture comes on |
| Pause | START stops the event | Off |
| A+B+C+START, back to the title | On | Off |
| RESET button | On | Switched off for the session |
| Save | Read and written | Its own save name. Nothing is written in a session, and the question "is this a new record?" always answers no |

No play rule was found that differs between the two consoles. The events ask which console this is only to mark the own player.

### What Sega left alone (read)

- The rest of the picture interrupt: background map, two colour tables and the queue of sound commands. None of it feeds the game.
- The wait for the picture itself, and one picture per step in the code.
- Loads. No load exchanges messages; the other console simply waits at the next step.
- The order of the events and the scoring.
- There are no movies, only music tracks and voices.

### What they locked

- Pause, the button reset and the RESET button: one console would stop alone (reason is a guess, the code shows none).
- The title and the main menu: the session goes straight to the ten events. Two screens before them were replaced by new ones for two consoles.
- Players: two, as in the normal game.

### The same places on the USA disc

Main program `00EXEC.EXE` loads at 0x06004000, an event program at 0x06056000.

| Place | Address |
| --- | --- |
| Main loop; its wait for the picture | 0x0602DAA4; call at 0x0602DAAE |
| Wait for the picture (library), the place for our step | 0x060104BE |
| Double wait used by fades | 0x0603B2A8 |
| Game's picture interrupt; where it is registered | 0x0603B25C; 0x0602D530 |
| Counter that has to follow the steps | 0x0605024C (+1), read in the main program and all ten events |
| Second counter | 0x06050258 (+109), no reader found |
| Counter already in the main loop | 0x06050250 |
| Sound queue, colour tables, map (can stay) | 0x0603A28A, 0x0603780A, 0x06039914 |
| Random numbers; their state | 0x060105B4; 0x060FFF3C |
| Memory routine to clear in | 0x0602DBB6 |
| Pad reading; held and pressed buttons | 0x0602D10E; 0x0604C5A0, 0x0604C598 (two players, 2 bytes each) |
| Pause | 0x0602D75C |
| Button reset | 0x0602D694 |
| Mode; step within it (mode 1, step 9 = the event) | 0x0604C9FC; 0x0604C9FE |
| Step lists | 0x0603E0CC, 0x0603E084, 0x0603E114 |
| Save's name; check for a record | 0x0603BA90; 0x0602259C |
| Long runs of zeros, not proven free | 0x060059CC (1,604 B), 0x0603FEC8 (1,384 B), 0x0600FEE7 (1,301 B), 0x060429A4 (1,240 B) |

### How much work is our own patch?

**Clearly less than Winter Heat was (estimate).** One counter to move instead of the pad history, sound, colours and frame work; no multitap; the random numbers and the step sit in the same library. Pause needs nothing special from us: it has its own loop, but that loop uses the same wait, so both consoles would pause together (guess).

Still to do: whose turn it is in the field events (Sega gives no help there), clearing memory, the shared save, dates in the records, space for our code, and the long test of all ten events. Whether the second processor and the drive hold a surprise has not been read.
