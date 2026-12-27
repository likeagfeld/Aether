# Several players on one Saturn: the plan

2026-12-27. A plan only: nothing is built or tried, and building waits for the user's yes. Read from `claude/helper-next` (68c21573). **(R)** = read in the code or the notes, **(C)** = calculated from that, **(G)** = a guess that needs a test.

For the games with one shared picture: Saturn Bomberman first, then Winter Heat, Three Dirty Dwarves, Guardian Heroes, Death Tank Zwei, Fire Pro Wrestling S, Keriotosse, Blast Chamber. Not for games that show each player an own view. Multitaps are assumed. In Bomberman any split of the ten works: 1 + 5, 4 + 4, or ten on one Saturn with a watcher elsewhere.

## Decisions

1. **One Saturn stays one connection.** It sends one message with all its pads. It has one delay, one check, one line that can drop. Only the pads inside the message become several.
2. **Who plays is fixed when the game starts.** A pad pulled out stands still until something is plugged in at the same place again. A pad added during a game does nothing until the next one.
3. **In the room, a member says how many players it brings** and holds that many seats. Extra players have no name of their own: "RUDGER 2", "RUDGER 3".
4. **The room counts Saturns, not players.** Ten people on one Saturn take one of the 16 places.
5. **A Saturn that leaves or drops takes all its players with it,** all on the same step.
6. **New discs and new helpers only.** Each game gets a new match id. A room with extra players needs the new helper on every member; otherwise the start is refused with a line that says why.
7. **Bomberman first and alone,** up to real Saturns. The other seven follow only after that.

## 1. On the disc (`lsnet.h`)

**Today (R):** one pad per Saturn (`S.local`). A message up is the pad plus 5 bytes. It goes when the pad changed, and every 5th step anyway. It is written in one go, so it has to fit the modem chip's 16 bytes. The messages down already carry every player's pad and don't change.

**The new message up:**

| | Contents | Size |
| --- | --- | --- |
| 1-byte pads (Bomberman) | always all pads of this Saturn | 5 + pads: 15 bytes with ten |
| 2-byte pads (the others) | one byte that says which pads changed, then only those | 6 + 2 per changed pad: 16 bytes with five |

- It gets its own first byte, so an old helper skips it instead of misreading it (R: unknown first bytes are skipped).
- If six 2-byte pads change in the same step, the sixth goes one step later. That can only happen in Guardian Heroes, Fire Pro and Death Tank with six or more on one Saturn.
- **Worst case, ten pads that change at every step (C):** 900 bytes a second of the 1,440 that a 14,400 line carries. The message takes 10.4 ms instead of 4.2 ms, so these players' buttons arrive about 6 ms later; at 28,800 about 3 ms. Whether a real modem holds this pace evenly is **(G)**, and the first thing to measure.
- With one player on a Saturn, nothing gets slower: it keeps today's message.

**Reading the taps.** The games' own libraries already read them (R), so each hook takes more records from a table it already has. Players are numbered by socket: port 1 first, then port 2. The number of players comes from the room: the helper's START message tells the disc how many pads to send, and has room for that (R): the upper half of its seats byte, as pads minus one, so today's START stays the same for one player. Bit 7 of the pad width byte beside it stays free for the adapter's mark. The disc then takes its first plugged-in pads; one that is missing stands still.

**The online screens have to learn taps first.** Their reader (`online/sb/smpcpad.c`) accepts a pad only when it is directly in the port (R); with a tap in port 1 nobody can press anything there. It also reads only the first 32 bytes of the answer. Ten pads and two empty sockets need 34 (C), so it must ask for the rest as well. Aether's own menu takes SGL's first pad, which should work through a tap (G).

## 2. The helper

**Recommendation: one source with several pads.** Several sources per Saturn looks smaller, but it would send every message several times over the internet and could split one Saturn's pads over two steps. Today a port knows its source; it will know its source and the pad number there. The room message already has a field for that pad number, always 0 today (R).

- **Host decides:** the host takes all pads of one message for the same step.
- **Per player:** each helper decides for its own Saturn as now, with one wider entry. All players on that Saturn share one delay.
- **Checks, waiting, silence, "ready":** per Saturn, unchanged.
- **Dropped line:** as now, but all its ports stand still from the same step. Games that go back to the room when somebody drops still do.
- **Stretches** (Winter Heat, where the one who competes plays without delay): the helper names the pad as well as the Saturn. First version: only when one player competes, as today. Later also when everybody who competes sits at the same Saturn.
- **Leaving:** A+B+C+Start restarts the whole Saturn, so all its players leave; at the host's Saturn the game ends for everybody (R). Recommendation: only the Saturn's first player can do it, or anyone if that pad is unplugged. **The user decides.**
- **At least two Saturns:** a game starts only with two different helpers in it (R). So ten on one Saturn needs one watcher. Alone, the normal disc does the same.

## 3. Rooms

The menu already lets a member hold several seats, at most 4 (R: `OM_PER_SATURN_MAX`). That becomes 10. `players_per_saturn` in the feed gives the most for each game and is 1 everywhere until its disc is done.

