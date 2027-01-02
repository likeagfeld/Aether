VERSION = 8                 # 8: Per player's port and watcher entries, the ROOM's Per player mode
PER_PLAYER_VERSION = 8      # an older helper stalls or splits a Per player game: the room's start refuses it
AETHER_COMPAT = 1           # Aether's Card Manager requires this; bump when a change Aether must follow lands
MIN_SATURN_VERSION = 1
PICK_SATURN_VERSION = 4     # understands W_SWITCHING in STATE
LOBBY_SATURN_VERSION = 5    # pages STATE, asks/answers, sends touched in POLL, reads the WELCOME pending start
STATUS_SATURN_VERSION = 6   # reads ROOM rows' status byte and the lobby's W_IN_ROOM / W_OFFLINE / W_RECONNECTING
LOBBY_HELPER_VERSION = 6    # INFO carries the lobby fields; introductions and game lists between peers
ROOMS_HELPER_VERSION = 7    # rooms: D_ROOM, D_ROOM_REQ, D_ROOM_NO
CAP_NAME = 0x01
CAP_GAME = 0x02
CAP_PEERS = 0x04
CAP_PLAY = 0x08
CAP_GAMES = 0x10            # GAMES? and PICK
CAP_LAUNCH = 0x20           # PICK loads the disc here (a MiSTer)
CAP_LOBBY = 0x40            # ASK, ANSWER, ONLINE; STATE pages and its trailer
CAP_MENU = 0x80             # MY_GAMES and LOADING are taken; LOAD goes to a client with CAP_LOADS_DISCS
CAP_LOADS_DISCS = 0x100     # HELLO only: the client mounts images itself (a Satiator menu)
CAP_ROOMS = 0x200           # ROOMS?, ROOM?, ROOM_DO and the STATE trailer's room gens; a client: it shows rooms
CAP_LOBBY_DISC = 0x400      # WELCOME only: PICK of LOBBY_PICK loads the lobby disc here (a MiSTer with one)
CAP_SAVE = 0x800            # SAVE_PUT and SAVE? (a lockstep session's shared save); a client: it sends its SAVE_PUT
CAP_LINKTEST = 0x1000       # LT_GO: the link test disc's stream (notes/design.md, Link test)
CAP_MENU_RETURN = 0x2000    # HELLO only: a game disc's switchboard that takes LOAD of LOBBY_PICK (back to its menu)
CAP_PINGS = 0x4000          # HELLO only: STATE and ROOM add each row's ping, ROOM the Ready mask and the start's ms
CAP_DEBUG = 0x10000         # WELCOME: --debug-remote, PAD may come; HELLO: the client ORs PAD into its pad
CAP_KEEP_LINE = 0x20000     # WELCOME only: --keep-line, BYE_KEEP keeps the call for the menu's re-attach
CAP_UNATTENDED = 0x40000    # HELLO only: nobody is at this Saturn's pads (a test card driven remotely): never idle
CAP_ROSTER = 0x80000        # POLL's third byte is the roster gen held: STATE then has no rows while it stands
CAP_ROOM_STATUS = 0x200000  # WELCOME only: ROOM rows carry the status byte to a STATUS_SATURN_VERSION client
CAP_DISC_REPORT = 0x400000  # WELCOME only: ROOM_DO takes the card's disc report (DISC_REPORT bytes) and RO_DISC
CAP_ROOM_SEATS = 0x800000   # HELLO, then WELCOME: ROOMS rows say the game's seats, a refused GAME who lacks it
CAP_SAVE_PACKED = 0x1000000 # SAVE_HAVE, SAVE_ZPUT and SAVE_ZQ too; WELCOME says it only to a client that did
CAP_LINKS = 0x2000000       # HELLO, then WELCOME: STATE and ROOM pings carry CONN_* in their top four bits
CAP_RAM4 = 0x4000000        # HELLO only: the 4 MB RAM cartridge is in (the byte at 0x24FFFFFF is 5C)
CAP_PLAYER_GAMES = 0x8000000    # WELCOME only: GAMES? takes a player's number after the start: that player's games
CAPS = (CAP_NAME | CAP_GAME | CAP_PEERS | CAP_PLAY | CAP_GAMES | CAP_LOBBY | CAP_MENU | CAP_ROOMS | CAP_SAVE |
        CAP_LINKTEST | CAP_ROSTER | CAP_ROOM_STATUS | CAP_DISC_REPORT | CAP_PLAYER_GAMES)

SYNC = 0xA5
ESC = 0x7D
PLUS = 0x2B
STUFFED = (SYNC, ESC, PLUS)
MIN_LEN = 2         # LEN covers TYPE..BODY
MAX_LEN = 128

