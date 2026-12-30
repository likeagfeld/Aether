DEFAULT_UDP_PORT = 20011
LAN_PORTS = tuple(range(20011, 20020))     # where a LAN announce is broadcast: several helpers on one host
DEFAULT_ROOM = "-1"         # the server takes any 2-character number; a Saturn dial string can only give 00-99
DEFAULT_STUN = ("stun.l.google.com", 19302)
MATCH_URL = "https://saturn.dreampipe.net/match_service.php"
INFO_S = 1.0
CHORES_S = 0.1              # in a running game the lobby and the rooms are looked over this often (Links.tick)
LOSS_S = 15.0
HELLO_S = 0.5
CANDIDATE_S = 10.0
# "Saturns in this house link over: Automatic": a helper of our household is tried on its public address alone for the
# first half of a candidate's life (10 HELLOs); the home network has the other half
HOUSE_PUBLIC_S = CANDIDATE_S / 2
# a public address that did not answer from inside the house (a router that cannot hairpin) is not waited for again
# until a day later: one 5 s wait a day at most, and a router replaced or set right is found within the day; a
# changed public address ends it at once
HOUSE_RETRY_S = 86400.0
FIND_S = 120.0
STUN_S = 5.0
LOST_KEEP_S = 60.0
GONE_KEEP_S = 30.0
MAX_PEERS = 20
# first-contact Diffie-Hellman (one 2048-bit pow each): at most this many per IP (any port: a host of helpers, one per
# LAN port), and in all, per DH_WINDOW_S (in all: a full set of peers at once, and a few more)
DH_IP_MAX, DH_GLOBAL_MAX, DH_WINDOW_S = len(LAN_PORTS), MAX_PEERS + 4, 10.0
# LAN-lobby first contacts that make a candidate (it is said HELLO to every HELLO_S for CANDIDATE_S): at most one per
# LAN port from one IP (a host of helpers), and DH_GLOBAL_MAX in all, per LAN_CAND_WINDOW_S
LAN_CAND_IP_MAX, LAN_CAND_MAX, LAN_CAND_WINDOW_S = len(LAN_PORTS), DH_GLOBAL_MAX, CANDIDATE_S
# refused-HELLO lines per REFUSED_LOG_S in all, from any IPs (the rest counted in one line): a full set of peers refused
# at once is still each logged; a flood from rotating IPs writes at most this many lines per 10 s to the helper's disk
REFUSED_LINES_MAX = DH_GLOBAL_MAX
OLD_STATE_ROWS = 6          # STATE to a Saturn before version 5: one page, 6 x 20 bytes
STATE_PAGE = 5              # rows per STATE page to a lobby Saturn, with the trailer
PING_STEPS = (50, 100, 150, 200, 250, 300, 400, 500, 1000, 2000, 0xFFFE)    # a roster client's ping, ms: the step's top, held within
PING_HOLD = 0.1                                         # 10% (15 ms at least) of a step's edges
STUN_MAGIC = 0x2112A442
GO_RESEND_S = 0.5
DATA_CHUNK = 240            # 5 x (6 + 240) + 4 stays under one 1472-byte UDP payload
DATA_HISTORY = 5            # upstream's: each datagram resends the last 5 payloads, and goes twice
EARLY_MAX = 4096            # peer bytes held for our Saturn between START and its GO
DONE_KEEP = 4
REATTACH_QUIET_S = 1.0      # design 2: HELLO after this much Saturn silence may be a re-attach
HOLD_S = 0.15
HOLD_MAX = 192
GO_RETRY_S = 3.0
HELD_S = 150.0              # a classic game's own network library redials for up to two minutes
RECENT_S = 3600.0           # a peer linked this recently is relinked without the matchmaker
RECENT_MAX = 16
RELINK_FAST_S, RELINK_SLOW_S, RELINK_FAST_FOR = 2.0, 10.0, 60.0
SAVE_S = 30.0
DISC_RESEND_S = 5.0         # D_DISC goes again this often beside INFO (the link does not resend)
DISC_WAIT_S = 120.0         # a room start's seats whose disc ids have not come by then are logged as not reported

NAME_RE = re.compile(r"[A-Z0-9 .!?_-]{1,12}")   # same rule as the daemon's front_door.Session
TITLE_MAX = 24

