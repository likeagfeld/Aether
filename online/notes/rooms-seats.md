# ROOMS and ROOM_DO with caps 800000: a game's own seats, and who lacks it

Adds to *Rooms* in switchboard's `notes/design.md` (the room entry, the ROOM_DO ops, the caps list).

Caps 800000 room seats (client: it reads the two changes below; helper: it makes them). The helper says it in WELCOME
only to a client whose HELLO said it, and each HELLO decides again. Any other client gets the bytes it always did, and
nothing changes between helpers.

Room entry (ROOMS): the same bytes and length. `seats u8, taken u8` are then the seats the room's game uses and how
many of those have a player; a member seated past them, or watching, is only in `members`. Without the bit they are the
room's 12 places and everyone in one.

| The room | seats, taken |
|---|---|
| its game is known here | the game's, e.g. 4, 3 |
| no game picked (game 0) | 0, 0 |
| another host's, a game this helper does not know | 0, 0 |

Seats 0 is "no number": the client shows none, and does not take it for a full room (taken >= seats). The helper goes by
the match id, then the title, so a room of an older host's helper is answered too. A title that two discs with different
seats share counts only by its id.

ROOM_DO 6 (game) refused with error 23, because members lack it: `code u8 (23), arg u8 (0), n u8, n x idx u8`. Each idx
is a member who lacks the game, in the order they joined, numbered as in STATE and ROOM; at most 16. 0 is us, the host,
whom ROOM_DO 14 (remove) does not take.

- A member whose game list is still on its way is not among them. When only such members hold the pick up, n is 0.
- A member who is not counted for a pick (no online games, a card that did not answer) is not among them either: it does
  not hold the pick up.
- An idx may go to another player once its owner has left the lobby: look it up in the ROOM at hand before asking the host
  to remove it.

Error 23 to the other ops, every other refusal, and 23 to a client without the bit stay `code u8, arg u8`.
