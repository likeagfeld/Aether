ROLE_WAIT, ROLE_JOIN, ROLE_AUTO, ROLE_DIRECT = 0, 1, 2, 3

DGRAM = b"SBL2"
D_HELLO, D_INFO, D_INTRO, D_GO, D_BYE, D_DATA, D_HANGUP = 1, 2, 3, 4, 5, 6, 7
D_DECLINE, D_GAMES_Q, D_GAMES = 8, 9, 10
D_LS_START, D_LS_IN, D_LS_BUNDLE, D_LS_END = 11, 12, 13, 14
D_ROOM, D_ROOM_REQ, D_ROOM_NO = 15, 16, 17
D_LS_HEALTH = 18            # the lockstep host to its seats: who it waits on (the browser companion shows it)
D_LS_MAP, D_LS_SEAT = 19, 20    # the host's ports now; the room's host asks the lockstep host to seat them
D_LS_SAVE = 21              # the lockstep host's shared save, in pieces, beside each LS_START
D_LT = 22                   # the link test: a Saturn's test packet, its reflection, or its offsets report
D_LS_STOP = 23              # the lockstep host: every console leaves the game at this frame (a switch or restart)
D_LS_EDGE = 25              # --sync edge: a seat's decided pads to every other helper (EdgeSession, #20)
D_NOTE = 24                 # a short text from a player's page to its room or the lobby (older helpers ignore it)
D_DISC = 26                 # the disc ids of the game our Saturn is on (DiscCheck; older helpers ignore it)
D_LS_LOCAL = 27             # the lockstep host to one seat: the frames its Saturn plays from its own pad (LsRelay.loc)
D_LS_ACT = 28               # a seat to the host: who its game says competes, and the pads its Saturn played alone
D_PICK = 29                 # the disc our Saturn would play the room's game from (RoomVersions; 27, 28: other branches')
LS_STREAM = tuple(bytes([d]) for d in (D_LS_IN, D_LS_BUNDLE, D_LS_EDGE, D_LS_LOCAL, D_LS_ACT))   # a running game's own
# INFO lobby flags
L_LOBBY, L_PRESENT, L_IDLE, L_LOADING, L_PLAIN, L_FULL = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
L_ROOMS = 0x40              # its Saturn's program shows rooms (an invite reaches it; else an invite is an ask)
L_LEFT = 0x80               # it left the lobby (offline, idle, Saturn off) but kept the link: shown nowhere, never invited
ABSENT_NEVER = 0xFFFF       # INFO absent seconds: its Saturn has not been on the helper call since it started
X_RETURNING = 0x01          # INFO's last byte: its Saturn left a game for the room (it also says L_LOADING)
X_EDGE = 0x04               # ... it takes --sync edge (#20): a lockstep host may then start an edge session
X_PADW4 = 0x08              # ... it plays 4-byte pads (ROOM_ID_PAD): a host seats no other helper in such a game
X_SENDS_LIST = 0x10         # ... it is on a menu that says what is on its card, an empty list too (MY_GAMES, version 6)
X_VIA = 0x40                # ... it plays a living seat's pads that the lockstep host passes on (EdgeVia)
X_NO_CARD = 0x20            # ... that menu says its card did not answer (MYG_UNREAD)
X_NO_MEMORY = 0x80          # ... its helper (an adapter) has no memory for the game of the room it is in, as large as that is
# INFO's byte after our outside port, and the top four bits of a ping (CAP_LINKS): how that player is connected. A kind is under 8
CONN_UNKNOWN, CONN_MODEM, CONN_WIFI, CONN_MISTER, CONN_EMULATOR = 0, 1, 2, 3, 4
CONN_NAMES = {"modem": CONN_MODEM, "wifi": CONN_WIFI, "mister": CONN_MISTER, "emulator": CONN_EMULATOR}
HAS_RAM4 = 0x01             # INFO's byte after that line's ms: its Saturn has the 4 MB RAM cartridge (CAP_RAM4)
CONN_FAST = 0x08            # with CONN_MODEM: its serial line runs at 28,800
X_RECONNECTING = 0x02       # ... its Saturn's call dropped without a BYE while in a room: held away_hold_s()
HELLO_REPLY, HELLO_FIRST, HELLO_LAN = 0x01, 0x02, 0x04    # LAN: a lobby member announcing itself on the LAN
GO_REPLY = 0x01
BYE_HANGUP, BYE_STOPPING = 0, 1     # stopping: the helper means to come back, so keep it as a recent peer
BYE_KEEP = 2                # T_BYE from our Saturn: back to its menu on this call (CAP_KEEP_LINE); not a D_BYE reason
NO_HID = bytes(8)
NO_NONCE = bytes(8)
TOKEN_LEN = 32
HELLO_MAC = 16
TAG_LEN = 8                 # every datagram but HELLO: HMAC-SHA256 under the link's session key, truncated
REPLAY_WINDOW = 64
INTRO_WINDOW_S = 30.0       # the helper a find reached may introduce us to its players for this long
VOUCH_S = 30.0
INTROS_PER_PEER = 19        # introductions taken from one peer per VOUCH_S (a full lobby's members); the rest are dropped
PENDING_S = 30.0
HS_KEEP_S = 2.0             # the lower helper id keeps the HELLO exchange it began this long (Links.contact._keeps)
# RFC 3526 group 14: first contact agrees the pair's token without sending it
DH_P = int("FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DDEF9519B3CD"
           "3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7EDEE386BFB5A899FA5AE9F2411"
           "7C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB9ED52907"
           "7096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3BE39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6"
           "955817183995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16)
DH_LEN = 256
# Packets from an address with no link: malformed ones and failed MACs are strikes, counted per IP (any port);
# STRIKES_MAX in STRIKE_WINDOW_S and that IP is ignored for STRIKE_BLOCK_S, except for the addresses we know (a link, a
# recent one, a find, an introduction). A link's own datagrams never look at this (only the failure paths).
STRIKES_MAX, STRIKE_WINDOW_S, STRIKE_BLOCK_S = 5, 60.0, 600.0
STRIKE_ADDRS_MAX = 4096     # IPs tracked at once; full: down to 3/4 in one pass, the expired first, blocked ones last
# a refused HELLO's log line is held per (reason, IP) for REFUSED_LOG_S (an introduction's, INTRO_LOG_S); at most
# REFUSED_LOG_MAX held at once: full, the expired go first, then the least recently logged down to three quarters full
REFUSED_LOG_MAX, REFUSED_LOG_S, INTRO_LOG_S = 4096, 10.0, 300.0
TICK_ERROR_LOG_S = 60.0     # a tick that keeps raising is logged this often
DGRAM_ERROR_LOG_S = 10.0    # a datagram that raises is logged with its traceback at most this often

