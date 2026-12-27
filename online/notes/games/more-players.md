# More than two players in the racing games

**Street Racer Extra has eight** (`claude/street-racer`): the retail game has them already, on a split screen. See [its page](../experiments/game-street-racer.md).

**Question (the user, 2026-12-26):** can real people take the runners and cars the computer drives now? Read from the three programs, with two short tries of Sonic R and one arcade race of Sega Rally on the emulator. **Sonic R is built since: up to five people, `claude/sonic-r-five`; see its section.** **Sega Rally too: up to four, `claude/sega-rally-three`.** Daytona is not.

| Game | Realistic | Hardest part | Next to its two-player version |
| --- | --- | --- | --- |
| **Sonic R** | **2 to 5**, the computer keeps the places nobody takes | the character choice, the end and the results for more than one player | about the same again; the core already ran in a try |
| **Sega Rally Plus** | **2 to 4** (built), 3 with computer cars | a third complete car: 51 routines name the second car by its address | fast enough: the first processor at 88 % of a step at most with four |
| **Daytona USA C.C.E.** | 2 now, 3 or 4 at best | real physics, laps and pads exist for two cars; all others are puppets on a line | four times or more; not advised |

## Sonic R: built (2026-12-26)

Up to five people in the Grand Prix, on the emulator only. What it took, for the next game of this kind:
- **Steering:** the computer's two routines are replaced by one that asks whose runner it is: the seat's pad, or the computer's way.
- **Each console calculates one camera, its own.** So the camera, the floor search it makes, and the sounds differ between consoles and must not feed anything that counts.
- **Random numbers:** the dust behind the player's runner draws from the same table as the computer's runners. It has to be made for every person on every console, or the race splits.
- **The computer's values were prepared for its own runners only**, not for runner 1. Without them he stood at a wall once the computer had him.
- **A player who leaves sends an idle pad, not an "absent" one** (only a seat empty from the start is absent). Anything that waits for one certain player waits for good. Here: 17 seconds of racing without a press make a runner the computer's until the next press; the character screen goes on after 15.
- **The race's end, results and records knew player 1 only.** Each console puts its own runner's times in his place for the picture; the records are written with the real ones first.
- **Code room** is used up: five seats and all this fill the hook, and 2,284 bytes behind the program are used as well (free on all five courses).

What follows was written before.

1. **Steering.** The game keeps a list of five runners (0x0603C280). In the Grand Prix the first gets the pad routine 0x0602D5B8 (runner, buttons), the four others get 0x06033798 (where to run) and 0x06035274 (how fast), one after the other in 0x0601F838. The pad routine takes any runner.
2. **Physics.** After that all five go through the same movement, 0x060310D4: ground, slopes, water, loops. The computer's runners are not on rails.
3. **How many.** All five, all the time, with collisions between every pair.
4. **Tied to one or two players:**
   - The camera and the display belong to a pointer (0x0600BCF0, 0x0600BCE8), so to any runner. 22 routines read them.
   - Laps, times, rings and places are in each runner's own record. The coins and balloons have two counters only (0x0600BD5C, 0x0600BD60).
   - The race ends when player 1 has finished (0x060181A0), or in a race for two either one. It needs "everybody, or a time after the first".
   - The character screen has one cursor, two in the mode for two. The results name player 1.
   - The save (characters, courses) is the host's already.
5. **One view with all five in it:** that is what the Grand Prix draws, 30 pictures a second (emulator).

**Tried (emulator, two consoles, Grand Prix):**
- Runner 2 (Tails) given the pad routine with console 2's buttons, four literals and about 60 bytes of code. No buttons: he stood at the line for 700 steps. With buttons: he ran, turned and stopped by them, among the computer's runners. No difference between the consoles at 550 checks.
- Console 2's camera pointer set to Tails: console 1 showed Sonic, console 2 Tails, each on a full screen, all five in the race, still equal at 500 checks.

