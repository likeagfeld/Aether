# rooms (notes/design.md, Rooms): the host's helper holds the room and sends it to every linked peer
ROOM_S = 2.0
LEAVE_AGAIN_S = 1.0         # a host that still lists us after we left hears so again this often at most
ROOM_LOST_S = 10.0          # a room not heard of this long: its host is gone (members choose the next one) ...
ROOM_ASK_S = 5.0            # ... but our own only if the host is silent altogether or says it holds it no more: asked from here on
HOST_TRIES = 2              # ... and a member taken for the host this often in vain is passed over
ROOM_MEMBERS = 16           # people in a room, watchers too; a game in ROOM_GAME_MEMBERS has its own
ROOMS_PER_HOST = 4          # rooms we keep per host (it hosts one; the rest are ones whose close we missed)
ROOM_SEATS_MAX = 12         # every room: two six-player multitaps; seats past the game's count sit out
ROOM_OVER_S = 2.0           # a room's lockstep host seen out of its session this long: the game is over
ROOM_NOTE_S = 10.0
ROOM_KEEP_S = 300.0         # in a room, the state file says so again this often (a restart tells its player it left one)
RESTART_SAY_S = 900.0       # ... and a helper that starts within this long of that says so
NEWS_S = 15.0               # what just happened in our room ("R11 left - BOT6 is host now") shows this long
NEWS_MAX = 40
MIN_PLAYERS = 2             # a lockstep or relay game never starts with fewer (the start's E_NOBODY)
OUT_NONE, OUT_CARD, OUT_UNREAD = 1, 2, 3    # why a player is not counted: no games, its card did not answer, no list yet
NO_MEMORY = ("has no memory for", "have no memory for")
OUT_SMALL = 4               # ... counted, but its helper has no memory for the game (X_NO_MEMORY)
OUT_OLDER, OUT_ROOMS_OLDER, OUT_OTHER = 5, 6, 7     # ... counted, but on another disc of the game: older, the room's is older, not known
DISC_NEEDED = {OUT_OLDER: "the new disc", OUT_ROOMS_OLDER: "the new disc", OUT_OTHER: "the same disc"}
OUT_ME = {OUT_NONE: "No online games on your card", OUT_CARD: "The SD card isn't answering",
          OUT_UNREAD: "Your games are not read yet"}
NO_GAMES_HERE = "No online games on this console"      # a disc's player: no card
ROOM_PAGE = 6               # ROOM rows per frame
AETHER_TITLE = "AETHER"     # the HELLO title of Aether's menu, which reads the pings before it says CAP_PINGS
LOBBY_TITLE = "AETHER ONLINE"   # the lobby disc's HELLO title: its page has the menu's look
ROOM_PINGS = 12             # members whose ping the first ROOM page carries: room left there for a row