T_HELLO, T_WELCOME, T_BYE = 0x01, 0x02, 0x03
T_SET_NAME, T_MY_GAME, T_POLL, T_STATE, T_TITLE_Q, T_TITLE = 0x10, 0x11, 0x12, 0x13, 0x14, 0x15
T_GAMES_Q, T_GAMES, T_PICK, T_MY_GAMES, T_LOADING = 0x16, 0x17, 0x18, 0x19, 0x1A
T_FIND, T_CANCEL_FIND, T_DROP = 0x20, 0x21, 0x22
T_READY, T_UNREADY, T_START, T_GO, T_GO_ACK = 0x30, 0x31, 0x32, 0x33, 0x34
T_ASK, T_ANSWER, T_ONLINE, T_LOAD = 0x35, 0x36, 0x37, 0x38
T_ROOMS_Q, T_ROOMS, T_ROOM_Q, T_ROOM, T_ROOM_DO = 0x40, 0x41, 0x42, 0x43, 0x44
T_SAVE_PUT, T_SAVE_Q, T_SAVE = 0x45, 0x46, 0x47
T_SAVE_HAVE, T_SAVE_ZPUT, T_SAVE_ZQ, T_SAVE_Z = 0x48, 0x49, 0x4A, 0x4B
SAVE_OWN = 2                # SAVE's has: the shared save is the asking Saturn's own (1: another's)
T_LT_GO = 0x50              # the link test disc: switch the call to its stream (GO_ACK answers)
T_PAD = 0x60                # --debug-remote, unasked, frame seq 0: seq u8, pad u16, fields u8 (pad_body)
T_OK, T_ERROR = 0x7E, 0x7F

E_VERSION, E_BAD_NAME, E_NEED_HELLO, E_BAD_BODY, E_STORE, E_NO_PEER, E_NO_LINKS, E_FULL = 1, 2, 3, 4, 5, 6, 7, 8
E_OTHER_GAME, E_BUSY, E_NO_MATCH, E_LAUNCH, E_NOT_PARTNER, E_NOT_PLAYABLE = 9, 10, 11, 12, 13, 14
E_NOT_HOST, E_NO_ROOM, E_PRIVATE, E_PLAYING, E_NO_GAME, E_NOBODY, E_SEAT = 15, 16, 17, 18, 19, 20, 21
E_STARTING = 22             # the room's game is starting: cancel the start first
E_NOT_IN_GAME, E_PORT_OFF = 23, 24     # live seating: that player does not run this game; no pad in that port
E_DISC = 28                 # a seat: that player's disc is not the host's version, or not known to be (the news says)
E_OLD_HELPER = 29           # a Per player start with a helper older than PER_PLAYER_VERSION (the news names it)
E_NOT_LINKED = 30           # a Per player start with two helpers not linked to each other (the news names them)
E_NOT_READY = 31            # live seating: that player's game is still starting, or too far behind (the news says)
E_TOO_MANY = 32             # the room's game: more people are in the room than that game takes (the news says)
E_RESTARTED = 27            # ROOM's note, from our own helper: it started again and the room we were in did not come with it

# STATE flags: a find in progress, and how the last one ended
F_FINDING, F_ROOM_BUSY, F_FIND_NONE, F_FIND_ERROR, F_FIND_KNOWN, F_FIND_FOUND = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
F_GAMES_BUSY = 0x40         # the games folder is being read: ask GAMES? again when it clears
F_RESULTS = F_FIND_NONE | F_FIND_ERROR | F_FIND_KNOWN | F_FIND_FOUND

# where a peer is (STATE and INFO); INFO carries W_PLAYING plus the partner's helper id
W_CONNECTING, W_SWITCHBOARD, W_WITH_ME, W_WITH_OTHER, W_AWAY, W_LOST, W_GONE, W_SWITCHING = 0, 1, 2, 3, 4, 5, 6, 7
W_LOADING, W_IDLE = 8, 9    # STATE to a lobby Saturn only; INFO says them with lobby flags
W_RETURNING = 10            # ... it left a game for the room and is on its way back (INFO: X_RETURNING)
W_RECONNECTING = 11         # its Saturn left the call less than AWAY_GRACE_S ago (a version 5 Saturn: W_RETURNING)
W_CANT_START, W_UPDATE = 0x40, 0x80     # beside a ROOM row's status: may not start as it is; not on the newest version
W_IN_ROOM, W_OFFLINE = 12, 13   # a lobby Saturn's STATE and ROOM rows only (status_of)
AWAY_GRACE_S = 30.0         # a Saturn off the call reads Reconnecting this long, then Offline
W_PLAYING = W_WITH_ME

# STATE row flags for a lobby Saturn (bytes 6 and 7): ours toward them, then theirs toward us
R_ASKED, R_PARTNER, R_READY = 0x01, 0x02, 0x04
R_THEY_ASKED, R_DECLINED, R_THEY_READY, R_NONE_SHARED = 0x01, 0x02, 0x04, 0x08

# STATE trailer: what our lobby is doing
LB_OFF, LB_LOOKING, LB_IN, LB_IDLE_LEFT, LB_OFFLINE, LB_FULL, LB_GONE_LEFT = 0, 1, 2, 3, 4, 5, 6