**What is left to do:** seats 2 to 5 in the room and the hook (`LS_SEATS`; Saturn Bomberman and Death Tank Zwei have more already), free seats run by the computer, everybody picks a character (one after the other with player 1's cursor would do), the end of the race, a results screen that names all, balloons for more than two or left out. The pads are 10 bytes a step at 30 steps a second, less than Saturn Bomberman sends.

**How a race ends, and the next one (read, and one Grand Prix seen on the emulator with the laps set by hand, 2026-12-26):**
- Every runner's laps, lap times and place are counted for all five (0x060299B8, 0x0602A310). After the third lap a runner's place is fixed in the order of arrival and a count of those who are through goes up (0x0600BD6C). He is not taken out of the race.
- The race is over when player 1 is through, **or when four of the five are** (0x060181A0). So only the first condition has to change.
- Then 8 seconds of all five at the finish: the five faces in order with 1st to 5th, and one's own place in big letters. Both follow a runner pointer, so each console can show its own player's.
- Then a page for one player: place, three lap times, records, REPLAY, RETRY, EXIT, worked by player 1's pad. RETRY is the same race again, EXIT leads to the menus. Its place and times are read from runner 1's record.
- **There is no points table.** Each Grand Prix race stands alone.
- After five coins on a course the game puts a duel against a hidden runner in between (0x06022C94), and after a win on the fifth course the credits (0x0602C9F4). Both know player 1 only.
- The character screen of the Grand Prix has one cursor and returns one runner (0x0600B1A0); the four others are filled in from a table (0x06038890) and can be set.

## Sega Rally Championship Plus: built for up to four (2026-12-26)

How it was done is in the patch's NOTES.md ("Three and four people", `more.h`). What was read before:

1. **Steering.** A car is a block of memory with the address of its own step routine at +0 and of its drawing at +4. The player's step (0x0600BBF8) reads four input bytes in the block (+0x114), which our patch fills already. An opponent's step (0x0600FCC8) reads none: it follows a stored line and speed.
2. **Physics.** Different. The player's goes through engine, gears, tyres and ground; an opponent moves along its line and only gets pushed off it for a moment by a hit.
3. **How many.** The display counts 15, but they don't exist together: in the arcade race six opponents were in memory at once (emulator, "15/15" on the screen). There is space for eight, 0x400 bytes each from 0x060B0600. The race hands them out along the course as the player catches up.
4. **Tied to two:** a complete car is 0x600 bytes (0x060B0000 and 0x060B0600). 113 routines name one of the two by address, 51 the second: hits between them, the gap, places, laps, sound, the start, who is drawn, the results.
5. **One view with everyone:** the arcade race draws the own car and the near opponents at 30 pictures a second. Several cars with complete physics have never run together: not measured.

**The way, if it is wanted:** the physics works on whatever block it is given, and in a race for two the opponents' space (0x060B0C00 to 0x060B25FF) looks free: room for four more complete cars. So own loops for 3 to 5 cars, the "other car" replaced by "each other car" in 51 routines, and a new display and result. First a try that only runs a third car's physics and measures the time. **Built since (2026-12-26, `claude/sega-rally-cars`):** two players against the computer's cars, and the arcade race for two. A third complete car's physics costs 1.25 ms a step on average, 2.1 at most, of 33.4 ms (emulator); the first processor is at most 74 % busy with six computer cars.

## Daytona USA C.C.E.: hardly

1. **Steering.** Two separate things. The player's cars take the pad records (0x060081BC, two of them). The computer's cars have no input at all.
2. **Physics.** Complete for the two player cars only (0x06052290, 0x1D8 bytes each). The others are 256-byte records in a list (0x060529EC, count 0x060529F0) that follow the course's stored line, in finer steps near a player and coarser ones far away (0x0603DFCC, state at +0x98).
3. **How many.** All are there, near or far. Against the computer: 39 on the first course (40 with yours), 19, 29, 19 and 19 on the others. With two consoles linked the game's own table allows 8, 13, 13, 8 and 8 (0x060501A4, bytes 28 and 29).
4. **Tied to two:** pads, car setup, laps, times, hits between the two (0x060394F0), pause, results, music choice. 28 routines step from one player's car to the other's.
5. **One view with everyone:** yes, the linked race our patch uses draws one car's view, and its table has room for the computer's cars. Whether they drive in our online race was not looked at.

**The way, if it is wanted:** let the game calculate player 2's place several times a step, each time with another person's car copied in. That avoids changing every routine, but multiplies the heaviest work, and the drawing needs those cars as computer cars. **Cheaper:** two players among 8 to 13 computer cars.

## Advice

Sonic R first: it is the only one where the game itself is built for five equal runners. Rally followed: a short try (a third car's physics, time measured) showed that it fits. Daytona: leave it at two, look into the computer's cars instead.
