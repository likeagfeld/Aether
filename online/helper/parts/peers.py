# ---- the peer link layer ----

class Peer:
    def __init__(self, idx, hid, addr, now, token):
        self.idx, self.hid, self.addr = idx, hid, addr
        self.token = token              # the pair's secret: agreed at first contact or vouched for in an introduction
        self.sess = None                # this link's key, from the token and both HELLO nonces
        self.sess_nonces = None         # (theirs, mine) of the handshake that made it
        self.tx_ctr = self.rx_max = self.rx_mask = self.rx_ctr = 0      # rx_ctr: of the datagram being handled
        self.room_ctr = None            # (rid, rx_ctr) of its newest join or leave of our room on this link
        self.room_told = -1e9           # when it last asked for our room (RQ_ASK)
        self.played = False             # a game has run between us (both chose, both relayed)
        self.found = False              # first contact through our find: may introduce, and be introduced
        self.intro_due = False
        self.vouched_by = None
        self.state = "linked"           # linked, lost, gone
        self.name, self.game, self.title, self.where = "", 0, "", W_CONNECTING
        self.play_t = None              # when it went from its disc's switchboard into the game
        self.pick = 0                   # the disc its player picked and is switching to
        self.ver = 0
        self.last_rx = self.since = now
        self.gen = 0                    # the find that made this link
        self.next_info = now
        self.ext_port = 0
        self.ready_for = set()          # helper ids this peer chose to start its game with
        self.epoch = 0
        self.partner = NO_HID
        self.go = None                  # its last GO: (game, its epoch, our epoch as it saw it, nonce)
        self.lflags = 0                 # INFO lobby flags (L_*); 0 from a helper before version 6
        self.line_ms = 0                # its Saturn's own line there and back, ms; 0: not known
        self.ram4 = False               # its Saturn has the 4 MB RAM cartridge; False from an older helper
        self.conn = 0                   # how its Saturn is connected (CONN_*); 0 from an older helper
        self.xflags = 0                 # INFO's last byte (X_*); 0 from an older helper
        self.small_for = 0              # the room's game its X_NO_MEMORY was said of; 0: none
        self.absent = ABSENT_NEVER      # seconds since its Saturn left the helper call
        self.ext_ip = None              # its public address as its STUN saw it: equal to ours is one household
        self.house_why = ""             # HOUSE_LATE: the home network took over from its public address
        self.ask = None                 # the helper id it asked to play (or accepted)
        self.want, self.want_t = 0, 0   # the game it picked to start with its partner, and that pick's clock
        self.members = None             # helper ids it is linked to, or None before version 6
        self.games = None               # {id: title} of its online folder; None: unknown or a plain Saturn
        self.games_gen = self.games_have = None
        self.games_part = {}
        self.games_asked = 0.0
        self.games_answered = -1e9      # when we last sent it our list
        self.intros = []                # when each introduction we took from it came, the last VOUCH_S
        self.declined_until = 0.0       # it declined our ask: shown this long
        self.hide_ask = False           # we declined its ask: not shown again until it asks anew
        self.rtt = None                 # the round trip to its helper, s, smoothed; None: not measured
        self.rtt_samples = collections.deque(maxlen=64)     # (when, s) each one unsmoothed, for --sync edge
        self.ping_step = None           # PING_STEPS index a roster client is shown
        self.echo, self.echo_at = 0, 0.0    # its last INFO stamp (ms), and when it came: echoed in our next INFO
        self.disc = None                # its D_DISC: (game, its Saturn's ids, its disc file's); None: none yet
        self.disc_sent = None           # (our disc, when) last sent to it
        self.picks = {}                 # its D_PICKs: match id -> (PK_ status, its disc's pair or None)
        self.unpicked = None            # its D_ROOMs with a listed game and no D_PICK for it: [game, how many, since when]
        self.pick_sent = None           # ((game, our pick), when) last sent to it

    def label(self):
        return "%s#%d(%s %s:%d)" % (self.name or "?", self.idx, self.hid.hex()[:8], self.addr[0], self.addr[1])


class Patch:
    """One game relayed between our Saturn and one peer; pending until our Saturn's GO."""

    def __init__(self, hid, idx, name, game, master, seed, pid, my_go):
        self.hid, self.idx, self.name, self.game = hid, idx, name, game
        self.master, self.seed, self.pid, self.my_go = master, seed, pid, my_go
        self.active = False
        self.early = bytearray()
        self.tx_seq = 0
        self.hist = collections.deque(maxlen=DATA_HISTORY)
        self.rx_next = 0
        self.tx_bytes = self.rx_bytes = self.lost = self.late = self.dropped = 0
        self.late_logged = 0
        self.last_late = 0.0
        self.theirs = 0
        self.held_since = None          # our Saturn's call dropped mid-game; waiting for the game to call back
        self.drops = self.peer_drops = self.resumes = 0
        self.lost_drop = False          # we dropped our call because the link went silent: the peer did too
        self.peer_joined = False        # its INFO has said it plays this game with us
        self.peer_left = False          # ... and then that it does not

    def summary(self):
        return "sent %d B, received %d B, %d payloads lost, %d B after it ended, %d B dropped" % (
            self.tx_bytes, self.rx_bytes, self.lost, self.late, self.dropped)


class Find:
    def __init__(self, room, role, gen):
        self.room, self.role, self.gen = room, role, gen
        self.stop = threading.Event()
        self.thread = None  # type: threading.Thread


class Candidate:
    def __init__(self, addr, now, lan_target=0, lobby=False):
        self.addr, self.deadline, self.next_hello, self.since = addr, now + CANDIDATE_S, now, now
        self.lan_target = lan_target    # peer's external port: also broadcast HELLO on the LAN
        self.lobby = lobby              # the lobby's matchmaker gave it, not a FIND
        self.n = os.urandom(8)


class Handshake:
    """Our side of a HELLO exchange with one helper id. A nonce is used for one session only."""

    def __init__(self, key, n=None, pub=None, vouch=None, until=None, t=-1e9):
        self.key, self.n, self.pub, self.vouch, self.until = key, n or os.urandom(8), pub, vouch, until
        self.t = t                      # when a pending one began
        self.lan = False

    def pending(self):
        return self.pub is not None or self.vouch is not None


HOUSE_MODES = {"auto": "Automatic", "internet": "Internet only", "home": "Home network only"}
HOUSE_WHY = {"auto": "", "internet": "this helper links Saturns in this house over the internet only (its setting)",
             "home": "this helper links Saturns in this house over the home network only (its setting)"}
HOUSE_LATE = ": the public address did not answer in %.0f s" % HOUSE_PUBLIC_S
HOUSE_INSIDE = ": the public address did not answer from inside this house (tried again after %s)"


class Vouch:
    """An introduction: a helper we trust says the holder of token will HELLO us (and we it, at addr)."""

    def __init__(self, token, addr, name, by, now):
        self.token, self.addr, self.name, self.by = token, addr, name, by
        self.until, self.next_hello, self.n, self.hid = now + VOUCH_S, now, os.urandom(8), None
        self.lan_next, self.lan_rounds = now, 0