- **Adding or taking away a player:** the room program offers the number of pads it sees plugged in, and the member can change it, between games only in the first version. It gets the next free seats; if there are too few, it is told how many are free.
- **Seats:** every seat keeps its member and pad number. The pad number is never worked out from the order, or players would change places when one leaves.
- **Swaps:** one player swaps one seat. Moving a whole Saturn to watching is one action. During a game, the first version only moves whole Saturns.
- **Watchers:** a Saturn with at least one seat is a player. Extra people without a seat don't exist for the room.
- **Requests and the wait line:** one per Saturn. When its turn comes it gets as many free seats as it brings players, and the others wait. There are no votes in the helper today (R), so nothing changes there.
- **Ready:** one per Saturn.
- **Names:** at most 12 letters. The number goes where the connection label stands, so long names still fit. Own names for extra players would mean typing them with a pad before every game: not now.
- **Room size:** 16 counts Saturns. WarCraft II's 12 isn't touched, because it has a view per player.
- **On screen:** one line per member with all its seats ("P1 P4 P5"), not a line per player. The menu and the room program both need this. The room program has 7.7 KB free, the menu's pop-up part only 652 bytes (R).

## 4. Per game

| Game | Players, retail taps | Most on one Saturn | What the hook needs | Free for our code (R) | Work |
| --- | --- | --- | --- | --- | --- |
| Saturn Bomberman | 10, two six-player taps | 10 | all 12 sockets are read already, it uses the first | 296 bytes in one part, more beside the hook | small |
| Three Dirty Dwarves | 3 | 3 | its reader fills three pads already; players 2 and 3 seem to belong to port 2 (G) | 8,172 | small |
| Keriotosse | 4 | 4 | the first valid pad becomes all valid ones | 10,888 | small |
| Fire Pro Wrestling S | 6, one tap | 6 | same | 1,196 | small |
| Death Tank Zwei | 7, six on port 1 and one on port 2 | 7 | port 2 is read as well | 1,428 | small |
| Winter Heat | 4, one tap | 4 | all four, each field, and the stretches | 396 | medium |
| Guardian Heroes | 6, one tap | 6 | six pads kept between steps | 332, but **40 for data** | medium: needs room |
| Blast Chamber | 4, one tap | 4 | four records | **12** | hard: something else has to shrink first |

Online, all eight games are already told that the taps are there and get their pads from us (R), so the games' own player code doesn't change. Each game still needs a check that nothing else in it reads a real pad behind the tap. The 3D pad in analog mode is told apart per pad, not per Saturn.

## 5. Farkus's adapter

- It sits in controller port 2 (R). One six-player tap in port 1 leaves **at most 6 players** on that Saturn: Bomberman 6, Death Tank 6, all others their full number.
- His C helper needs the same changes: the new message, the port that knows a pad number, the wider entry, the count in the room.
- **Memory (C):** the largest part is the pads kept back for about 320 steps. One Saturn with ten 1-byte pads needs about 3.2 KB, the same as ten Saturns with one pad today. If it holds a full Bomberman room now, it holds this.
- **From his side (#15 8120898388, 2026-12-27):**
  - A tap in port 1 next to the adapter should work by Sega's SMPC manual. Not tried yet: the emulator first, then a real Saturn.
  - **Message up:** the longest visit measured carries 12 bytes in about 4 ms. Six Bomberman pads (11 bytes) fit; ten (15 bytes) need a longer visit or two. Ten can't happen there, because the adapter takes port 2 and leaves one tap (C). The games with 2-byte pads can: up to 16 bytes when five pads change in one step (C).
  - **Memory, calculated by them:** the largest block for one game is 53,376 bytes. A Per player host with ten Saturns in Bomberman uses 47,424, so about 5,900 are left. Wider entries have to come out of that.
  - **Room in the hooks:** extra pads and the adapter's code want the same free bytes, worst in Guardian Heroes and Blast Chamber. Two builds of a hook, one per link, would leave the modem build's room to the extra pads. In the adapter build both still have to fit.

## 6. Order of work

Each step can be tried alone.

1. **Online screens read taps.** Useful by itself: today a tap locks the player out. Real Saturn: one and two taps, a pad in any socket, a 3D pad.
2. **Helper and rooms with a number of players,** tests only. No disc uses it yet.
3. **Menu and room program show and change it.** Tried with 12-letter names and long titles.
4. **Bomberman's disc.** Emulator first: 1 + 5, 4 + 4, 10 + a watcher; one swap; a Saturn that drops with four players.
5. **Bomberman on real Saturns:** ten pads on two taps, everybody pressing, on the NetLink modem and on the Japanese modem at 14,400; a pad and a whole tap pulled out and put back.
6. **Three Dirty Dwarves, Keriotosse, Fire Pro, Death Tank,** one at a time.
7. **Winter Heat, Guardian Heroes, Blast Chamber.**
8. **The adapter,** by Farkus's side, any time after step 4.

**Old with new:** an old disc on a new helper works as today, with one player. A new disc on an old helper isn't offered, because the match id is unknown there. An old helper in a room with extra players: the start is refused, with the line "needs the newest Aether".

## Open questions

**For the user**
1. May every player on a Saturn leave with A+B+C+Start, or only the first? Recommended: only the first.
2. Is "RUDGER 2" good enough as a name for the second player?
3. Is it fine that players are added only between games at first?

**For Farkus's side**
1. Which taps do they have for the test, and how many pads? (Passed on to Farkus.)
2. Does a six-player tap in port 1 work next to the adapter in port 2? They try it with the disc work.
