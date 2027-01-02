#!/usr/bin/env python3
"""
sbhelper: the switchboard's helper (notes/design.md). Listens where the dial code's transparent
route points, speaks the Saturn's control channel, and holds UDP links to peer helpers.
While its Saturn is online it is in the lobby: it looks once in the matchmaker room, and every helper it links with
is introduced to the rest (a mesh); one member, the door, waits there so the next newcomer finds it. A player asks
another to play; once accepted, either picks a game both have, both systems load it and the switchboard on that disc
starts it without a menu step. A launched game that redials reaches this helper and rejoins the same relay.

Environment (the daemon's launch contract): SBHELPER_HOST, SBHELPER_PORT, SBHELPER_PLAYER_FILE,
SBHELPER_NETLINK (directory holding netlink.py, for the matchmaker calls), SBHELPER_UDP_PORT, SBHELPER_UDP_HOST,
SBHELPER_LAN_ADDR (where LAN announces go; rigs and tests use 127.0.0.1 to stay off the real LAN),
SBHELPER_STATE_FILE (identity and recent peers; default beside the player file), SBHELPER_GAMES (games folders,
colon-separated; default: the `online` folders in the Saturn games locations found on this host),
SBHELPER_WEB_PORT / SBHELPER_WEB_HOST (the browser companion page; 0: none).
Python 3.5+, stdlib only (netlink.py brings its own imports).
"""

import argparse
import collections
import errno
import hashlib
import hmac
import ipaddress
import itertools
import json
import math
import logging
import os
import queue
import random
import re
import select
import selectors
import signal
import socket
import struct
import sys
import threading
import time
import types
import unicodedata
import zlib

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

PICK_S = 120.0              # a pick is shown to peers this long unless our new disc says HELLO first
LAUNCH_DELAY_S = 0.5        # the Saturn reads PICK's answer before its core reloads
LAUNCH_RETRY_S = 0.5
LOBBY_RETURN_S = 3.0        # a game over (MiSTer): the lobby disc loads after this, past the game's own last words
AETHER_PRODUCT = b"OMSAT-MENU"  # Aether's own disc (tools/sbuild.py)
LOBBY_PRODUCT = b"SB-LOBBY"  # the lobby disc's IP.BIN product number (lobby/mkdisc.py)
LAUNCH_WAIT_S = 15.0        # MiSTer_cmd has no reader while Main restarts for a core: ENXIO is retried this long
LOAD_SETTLE_S = 10.0        # a load_core that brings no new MiSTer_cmd by then is taken as failed
GAMES_RESCAN_S = 300.0
GAME_HERE, GAME_THEIRS, GAME_PLAYABLE, GAME_OTHER_VERSION = 0x01, 0x02, 0x04, 0x08
PICK_PUT_IN, PICK_LOADING, PICK_THIS_DISC, PICK_LOAD_IT = 0, 1, 2, 3     # OK arg to PICK
LOBBY_PICK = 0xFFFFFFFF     # PICK's game for "back to the lobby disc"
LOAD_OWN, LOAD_PARTNER = 1, 2   # LOAD: why the client is told to mount a game
LOAD_RETURN = 3                 # ... LOAD of LOBBY_PICK: it left a game; back to the menu that launched it (a Satiator)
ROOM_FIRST_POLLS = 3            # a menu that calls in while its room's game loads: STATE to one POLL in this many
RESET_REDIAL_S = 60.0           # a disc that redials this soon after its Saturn fell silent was RESET, not started anew
HOME_LINE = "Back to Aether's menu"   # a disc Aether's menu started goes home after its start or room: what its player reads,
HOME_WHY_S = 2.5                # ... this long after the reason,
HOME_SAY_S = 2.5                # ... and this long before it goes
HOME_TAKE_S = 15.0              # ... a LOAD of the menu it has not taken by then: it stays
HOME_MISSED_S = 5.0             # its room plays this long without it: it goes home
RESET_LOADS = 6                 # POLLs of a RESET disc answered with that LOAD before it keeps its own lobby
MYG_CLEAR = 0x01                # MY_GAMES flags: forget the client's list
MYG_UNREAD = 0x02               # ... its card did not answer: what is on it is not known
LD_FAILED = 1                   # LOADING status (0: started)
ONLINE_FOLDERS = ("aetheronlinegames", "online")    # only these folders (any case) under each Saturn games location are read
SECTOR, SECTOR_USER = 2352, 2048
PAYLOAD_FMT = ">4sIIHBB32s24s24s96s12sIII"     # mkdisc.py's, appended after the switchboard image
MISTER_CMD = "/dev/MiSTer_cmd"
MISTER_RBF = "_Console/SaturnNetLink"
# Main 260325's core picker opens in the last MGL's folder: /tmp left it on "No files!". A dot-file is not listed.
MGL_DIR, MGL_NAME = "/media/fat/_Console", ".sbhelper.mgl"
SATURN_ROOTS = ["/media/fat/games/Saturn", "/media/fat/Saturn", "/media/fat/cifs/games/Saturn",
                "/media/fat/cifs/Saturn"] + ["/media/usb%d%s/Saturn" % (n, sub) for n in range(6)
                                             for sub in ("/games", "")]

# The lobby (notes/design.md 3). The matchmaker is a community server: no poll faster than POLL_S.
POLL_S = 3.0
MM_GAP_S = 1.0              # least time between any two matchmaker requests from this helper
REWAIT_S = (300.0, 420.0)   # a waiter lasts about 15 minutes; renewing rarely is what protects stock waits
HEAL_S = (6.0, 12.0)        # a look that found nobody is tried once more: a member is unseen ~4 s after a pairing
LOOK_TRIES = 3              # a newcomer handed a dead helper's entry looks again
ALONE_S = (4.0, 10.0)       # a heal that took our own entry, then found nobody, with nobody linked: again then,
ALONE_TRIES = 3             # this often at most (two helpers that arrived together looked at the same moment)
MERGE_S = (30.0, 45.0)      # a heal that met no helper outside our clique looks again then (doubling each step):
MERGE_STEPS = 3             # two cliques that each look complete merge long before the REWAIT_S refresh
LOOK_RETRY_S = 4.5          # a lobby member is unseen for up to POLL_S + MM_GAP_S after it was paired
DOOR_QUIET_S = 4.0          # a door candidate unheard this long (INFO comes every INFO_S) is passed over
DOOR_SETTLE_S = 5.0         # ... and a new one counts after this: the old door stands down once the new one waits
IDLE_S = 120.0              # no press on the menu this long: the player shows as idle
IDLE_LEAVE_S = 600.0        # ... and this long outside a room: out of the lobby (Lobby.tick)
GONE_LEAVE_S = 120.0        # the Saturn has not been back on the helper call for this long (a dropped call too)
PRESENT_S = 4.0             # a Saturn in control mode that sends nothing for this long is not in the switchboard
BYE_LINGER_S = 5.0          # after the Saturn's BYE its hang-up, not our close, ends a DreamPi's session
STOP_STUCK_S = 2.0          # a SIGTERM's step still going after this long is broken into (Server.stop_soon)
STOP_CLOSE_S = 6.0          # ... and the close after it may take this long (a slow deregister); the updater kills at 10
LOADING_DROP_S = 3.0        # silent this long after LOADING: it is booting the disc, and a real modem's line is gone
KEEP_BYTES_WIN_S = 0.1      # --debug-keep-line-bytes: bytes this close to a line's first share its log line
KEEP_BYTES_LINE = 64        # bytes shown in hex per line
KEEP_BYTES_MAX = 4096       # bytes shown in hex per keep-line wait; the rest are counted
LOAD_HOLD_S = 240.0         # a Saturn loading, leaving a game or rebooting keeps its room, seat and start this long
RECONNECT_SAY_S = 8.0       # a held Saturn is said to be reconnecting only once silent this long (PRESENT_S and a margin)
RETURN_SAY_S = 90.0         # ... on its way back from a game this long: a real one that had to call again took up to 80 s
HOUSE_BLOCK_S = 150.0       # a household member whose Saturn left this recently may be in a stock wait (120 s)
WANT_S = 300.0              # a picked game waits this long for both systems to load it
DECLINED_S = 10.0
MESH_RETRY_S = 30.0
MESH_SETTLE_S = 2.0
LAN_FAST_S, LAN_SLOW_S, LAN_FAST_FOR = 5.0, 60.0, 60.0
LAN_HELLO_S, LAN_HELLO_ROUNDS = 2.0, 5      # an introduction's LAN copy: a broadcast, so slow and few
LAN_HELLO_TARGETS = 2       # introductions sending it at once
LAN_HELLO_MAX = 15          # rounds per public port until one of its introductions links (carrier NAT, isolation)
GAMES_ASK_S = 3.0
GAMES_ROWS = 40             # entries per D_GAMES datagram
LIST_WAIT_S = 10.0          # a game list is waited for this long after its menu is first seen
GAMES_ANSWER_S = 1.0        # a peer's D_GAMES_Q is answered this often (it asks every GAMES_ASK_S at most)

# lockstep sessions (patches/bomberman): every console is fed the same pads each frame
LS_MAGIC = 0x4C53           # START's seed is LS_MAGIC << 16 | seats << 8 | wire when master is LS_MASTER
LS_MASTER = 2
LS_TRANSPORT = 12           # a transport game's slot (Aether's WarCraft II port): its own protocol bytes, never a pad
LS_WIDTHS = (1, 2, 4, LS_TRANSPORT)    # bytes per pad, which is also the wire version in START's seed; 4: a 3D pad's
                                       # button word, then the stick's X and Y (00 00: no stick, a digital pad)
LS_SEATS_MAX = 12           # two six-player multitaps
LS_DELAY = 4                # input delay in frames (a pad sampled at run n is played at run n + delay)
LS_QUEUE = 8                # bundles the Saturn can hold: never more than LS_QUEUE - 1 sent ahead of its run
LS_QUEUE2 = 32              # a hook whose packets start A6 holds 32 and takes spans (LS_SPAN)
LS_UPSYNC2 = 0xA6
LS_UPSYNC3 = 0xA4           # a hook that took LS_RATE: A6's packet plus LEAD before the check
LS_RATE = 0xA8              # how often the hook sends: A8, frame low byte, runs (1 or LS_UPK), check; older hooks ignore it
LS_RESET = 0xA9             # the hook resets the console (SMPC SYSRES): A9, 52, 53, check; only to a hook whose LEAD has 40
LS_LOCAL = 0xAA             # runs [to - n, to) play that seat's own pad at once: AA, to low byte, n, seat, check
LS_UPLOCAL = 0xA3           # a hook's packet at such a run: A4's, with the pads it played at the two runs before too
LS_PLACE_S = 2.0            # a LOCAL of no runs names the console's seat (0xFF: it watches), again this often
LS_LOCAL_S = 0.4            # a console plays alone no further than this past the last frame the host bundled ...
LS_LOCAL_RUNS = (8, 24)     # ... in runs at the step rate, within these (the hook resends its last 24 runs' pads)
LS_LOCAL_COOL_S = 2.0       # after a waiting player's START ended a stretch, none begins for this long
LS_LOCAL_SETTLE_S = 1.0     # a wait in a stretch or this long after one is the change of console's, not a line's
LS_TURN_HALF = 0x20         # LS_TURN: its game steps every other field now: at most 30 runs/s (else at most 60)
LS_RACE_RUNS = 32           # lsnet.h LS_RACE_RUNS: no console plays alone this long after two or more competed
LS_SAID_OVER = 3            # seconds in a row faster than the hook says: its word is wrong, for the session
LS_TURN_MENU = 0x10         # LS_TURN: a menu any pad moves is up. Ignored: a stretch there loses the other pads' presses
LS_LEAD_RESET = 0x40        # LEAD: the hook takes LS_RESET
LS_LEAD_LEAVE = 0x80        # LEAD: this packet's pad is A+B+C+Start: our player leaves the game (we idle the pad)
LS_LEAVE_HOLD_S = 8.0       # a leave acts on its release, or this long after the press (a console in a wait shows none)
LS_LEAVE_GONE_S = 2.0       # the leave bit seen, then our Saturn silent this long: its hook reset it, and no packet shows
                            # the release (a hook in a wait sends a STALL every 0.5 s)
LS_END_SWITCH = 2           # LS_END reason: the host switches the room's game; every console leaves at the stop frame
LS_STOP_S = 8.0             # the host waits this long for every console to reach the stop frame, then ends anyway
LS_RATE_S = 0.5             # ... sent this often until the hook's LEAD says it took it
LS_RATE_TRIES = 8           # a v2 hook that never answers with A4 may be an older one: then ask only every LS_RATE_SLOW_S
LS_RATE_SLOW_S = 5.0        # (a RATE lost to the FIFO while the game boots would otherwise leave A6 for the session)
LS_LEAD_NONE = 31           # LEAD: fewest bundles the hook held at a step since its last packet (low 5 bits; 31: none)
LS_LEAD_EVERY = 0x20        # LEAD: it sends every run
LS_FAST_RTT = 0.3           # a round trip this short once (a 14400 line, not 2400): room for a packet every run
LS_SLOW_RTT = 0.6           # sending every run, a round trip past this is a line it fills: back to rare for the session
LS_SPAN = 0xA7              # bundles equal to the last one: A7, frame low byte, count, check
LS_PROBE_S = 2.0            # a span of 0 asks the hook for v2 (A6) this often until it does; an older hook ignores it
LS_FIELD_S = 1 / 60.0
LS_BURST = 12               # an A5 hook: bytes earned per packet from the Saturn (one run); its FIFO is read each field
LS_BURST_MAX = 24           # ... packets that arrive together have each let the Saturn read its FIFO
LS_FIFO = 16                # an A6/A4 hook reads its 16-byte FIFO once a field and a 14400 modem hands it 24 bytes a
LS_FIFO_WIN_S = 1.5 / 60    # field: never more than LS_FIFO bytes in any window this long (a field and send jitter)
LS_FIFO_WIN2_S = 1.35 / 60  # ... read at both VBlank edges (LS_CAP_READ2): the longer gap, 0.85 field, and that jitter
LS_LOAD_S = 0.1             # an A4 hook silent its gap (a run, or LS_UPK if rare) and this long after a packet that was
LS_LOAD_FPS = 20.0          # no wait is loading (no FIFO read): no more than LS_FIFO bytes after that packet (#38); the
                            # gap is at the game's measured pace, or this one's before it is measured
LS_LOST_S = 3.0             # a seat's helper silent this long on the session plays on as an idle pad
LS_QUIET_S = 1.5            # our Saturn, whose hook says it is alive every few fields, silent this long: it was reset
LOOP_LATE_S = 0.05          # a turn of the helper's loop this much late in a game is counted for the log (LoopWatch)
LOOP_LATE_LOG_S = 10.0      # ... which says so at most this often
LS_HELD_UP_S = 1.0          # a tick this long after the last: this process was held up (a loaded machine), and no
                            # silence is counted over that time (our Saturn's, the seats' helpers')
LS_QUIET_WAIT_S = 6.0       # ... unless its last packet said it waits for a bundle (it repeats that every ~0.5 s)
LS_SILENT_LOG_S = 3.0       # our Saturn silent this long mid-game: one line says what it last sent and what we sent it
LS_SILENT_EVERY_S = 10.0    # ... then a short line this often until it sends again (a line too)
LS_START_BIT = 0x08         # START in a pad's first byte (1 byte: the game's high byte; 2 bytes: R L D U St A C B)
TITLE_START = ("SATURN BOMBERMAN", "FIGHTERS MEGAMIX", "DIE HARD ARCADE", "DEATH TANK ZWEI",   # title waits for START
               "WINTER HEAT", "RADIANT SILVERGUN",
               "FIGHTING VIPERS", "VIRTUA FIGHTER 2", "STREET FIGHTER ALPHA")
LS_REDUNDANT = 8            # frames repeated in each D_LS_IN / D_LS_BUNDLE (UDP loss)
LS_RESEND_S = 0.05
LS_NAK_S = 0.4              # a bundle sent this long ago and still asked for was lost, not in flight
LS_NAK_RTTS = 2.5           # ... or this many measured round trips, when that is longer (a modem line)
LS_DELAY_MARGIN = 3         # frames a seat asks for past its measured round trip, once its Saturn has waited
LS_MARGIN_S = LS_DELAY_MARGIN / 60.0    # ... as the time the host adds to an ask that came as a time


def ls_margin(fps):
    """LS_DELAY_MARGIN's 50 ms at 60 runs a second, in whole runs at this rate (a 17-run game: 1, not 3 x 59 ms);
    3 while the rate is unknown."""
    if fps <= 0:
        return LS_DELAY_MARGIN
    return int(math.ceil(LS_DELAY_MARGIN * min(fps, 60.0) / 60.0 - 1e-9))


LS_RATE_FPS = (15.0, 60.0)     # a step rate is within these (Burning Rangers' ~17 runs a second counts at 17)
LS_RATE_SNAP = 0.08            # a runs/s this near 60, 30 or 20 is that rate
LS_RATE_NEAR = 0.15            # two seconds this near agree; a rate held moves only to one further off than this


def ls_step_rate(fps):
    """The step rate a measured runs/s stands for: 60, 30 or 20 when near one, else itself within LS_RATE_FPS; 60
    while it is unknown."""
    if fps <= 0:
        return 60.0
    for k in (60.0, 30.0, 20.0):
        if abs(fps - k) <= LS_RATE_SNAP * k:
            return k
    return min(max(fps, LS_RATE_FPS[0]), LS_RATE_FPS[1])


def ls_rate_near(a, b):
    return abs(a - b) <= LS_RATE_NEAR * max(a, b)


def ls_rate_up(fps):
    """The next of 60, 30 and 20 at or above a runs/s: what a second that read faster than the rate held may be."""
    return 60.0 if fps > 30.0 * (1 + LS_RATE_SNAP) else 30.0 if fps > 20.0 * (1 + LS_RATE_SNAP) else 20.0


LS_LOOP_S = 10.0            # the loop samples an ask is a quantile of: the last this long of runs
LS_LOWER_S = 5.0            # every console's LEAD (and stall share) is watched this long before a lowering
LS_FLOOR_S = 30.0           # a console's ask is a floor under any lowering until this long after its wait


def ls_runs(seconds, rate):
    """Runs in this many seconds at this step rate: every adaptive window is a time, never a run count."""
    return max(1, int(round(seconds * rate)))


def ls_hold_runs(secs, rate, rate0, ask, cap):
    """The runs that keep a delay of secs at a new step rate (rate0: the old); onto a faster screen no more than ask."""
    want = int(math.ceil(secs * rate - 1e-9))
    if rate > rate0 and ask is not None:
        want = min(want, ask)
    return min(max(want, LS_DELAY_MIN), max(cap, LS_DELAY_MIN))


LS_RTT_STALE_S = 10.0       # a wait this long after the last: the round trip restarts from the lower of the two
LS_SPIKE_X = 1.5            # a wait's round trip past this many times the line's is a spike ...
LS_SPIKE_S = 1.0            # ... until waits that slow have gone on this long (gaps under it): then the line is slow
LS_LOOP_RUNS = 600          # a seat's loop: its last LS_LOOP_S of bundles' times from its pad in to the bundle back
                            # (the most kept: 60 runs a second) ...
LS_LOOP_Q = 0.95            # ... this share of them, plus its modem's round trip
LS_DELAY_MIN = 2
LS_LOWER_RUNS = 300         # LS_LOWER_S at 60 runs a second (the lab's paint test); a session counts LS_LOWER_S
                            # at its own step rate (ls_runs), as LS_FLOOR_RUNS is LS_FLOOR_S
LS_LOWER_SPARE = 1          # bundles past the one it plays that the fewest-held console keeps after a lowering
LS_LOWER_BACKOFF_S = (10.0, 80.0)  # no lowering this long after one was put back; doubles, and resets once one held
LS_PACE_STALLS = 0.02       # stalled on at most this share of the last LS_LOWER_S of runs: the console sets the pace;
                            # one that stalls more beside it is faster than the session and does not move the delay ...
LS_PACE_LAST = 0.5          # ... unless the host waited on its pad (the last one in) on this share of its stalls or
                            # more: then its stalls are its own line's (a delay under its loop), and it sets the pace too
LS_PACE_LAST_KEEP = 1.0     # one counted faster stays so until the host waits on it on this share of its stalls: at its
                            # floor (its loop) a faster console is late, and last in, on its loop's tail (#34)
LS_FLOOR_RUNS = 1800        # a console's ask (its loop) is a floor under any lowering until this many runs after the
                            # wait it was measured on (an ask is only remeasured on a wait: a slow spell's must lapse)
LS_SLOW_SAMPLES = 3         # round trips in a row past LS_SLOW_RTT before a line counts as slow (one is a host stall)
LS_FAST_SAMPLES = 5         # ... and in a row under LS_FAST_RTT before it counts as fast again
DM_ADAPTIVE, DM_FIXED, DM_BREAKS, DM_EDGE = 0, 1, 2, 3   # the room's input delay mode (the lockstep host acts on it)
DELAY_MODES = ("adaptive", "fixed", "breaks", "edge")
DELAY_WORDS = ("Adaptive", "Fixed", "At breaks", "Per player")     # as the Saturn shows them
LIVE_FIXED_MAX = LS_QUEUE2 - 2   # the page's live fixed N, at most (a v2 hook's queue less 2)
FIX_FRAMES = range(6, 21)    # Fixed at a number the room's host chooses
LS_FIX_MIN_S, LS_FIX_MAX_S = 10.0, 60.0     # fixed: measured at least / at most this long from bundle 0, then frozen
LS_BREAK_RUNS = 60          # breaks: a change waits for this many bundles in a row equal to the last, or a sync point
LS_UPK = 5                  # a v2 hook sends an unchanged pad every LS_UPK runs: the host learns it that much later
LS_START_S = 0.5
LS_KEEP = 256               # bundles kept for go-back and late seats
LS_FAR = LS_KEEP + 64       # a watcher that lacks a bundle this old can never get it: back to the room
LS_BEHIND_S = 2.0           # a console further behind the game than this is given no port: everyone would wait for it
LS_BUNDLE_FPS = 120.0       # the host bundles at most this many frames a second (a game steps at most 60) ...
LS_BUNDLE_BURST = 128       # ... and at most this many at once: under LS_KEEP, or a seat loses frames for good
LS_IN_S = 300.0             # a peer's pads and turns past this many datagrams a second (and at once) are as lost ones
LS_EMPTY_S = 5.0            # every player gone: a watcher may be given a port this long, then the game is over
LS_HANDOVER_S = 30.0        # ... the players still here, but the room's host took every port from them
UDP_READS = 64              # datagrams read before our Saturn, the page and the timers have their turn
LS_REPORT_S = 10.0
LS_CHECKS_KEEP = 64         # checks (run % 4 == 0) a feed holds until they are passed on
EDGE_CHECKS = 1             # D_LS_EDGE's tail: a seat's checks to the host, or the host's word of what it has of them
EDGE_CHECKS_S = 0.1         # ... unacknowledged ones go again this often
EDGE_STALL_S = 2.0          # --sync edge: a release that waits this long says which frame and seats
EDGE_DROP_LOG_S = 10.0      # ... a D_LS_EDGE PerPlayer.on_pads drops: logged at most this often per sender, the rest counted
LS_DIGEST_EVERY = 600       # frames: each helper logs a digest of every bundle so far, to compare across seats
EDGE_Q = 0.995              # --sync edge (#20): the delay is this quantile of a press's whole path (R11, A2)
EDGE_FIELD_S = 1 / 59.825   # ... in the Saturn's measured fields (S0FF11EF: ~1,916 ppm slow of the nominal 59.94 Hz)
EDGE_WINDOW_S = 60.0        # ... over the last this many seconds, re-evaluated this often
EDGE_AHEAD = 60             # ... a change lands this many runs past the run it was decided at (every helper hears it)
EDGE_RATE_STEP = 1.25       # ... a speed this many times another is another screen's; less is a steady one's wobble
EDGE_LEND_REST_S = (30.0, 240.0)    # ... a raise for a fast second that was taken back: no other for this long; twice
                            # as long each time, until the speed does change
EDGE_ODD_S = 0.05           # ... a leg's one sample this far past 1.5 times the next longest is left out of its path
EDGE_CATCH_RUNS = 60        # ... a lowering skips only pads equal to the one before, for at most this many frames
EDGE_EASE = 3               # ... with a stick in the pad: one run played twice, or left out, in this many frames at most
EDGE_LOWER_QUIET = 300      # ... a lowering, one field at a time, only this many runs after the last raise
EDGE_BIN_S = 0.001          # ... the path's legs are summed as histograms this fine
EDGE_SEAT_CAP = 2           # ... no seat's delay more than this over the median seat's (R11 15:32Z)
EDGE_MIN_SAMPLES = 30       # ... a seat's budget is unknown (its delay kept) with fewer modem round trips in the window
EDGE_LOWER_SAMPLES = 200    # ... and asks no lowering with fewer than this (1 / (1 - EDGE_Q): a thinner tail understates)
EDGE_DELAY_MAX = 60         # ... a schedule entry's delay, at most (a session file's cap)
EDGE_DROP = 0xFF            # ... a schedule entry's delay: its seat plays as an idle pad from the entry's frame
EDGE_PORT = 0x80            # ... a schedule entry's seat byte with this bit: its port plays source `delay` from the frame
EDGE_NO_SRC = 0xFF          # ... such an entry's source: the port plays an idle pad
EDGE_NO_BUDGET = 0xFFFF     # ... D_LS_EDGE's budget: not known
EDGE_BODY = 1100            # ... D_LS_EDGE's body, bytes: with its tail (at most 261) it goes unsplit, and fits recvfrom's 2048
EDGE_NEAR = 30              # ... a watcher that lacks this many pads more than every player gets a datagram of its own
EDGE_WATCH_FAR = 1200       # ... and one this many frames behind the game goes back to the room
EDGE_FAR = 600              # ... a pad this many frames past our horizon is not kept (its sender repeats what we lack)
EDGE_SCHED_MAX = 0xFFFF     # ... schedule entries a helper holds: as many as D_LS_EDGE's 16-bit count can name
EDGE_FIRST_S = 0.5          # Per player (edge v2): the first evaluation this soon, then every EDGE_V2_STEP_S
EDGE_V2_STEP_S = 1.0
EDGE_MARGIN_S = EDGE_FIELD_S    # Per player: a seat's budget is its path and this much more
EDGE_START_S = 0.19         # Per player: a seat's path until its line is known (12 runs at 60: a modem's), or its last one's
EDGE_FAST_RUNS = 12         # ... a faster screen shows in this many runs in a row
EDGE_PAUSE_S = 0.25         # ... no run for this long: the next screen may be a faster one
EDGE_PICTURE_S = 0.012      # ... a wait this long costs a picture
EDGE_BACK_WAITS = 3         # ... this many waits in the EDGE_BACK_S after a lowering take it back, for EDGE_BACK_HOLD_S,
EDGE_BACK_S = 20.0          # each time twice as long, at most the second
EDGE_BACK_HOLD_S = (120.0, 960.0)
EDGE_MORE = 4               # ... this many runs over its path at most, each for this long waited in 10 s (3 pictures)
EDGE_MORE_WAITED_S = 0.05
EDGE_MORE_HOLD_S = (60.0, 960.0)    # ... and for this long after the last such wait, as above
EDGE_CUT_S = 0.15           # Per player: a helper that lacks another seat's pads this long gets them from the host
EDGE_VIA_S = (1.0, 8.0, 120.0)      # ... for this long at first, then this long, each time twice as long, at most this
EDGE_VIA_RAISE_S = 60.0     # ... and that seat's delay covers the way round until this long after
EDGE_VIA_PADS = 64          # ... at most this many of a seat's pads at once: past the horizon nobody plays any
EDGE_PATH_KEEP_S = 600.0    # ... a seat's last budget starts its next session (as host) within this long
EDGE_V2 = dict(edge_cap=20, edge_window=20.0, edge_hold=10.0)  # ... ask cap (fields), sample window and lowering hold (s)
LS_STALL, LS_VALID = 0x80, 0x40     # up-packet info bits; aux in the low 6 bits, by run % 4
LS_AUX = ("hash", "stalls", "drops", "rx_bad")
LS_CAP_PARTS = 0x01         # info without LS_VALID (a wait's packets): the hook's check comes in parts (lsnet LS_PARTS)
LS_CAP_READ2 = 0x02         # ... the hook reads its FIFO twice a field (lsnet LS_READ2): its window is LS_FIFO_WIN2_S
LS_PARTS = ("state", "fpf", "fields", "cd")     # ... the check at run r is part (r >> 2) & 3
LS_CAP_PROBE = 0x04         # ... and run % 8 == 6 carries its lag probe's age, not drops (lsnet LS_LAG_PROBE builds)
LS_CAP_TURN = 0x08          # ... and run % 4 == 2 carries a bit per player competing now, run % 8 == 7 the drops
LS_CAP_PLACE = 0x20         # ... and it takes the seat its console plays now (lsnet LS_PLACE): LsFeed.place
LS_CAP_ENDED = 0x10         # ... and at this run its game ended its turn inside a LOCAL: it plays none alone from it
LS_HINTS = ("cd",)          # parts that may differ in a game that has not split: counted apart, never a desync
# a pad no D-pad can press: the console waits at one of its game's sync points (a transport hook sends none)
LS_SYNC = {1: 0xFF, 2: 0xFFFF, 4: 0xFFFFFFFF, LS_TRANSPORT: (1 << 96) - 1}
LS_LEAVE_PAD = {1: 0x0F, 2: 0x0F00, 4: 0x0F000000}  # Start A C B: our player's leave (lsnet LS_LEAVE)
# no console in this seat at the start: no pad
LS_ABSENT = {1: 0xFE, 2: 0xFFFE, 4: 0xFFFFFFFE, LS_TRANSPORT: (1 << 96) - 2}
LS_SESSION_FILE = "sbhelper_session.json"
STATUS_FILE = "sbhelper_status.json"   # idle / in call / in game, for the service's updater
START_LOAD_S = 60.0         # a room's host is asked what to do about the consoles not loaded by then
START_SAVE_BPS = 400.0      # ... and this much later: the shared save's bytes, up and down, a little under a modem's pace
START_EXPIRE_S = 300.0      # a room's start that never reaches play is cancelled
START_COUNT_S = 5.0         # a room's Start counts down this long before the load starts, whoever hosts
LS_PENDING_S = 20.0         # a START our Saturn never took: the session ends (counted from its last save frame, #20)
LS_SAVE_START_S = 150.0     # ... nor GOt to while its save went up and came down: the session ends. VF2's 11,468 bytes
                            # took 24 s up over a 14,400-baud modem (2.1 ms a byte); SAVE_MAX both ways is 52 s, and
                            # with LS_PENDING_S after it 72 s: this is twice that
LS_BOOT_RETRY_S = 30.0      # our Saturn said GO and its game sent no run in this long: load its disc again, once
LS_NO_SHOW_S = 90.0         # host: a seat with no first run whose console showed no life this long plays as an idle pad
LS_HEALTH_S = 2.0
LS_UNKNOWN = 0xFFFF
SAVE_MAX = 36 + 0x3000     # a disc's shared save (SBL BupDir, 36 bytes, then the data); the switchboard's g_save
SAVE_PIECE = 100            # bytes of it per SAVE frame to the Saturn: a disc's sbc_save_get keeps no more (sbc.c)
SAVE_PIECE_MAX = 126 - 5    # ... or what its SAVE? asks for, up to a frame's body (sbframe.h SB_MAX_BODY) less SAVE's head
SAVE_Z_HEAD = 11            # SAVE_Z's body before its piece: has u8, total u16, crc u32, packed u16, off u16
SAVE_COPY_MIN = 4           # the packed form's shortest copy (sb/savepack.h describes it)
SAVE_LOOKS = 8              # earlier places save_pack tries for each copy
SAVES_KEPT = 4              # games whose last save from our Saturn is kept, for its next SAVE_HAVE
LS_SAVE_PIECE = 512         # per D_LS_SAVE datagram
LS_NO_SAVE = 0xFFFF         # LS_START: this host has no shared save for the session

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
NEWS_DISC = 28              # ... a line this long fits a game disc's room screen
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
K_RELAY, K_LOCKSTEP = 1, 2
# seats by title (any title containing the key); every other game: two seats through the relay
ROOM_GAMES = (("SATURN BOMBERMAN", 10, K_LOCKSTEP, 1, 6), ("GUARDIAN HEROES", 6, K_LOCKSTEP, 2, 6),
              ("FIGHTERS MEGAMIX", 2, K_LOCKSTEP, 2, 6), ("DIE HARD ARCADE", 2, K_LOCKSTEP, 2, 6),
              ("DEATH TANK ZWEI", 7, K_LOCKSTEP, 2, 6), ("WINTER HEAT", 4, K_LOCKSTEP, 2, 6),
              ("FIGHTING VIPERS", 2, K_LOCKSTEP, 2, 6), ("VIRTUA FIGHTER 2", 2, K_LOCKSTEP, 2, 6),
              ("KERIOTOSSE", 4, K_LOCKSTEP, 2, 6),
              ("WARCRAFT II", 2, K_LOCKSTEP, LS_TRANSPORT, 6),   # a transport slot, not a pad
              ("GUNGRIFFON II 2P", 2, K_LOCKSTEP, 2, 6),  # Aether's; G5's own title is the relay disc
              ("THREE DIRTY DWARVES", 3, K_LOCKSTEP, 2, 6),
              ("RADIANT SILVERGUN", 2, K_LOCKSTEP, 2, 6),
              ("BATSUGUN", 2, K_LOCKSTEP, 2, 6), ("BATTLE GAREGGA", 2, K_LOCKSTEP, 2, 6),
              ("GUARDIAN FORCE", 2, K_LOCKSTEP, 2, 6),
              ("DODONPACHI", 2, K_LOCKSTEP, 2, 6),
              ("FIRE PRO WRESTLING S", 6, K_LOCKSTEP, 2, 6),  # the six-player tap, one player per console
              ("THE LEGEND OF OASIS", 2, K_LOCKSTEP, 2, 6),
              ("CHO ANIKI", 2, K_LOCKSTEP, 2, 6),
              ("COTTON BOOMERANG", 2, K_LOCKSTEP, 2, 6),
              ("STREET FIGHTER ALPHA", 2, K_LOCKSTEP, 2, 6),
              ("BLAST CHAMBER", 4, K_LOCKSTEP, 2, 6),  # the four-player tap, one player per console
              ("DECATHLETE", 2, K_LOCKSTEP, 2, 6),
              ("SEGA RALLY CHAMP. PLUS", 4, K_LOCKSTEP, 4, 6),    # the button word, then a 3D pad's wheel and pedals
              ("DAYTONA USA CE", 2, K_LOCKSTEP, 4, 6),
              ("VIRTUAL-ON", 2, K_LOCKSTEP, 2, 6),
              ("PUZZLE BOBBLE 3", 2, K_LOCKSTEP, 2, 6),
              ("VIRTUA FIGHTER REMIX", 2, K_LOCKSTEP, 2, 6),
              ("PUYO PUYO SUN", 2, K_LOCKSTEP, 2, 6),
              ("SEGA WORLDWIDE SOCCER 98", 4, K_LOCKSTEP, 2, 6),
              ("SHADOWS OF THE TUSK", 2, K_LOCKSTEP, 2, 6),
              ("BURNING RANGERS", 2, K_LOCKSTEP, 2, 6),  # co-op and Versus, one player per console
              ("SONIC R", 5, K_LOCKSTEP, 2, 6),
              ("NIGHTS INTO DREAMS", 2, K_LOCKSTEP, 4, 6),
              ("MANX TT SUPERBIKE", 2, K_LOCKSTEP, 4, 6),
              ("STREET RACER EXTRA", 8, K_LOCKSTEP, 2, 6),    # one player per console, each with a full screen
              ("VIRTUA RACING", 2, K_LOCKSTEP, 4, 6),
              ("SUPER PUZZLE FIGHTER II", 2, K_LOCKSTEP, 2, 6),
              ("SEXY PARODIUS", 2, K_LOCKSTEP, 2, 6),
              ("SALAMANDER DELUXE PACK", 2, K_LOCKSTEP, 2, 6),
              ("ELEVATOR ACTION RETURNS", 2, K_LOCKSTEP, 2, 6),
              ("DUKE NUKEM 3D", 2, K_LOCKSTEP, 4, 6),     # the pad, then the rest of the game's own packet
              ("ASTAL", 2, K_LOCKSTEP, 2, 6))  # the second player flies the bird
ROOM_NO_STICK = ("DUKE NUKEM 3D",)         # four bytes a pad, but the lower two are no stick
# input delay a game always plays at from its first frame, whatever the room's mode (games.json fixed_delay)
# what a game needs beside its disc (games.json "needs"): "ram4", the 4 MB RAM cartridge
ROOM_NEEDS = {"X-MEN VS STREET FIGHTER": "ram4"}
# the delay choice a room starts a game with; every other game: Adaptive. Winter Heat and DecAthlete need that one for the
# player whose turn it is (OwnTurn), WarCraft II's pads are its own protocol
ROOM_DEFAULT_DELAY = {"SEGA RALLY CHAMP. PLUS": DM_EDGE}
GAME_FIXED_DELAY = {"WINTER HEAT": 7}       # --game-delay: these games keep this delay whatever the room's mode
ROOM_FIXED_DELAY = {}
ROOM_GAME_MEMBERS = {"WARCRAFT II": 12}     # its pads are 12 bytes: a small helper has no memory for more of them
# the lockstep discs by match id (games.json; test_manifest keeps them equal)
ROOM_GAME_IDS = {0x20EB4DDD: "SATURN BOMBERMAN", 0xE7558C56: "GUARDIAN HEROES", 0x99C1ECA1: "FIGHTERS MEGAMIX",
                 0xFE60B651: "DIE HARD ARCADE", 0xF3088D4F: "DEATH TANK ZWEI", 0x5AD43FB7: "WINTER HEAT",
                 0x06AAC79E: "WINTER HEAT",
                 0xC1D6678E: "KERIOTOSSE", 0x0B92CDD7: "WARCRAFT II",
                 0x402C9A54: "BATSUGUN", 0x3E7A892F: "BATTLE GAREGGA",
                 0x0630E1E1: "GUARDIAN FORCE",
                 0xA278D664: "DODONPACHI",
                 0x0C542E8C: "FIGHTING VIPERS", 0x6D6A0788: "VIRTUA FIGHTER 2", 0xD9B290D9: "RADIANT SILVERGUN",
                 0x427EBFAF: "FIRE PRO WRESTLING S", 0x9CC23CB8: "THREE DIRTY DWARVES",
                 0xE4225CD8: "THE LEGEND OF OASIS",
                 0x11659EE9: "CHO ANIKI", 0x1CD04323: "COTTON BOOMERANG", 0xE074E35A: "STREET FIGHTER ALPHA", 0x3444CE4A: "BLAST CHAMBER",
                 0xF1B4D0BA: "BURNING RANGERS", 0x9CD26307: "BURNING RANGERS",
                 0xD3F6BC28: "BURNING RANGERS", 0x91E8401E: "BURNING RANGERS",
                 # our own boot chain's discs (the ids above stay for the copies made before)
                 0x5BF4342C: "SATURN BOMBERMAN", 0xDADF336C: "GUARDIAN HEROES", 0x7F0954BB: "FIGHTERS MEGAMIX",
                 0xA18DD9A0: "DIE HARD ARCADE", 0x0D4305F8: "DEATH TANK ZWEI", 0x7CF192AF: "WINTER HEAT",
                 0xCBA4B7E8: "KERIOTOSSE", 0x8548D934: "WARCRAFT II", 0x68829BD4: "BATTLE GAREGGA",
                 0x58FBEE40: "GUARDIAN FORCE", 0xC3526ED5: "DODONPACHI", 0xF9E61558: "FIGHTING VIPERS",
                 0x5ADBBDFC: "VIRTUA FIGHTER 2", 0x2F485194: "RADIANT SILVERGUN", 0x80D7C191: "FIRE PRO WRESTLING S",
                 0xA9F6DEF5: "THREE DIRTY DWARVES", 0x6CF78591: "THE LEGEND OF OASIS", 0xB859CF10: "CHO ANIKI",
                 0x69DDBB6B: "COTTON BOOMERANG", 0x771969F1: "STREET FIGHTER ALPHA", 0xC77094DA: "BLAST CHAMBER",
                 0x2269DA27: "BURNING RANGERS",
                 # rebuilt so that no retail file the old-bytes scanner flags is written (the ids above stay listed)
                 0xE788512B: "KERIOTOSSE", 0xF90BDF8B: "THREE DIRTY DWARVES",
                 # the retail disc, its own network mode on LikeAGFeld's glue (no classic build, no retail file written)
                 0x09B28CF7: "WARCRAFT II",
                 # the retail disc, its library neither patched nor loaded
                 0x3C247F6C: "SATURN BOMBERMAN",
                 # v0.6: v0.5's fixes (91E8401E) on our own boot chain (2269DA27)
                 0xFAEFA57E: "BURNING RANGERS",
                 # mkonline.py NEXT_IDS: the shared room program and lsnet.h changed under every game (the ids above stay)
                 0x891AC2A5: "SATURN BOMBERMAN", 0xC3E6AFEA: "GUARDIAN HEROES", 0x39CE2DDA: "FIGHTERS MEGAMIX",
                 0x342BC13B: "DIE HARD ARCADE", 0x038016A5: "DEATH TANK ZWEI", 0xC8377E6E: "WINTER HEAT",
                 0xD02A72D3: "KERIOTOSSE", 0xAA8B266E: "WARCRAFT II", 0xFB60C5EE: "BATTLE GAREGGA",
                 0x3B4B7757: "GUARDIAN FORCE", 0x59DAEF15: "DODONPACHI", 0x3A4F6FA5: "FIGHTING VIPERS",
                 0xD919D43A: "VIRTUA FIGHTER 2", 0x22AE9B9A: "RADIANT SILVERGUN", 0x515AC1B2: "FIRE PRO WRESTLING S",
                 0x743F4586: "THREE DIRTY DWARVES", 0x9E1A2E02: "THREE DIRTY DWARVES", 0x53E27A7C: "THE LEGEND OF OASIS", 0x495F9E49: "CHO ANIKI",
                 0x89005BE5: "COTTON BOOMERANG", 0x651F877C: "STREET FIGHTER ALPHA", 0x36C0EFDC: "BLAST CHAMBER",
                 0x12799C81: "BURNING RANGERS", 0xC0392131: "BURNING RANGERS",
                 # the games whose hook changed after that
                 0x3BA70E21: "SATURN BOMBERMAN", 0xB6B75AE1: "STREET FIGHTER ALPHA",
                 0x0CF41175: "THE LEGEND OF OASIS", 0xE80DA35D: "FIRE PRO WRESTLING S",
                 0x51C94A11: "BLAST CHAMBER",
                 0x300E33BE: "RADIANT SILVERGUN",
                 # both consoles' games stay equal whatever their processors' and drives' timing
                 0xFD74A9D3: "FIGHTERS MEGAMIX", 0x56E4E852: "FIGHTING VIPERS", 0x991AD689: "VIRTUA FIGHTER 2",
                 0x3FCA5FFB: "GUARDIAN HEROES", 0xFB760DF2: "DODONPACHI",
                 0x36E71D08: "SATURN BOMBERMAN", 0x8008874B: "DECATHLETE", 0x057E7EEF: "DECATHLETE",
                 0xF9CEEDE8: "SEGA RALLY CHAMP. PLUS", 0x19DA08F9: "SEGA RALLY CHAMP. PLUS",
                 0x9EE6F8F9: "SEGA RALLY CHAMP. PLUS", 0x4B57DD4E: "SEGA RALLY CHAMP. PLUS", 0x6001E306: "SEGA RALLY CHAMP. PLUS", 0x77759515: "SEGA RALLY CHAMP. PLUS",
                 0x116389BA: "DAYTONA USA CE", 0x9E374B4A: "DAYTONA USA CE",
                 0xAE90C495: "VIRTUAL-ON", 0xE6B04577: "VIRTUAL-ON",
                 0xDF74226B: "BATTLE GAREGGA", 0xF174B014: "BURNING RANGERS",
                 # mkonline.py ADAPTER_IDS: the discs for both modems, not in the feed yet
                 0xA3215DBE: "SATURN BOMBERMAN", 0x1D3B04CE: "COTTON BOOMERANG", 0xA22C6474: "DODONPACHI",
                 0x14478C47: "FIRE PRO WRESTLING S", 0x300C1E27: "BATTLE GAREGGA", 0x14071EF0: "DECATHLETE",
                 0xB2F55A26: "FIGHTING VIPERS", 0x0DD9E9EB: "GUARDIAN FORCE", 0xBA602E22: "RADIANT SILVERGUN",
                 0xC3C07C4B: "CHO ANIKI", 0x72081C65: "DIE HARD ARCADE", 0x07EB393A: "MANX TT SUPERBIKE",
                 0xA4A436D2: "NIGHTS INTO DREAMS", 0xF82EA952: "STREET FIGHTER ALPHA", 0x87D0D60E: "STREET RACER EXTRA",
                 0xCCEC903A: "VIRTUA RACING", 0x3A56EEB9: "SUPER PUZZLE FIGHTER II", 0x7A155013: "SEXY PARODIUS",
                 0x4DBC011E: "SALAMANDER DELUXE PACK", 0x6A53A0C3: "BATSUGUN", 0x5DC721CE: "ELEVATOR ACTION RETURNS",
                 0xD3886429: "BLAST CHAMBER", 0x35D0E4A3: "FIGHTERS MEGAMIX", 0xD00E85D1: "SEGA RALLY CHAMP. PLUS",
                 0xC2596FFE: "VIRTUA FIGHTER 2", 0xFA6315FF: "VIRTUAL-ON", 0x7D2AEB53: "WINTER HEAT",
                 0x1EC6F407: "DEATH TANK ZWEI", 0x44E8334D: "DUKE NUKEM 3D", 0xEFFEF4D1: "ASTAL",
                 0xA20FF819: "BURNING RANGERS", 0xEF512B0B: "BURNING RANGERS", 0xA154E673: "GUARDIAN HEROES", 0xAA3A761B: "KERIOTOSSE",
                 0xF38A5D3D: "THE LEGEND OF OASIS", 0x5C4D407D: "SONIC R", 0x69E5D321: "THREE DIRTY DWARVES",
                 0xBD880F64: "WARCRAFT II", 0x1B967B86: "DAYTONA USA CE", 0x0921374F: "PUYO PUYO SUN", 0x9E8F6AD0: "PUZZLE BOBBLE 3",
                 0x0D846B42: "SHADOWS OF THE TUSK", 0x33922FB6: "VIRTUA FIGHTER REMIX", 0x2F70EA07: "SEGA WORLDWIDE SOCCER 98",
                 # new games, not in the feed yet
                 0x3B09E3F1: "ASTAL", 0xE793BA00: "ASTAL", 0x3155C7D5: "DUKE NUKEM 3D", 0xAF9B9A41: "DUKE NUKEM 3D", 0x97D81060: "SONIC R", 0x824C4DCA: "SONIC R", 0x1A85B79A: "NIGHTS INTO DREAMS", 0xF64DBC6E: "NIGHTS INTO DREAMS", 0x2396A42F: "MANX TT SUPERBIKE", 0x8F7C4442: "MANX TT SUPERBIKE", 0xACC84B4C: "STREET RACER EXTRA", 0xC38E1058: "STREET RACER EXTRA",
                 0x54511DA7: "VIRTUA RACING",
                 0x4E1F8A33: "SUPER PUZZLE FIGHTER II",
                 0x75161DBC: "SEXY PARODIUS",
                 0x97EB05B8: "SALAMANDER DELUXE PACK",
                 0x05BBECC6: "BATSUGUN",
                 0xD1FF0866: "ELEVATOR ACTION RETURNS",
                 0x61B4B7F1: "PUZZLE BOBBLE 3",
                 0x85EC2AEC: "VIRTUA FIGHTER REMIX",
                 0x14EC1AFB: "PUYO PUYO SUN",
                 0x835BB211: "SEGA WORLDWIDE SOCCER 98", 0xC3199A15: "SEGA WORLDWIDE SOCCER 98",
                 0x1FBA7B8E: "SHADOWS OF THE TUSK"}
# a disc whose pads are wider than its title's row (the same title, a later wire): by match id. Burning Rangers' analog
# discs (the button word, then the 3D pad's stick): 9CD26307 (v0.3), D3F6BC28 (v0.4), 91E8401E (v0.5), 2269DA27 (our own
# boot chain), FAEFA57E (v0.6) and 12799C81 and C0392131 (its next two); F1B4D0BA, the disc before them, keeps its row's 2 bytes
ROOM_ID_PAD = {0x9CD26307: 4, 0xD3F6BC28: 4, 0x91E8401E: 4, 0x2269DA27: 4, 0xFAEFA57E: 4, 0x12799C81: 4, 0xC0392131: 4}
ROOM_ID_PAD[0xEF512B0B] = 4             # the same game's disc for both modems
ROOM_ID_PAD.update({0xF174B014: 4, 0xA20FF819: 4})    # both again: player 2 comes up beside player 1 at a mission's start
# discs made before their game took more players: Worldwide Soccer 98's, Sega Rally's
ROOM_ID_SEATS = {0x835BB211: 2, 0x19DA08F9: 2, 0x9EE6F8F9: 2, 0x4B57DD4E: 2, 0xF9CEEDE8: 2}
# titles a relay disc also carries (the classic builds'): these games are known by their match id alone
ROOM_ID_ONLY = ("DIE HARD ARCADE", "WINTER HEAT", "KERIOTOSSE", "WARCRAFT II", "THREE DIRTY DWARVES", "DECATHLETE",
                "SEGA RALLY CHAMP. PLUS", "DAYTONA USA CE", "VIRTUAL-ON", "PUZZLE BOBBLE 3", "VIRTUA FIGHTER REMIX", "PUYO PUYO SUN", "SEGA WORLDWIDE SOCCER 98", "SHADOWS OF THE TUSK")
# the relay discs by match id (games.json's and the retired ones; test_manifest compares): two seats each
RELAY_GAME_IDS = (0xEFE3800B, 0x3E91E365, 0xF32C55BD, 0xA456ABB8, 0x708F32FA, 0xF78CFE65, 0x267FF9B3, 0x1A0BE2FF,
                  0x871472C4)
# the room programs of each rebuilt game, oldest first: (its two disc checksums, the room program's id, newest / fine /
# retired, the game's version, the room program's). Written by online/tools/mkrooms.py from the feed, never by hand.
ROOM_PROGRAMS = {
    0x07EB393A: ((0x38B0104C, 0x536A1C06, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x0DD9E9EB: ((0x10B1416E, 0x54779662, 0x574A356C, "newest", "v0.12", "1.2"),),
    0x14071EF0: ((0x1FA261BA, 0x73293D97, 0x574A356C, "newest", "v0.11", "1.2"),),
    0x14478C47: ((0x42866A15, 0x4837A322, 0x574A356C, "newest", "v0.12", "1.2"),),
    0x1D3B04CE: ((0x9810598F, 0xE0F38E7F, 0x574A356C, "newest", "v0.11", "1.2"),),
    0x1EC6F407: ((0x9E449D24, 0xDDC4D0CA, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x300C1E27: ((0x8239523F, 0x8B93E665, 0x574A356C, "newest", "v0.14", "1.2"),),
    0x35D0E4A3: ((0x9228CB3E, 0xD4630691, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x3A56EEB9: ((0x6FFCE6C3, 0x891B1B39, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x44E8334D: ((0xEFCEC04A, 0x50EA4903, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x4DBC011E: ((0xF896B77B, 0x531B7BBF, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x5C4D407D: ((0x3C3BF4B5, 0x40DADBBB, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x5DC721CE: ((0xEEE764AF, 0x269A8F0C, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x69E5D321: ((0xC364B60D, 0xB39B747A, 0x574A356C, "newest", "v0.14", "1.2"),),
    0x6A53A0C3: ((0x9CC14CB9, 0x3BAE77EA, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x72081C65: ((0xE81637E4, 0xC44AB8C6, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x7A155013: ((0xF68CA4FA, 0x5D01683E, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x7D2AEB53: ((0x88B108A2, 0xE43A548F, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x87D0D60E: ((0xEE8A7E37, 0x9E75BC40, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xA154E673: ((0x958B8041, 0x7C079CD6, 0x574A356C, "newest", "v0.16", "1.2"),),
    0xA20FF819: ((0xDE8EE7EE, 0x8B701004, 0x574A356C, "newest", "v0.11", "1.2"),),
    0xA22C6474: ((0xC13314D4, 0xBE2EABDB, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xA3215DBE: ((0x2AD82594, 0xA1C1C07A, 0x574A356C, "newest", "v0.24", "1.2"),),
    0xA4A436D2: ((0x097E14F0, 0xA7D4D176, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xAA3A761B: ((0xC9BC0B9F, 0xEC9167AC, 0x574A356C, "newest", "v0.15", "1.2"),),
    0xB2F55A26: ((0xC70BD86D, 0x814015C2, 0x574A356C, "newest", "v0.14", "1.2"),),
    0xBA602E22: ((0x7A166907, 0x2612BD7F, 0x574A356C, "newest", "v0.16", "1.2"),),
    0xBD880F64: ((0x57894E58, 0x948871CA, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xC2596FFE: ((0xD4E718D8, 0x92ACD577, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xC3C07C4B: ((0x9B72B7AC, 0xA990492D, 0x574A356C, "newest", "v0.11", "1.2"),),
    0xCCEC903A: ((0xADCFEA74, 0x0A2DBC31, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xD00E85D1: ((0x437A6772, 0x2FF13B5F, 0x574A356C, "newest", "v0.12", "1.2"),),
    0xD3886429: ((0x77EB26A8, 0x332DF1A4, 0x574A356C, "newest", "v0.5", "1.2"),),
    0xEFFEF4D1: ((0x0459C775, 0x44F6BEDF, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xF38A5D3D: ((0xBAA9851F, 0x141A0F0C, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xF82EA952: ((0xEE022487, 0x9EFDE6F0, 0x574A356C, "newest", "v0.11", "1.2"),),
    0xFA6315FF: ((0x7A1A0E77, 0xD02C9B65, 0x574A356C, "newest", "v0.13", "1.2"),),
}
REQ_WAIT_S = 30.0           # a seat request the host has not answered is withdrawn and the guest told
RF_PRIVATE, RF_PLAYING, RF_MINE, RF_HOST, RF_INVITED, RF_CLOSED = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
M_NO_GAME, M_HOST, M_WANTS, M_DETACHED, M_LOST, M_OLD = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
M_LOADING, M_LOADED = 0x40, 0x80   # in the room's start: not on the game's disc yet / there
SEAT_NONE, SEAT_INVITED = 0xFF, 0xFE
RO_CREATE, RO_JOIN, RO_LEAVE, RO_INVITE, RO_ANSWER, RO_GAME = 1, 2, 3, 4, 5, 6
RO_PRIVATE, RO_SEAT, RO_REQUEST, RO_GRANT, RO_START, RO_DECIDE = 7, 8, 9, 10, 11, 12
RO_END, RO_KICK = 13, 14
RO_SWITCH = 15              # b: the game everyone switches to (0: restart the room's game)
RO_DELAY = 16               # a: the input delay mode (DM_*)
RO_WAIT, RO_UNWAIT = 17, 18  # a member not in a game seat joins / leaves the wait line
RO_READY, RO_UNREADY = 19, 20   # a member says it is ready (or not) for the next game; it only shows
RO_PINGS = 23               # a: the room's ping limit in 10 ms (PING_LIMITS), 0: none
PING_LIMITS = (0, 150, 200, 300)   # ms, the whole way between a player's Saturn and the host's
RO_DISC = 22                # a member's menu by itself, the room's game changed: its disc report (21: RO_DIAG elsewhere)
# after ROOM_DO's first 6 bytes on RO_DISC and these: status u8, match id u32, the disc's 64-byte stamp (0s: not read)
DISC_REPORT = 1 + 4 + 64
DISC_REPORT_OPS = (RO_JOIN, RO_GAME, RO_ANSWER, RO_SWITCH, RO_DISC)
# a disc report's status: read, no valid stamp, the card did not answer, not on the card; D_PICK's adds: its menu does not
# report, not reported yet, the disc was not its stamp when it loaded. PK_NONE: a helper that says nothing (never sent)
PK_OK, PK_NO_STAMP, PK_NO_CARD, PK_NO_GAME, PK_CANT, PK_WAIT, PK_BAD, PK_NONE = 0, 1, 2, 3, 4, 5, 6, 7
PICK_WAIT_S = 10.0          # a player on its menu has this long to say which disc it has once the room's game changed
OLD_HOST_ROOMS, OLD_HOST_S = 3, 2 * ROOM_S     # a host whose D_ROOMs come this often and long with no D_PICK is too old
PICK_MAX_S = START_LOAD_S   # ... and one who is not there yet this long
# why a member may not take a seat (RoomVersions.gate): not known yet; its disc is retired or older than the host's; the
# host's is; they differ; it was not its stamp; no valid stamp; no answer from the card; not on it; its menu cannot say;
# no answer; its helper is too old; the host's disc is not known; the host's helper is too old to check;
# over the room's ping limit; its Saturn lacks what the game needs (ROOM_NEEDS)
(G_BEHIND, G_HOST_BEHIND, G_OTHER, G_BAD, G_NO_STAMP, G_NO_CARD, G_NO_GAME, G_CANT, G_SILENT, G_OLD, G_NO_HOST,
 G_OLD_HOST, G_PING, G_RAM4), G_WAIT = range(1, 15), -1
# to a player on a menu, which may not say whether the cartridge is in; the game's disc does
CART_ON_MENU = ("This game needs the 4 MB cartridge. If yours is in, start the game's disc", "Have the 4 MB cartridge? Start its disc")
DEC_GO, DEC_WAIT, DEC_CANCEL = 1, 2, 3     # RO_DECIDE: consoles that did not load
PH_IDLE, PH_LOADING, PH_WAITING, PH_PLAYING = 0, 1, 2, 3   # a room's start: none, loading, the host decides, playing
RQ_JOIN, RQ_LEAVE, RQ_TAKE, RQ_DETACH, RQ_REQUEST, RQ_DECLINE = 1, 2, 3, 4, 5, 6
RQ_WAIT, RQ_UNWAIT = 7, 8
RQ_READY, RQ_UNREADY = 9, 10
RQ_CANNOT = 12              # our Saturn cannot load the start's game (a: the start's stamp, its low byte)
RQ_ASK = 11                 # is this room still yours? The room, or D_ROOM_NO: that an older host sends too, else nothing


log = logging.getLogger("sbhelper")


def crc16(data, crc=0xFFFF):
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection."""
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def encode(ftype, seq, body=b""):
    raw = bytes([len(body) + 2, ftype, seq & 0xFF]) + bytes(body)
    if not MIN_LEN <= raw[0] <= MAX_LEN:
        raise ValueError("body too long")
    c = crc16(raw)
    out = bytearray([SYNC])
    for b in raw + bytes([c >> 8, c & 0xFF]):
        if b in STUFFED:
            out += bytes([ESC, b ^ 0x20])
        else:
            out.append(b)
    return bytes(out)


class Decoder:
    """Stream to frames. A5 starts a frame anywhere; a raw 2B or a bad escape ends one."""

    def __init__(self):
        self.buf = None
        self.esc = False
        self.plus_run = 0
        self.stats = dict(frames=0, bad_crc=0, bad_len=0, aborted=0, garbage=0, escapes=0)

    def _abort(self):
        self.stats["aborted"] += 1
        self.buf = None
        self.esc = False

    def feed(self, data):
        out = []
        for b in data:
            if b == SYNC:
                if self.buf:
                    self._abort()
                self.buf = bytearray()
                self.esc = False
                self.plus_run = 0
                continue
            if self.buf is None:
                self.stats["garbage"] += 1
                self.plus_run = self.plus_run + 1 if b == PLUS else 0
                if self.plus_run == 3:
                    self.stats["escapes"] += 1
                    log.info("+++ from the Saturn (a hang-up follows)")
                continue
            if b == PLUS:
                self._abort()
                self.plus_run = 1
                continue
            if self.esc:
                self.esc = False
                b ^= 0x20
                if b not in STUFFED:
                    self._abort()
                    continue
            elif b == ESC:
                self.esc = True
                continue
            self.buf.append(b)
            if len(self.buf) == 1 and not MIN_LEN <= b <= MAX_LEN:
                self.stats["bad_len"] += 1
                self.buf = None
                continue
            if len(self.buf) == self.buf[0] + 3:
                raw, self.buf = bytes(self.buf), None
                if crc16(raw[:-2]) != (raw[-2] << 8 | raw[-1]):
                    self.stats["bad_crc"] += 1
                    continue
                self.stats["frames"] += 1
                out.append((raw[1], raw[2], raw[3:-2]))
        return out


IGR_DIAG_RE = re.compile(rb"IGR([123])((?: [0-9A-F]{8}){4,5}) ([0-9A-F]{2})\r\n")
IGR_GUARD, IGR_SEAL, IGR_FLD = 0x060003C0, 0xFFFFFFA5, 0x00200000
IGR_WHY = {0: "kept", 1: "not kept: no guard", 2: "not kept: the seal is broken"}


class IgrDiag:
    """The Saturn's in-game-reset reports (patches/common/igrdiag.h), raw text in any mode: IGR1 the switchboard at its
    start, IGR2 its launch, IGR3 the hook at a leave. feed() returns each checked report as one log line."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data
        out, end = [], 0
        for m in IGR_DIAG_RE.finditer(self.buf):
            end = m.end()
            line = igr_diag_line(m)
            if line:
                out.append(line)
        del self.buf[:end]
        if len(self.buf) > 128:
            del self.buf[:-64]
        return out


def igr_diag_line(m):
    """'IGR diag: ...' for a matched report, or None if its check fails or its kind has the wrong count."""
    head = m.group(0)[:-5]
    if sum(head) & 0xFF != int(m.group(3), 16):
        return None
    kind, v = int(m.group(1)), [int(x, 16) for x in m.group(2).split()]
    if len(v) != (5 if kind == 1 else 4):
        return None

    def guard(w):
        return "%08X (%s)" % (w, "guard" if w == IGR_GUARD else "NOT the guard")

    def seal(s):
        return "%08X (%s)" % (s, "sealed" if s == IGR_SEAL else "BROKEN")

    if kind == 1:
        front, why = v[4] >> 8, v[4] & 0xFF
        return "IGR diag: start front=%s execdmp=%s stub sum=%s first=%08X last=%08X -> %s" % (
            {0: "default", 1: "aether"}.get(front, "%X" % front), guard(v[0]), seal(v[1]), v[2], v[3],
            IGR_WHY.get(why, "why %X" % why))
    if kind == 2:
        cell = "igr_restore_ptr" if v[0] == v[2] else "launcher" if v[0] == IGR_FLD else "OTHER"
        return "IGR diag: launch cell=%08X (%s; igr_restore_ptr=%08X) execdmp=%s copy sum=%s" % (
            v[0], cell, v[2], guard(v[1]), seal(v[3]))
    return "IGR diag: leave execdmp=%s stub sum=%s first=%08X last=%08X" % (guard(v[0]), seal(v[1]), v[2], v[3])


class StuckReport:
    """The hook's freeze report (patches/common/lsnet.h ls_stuck): "IGR4 run pc sr pr word cc", sent by a vblank while
    the main loop does not move. take() is True for a read of nothing but its bytes (the caller then does not count the
    console as heard: a hung one must stay silent to the silence log); the checked ones are kept in `seen`."""

    FORM = b"IGR4" + b" xxxxxxxx" * 5 + b" xx\r\n"

    def __init__(self):
        self.buf = bytearray()
        self.seen = []                  # (run, pc, sr, pr, word) of each report, until taken

    def take(self, data):
        only = True
        for b in data:
            want = self.FORM[len(self.buf)]
            if not (b in b"0123456789ABCDEF" if want == 0x78 else b == want):
                self.buf.clear()        # cut off (the console went on), or never one
                if b != self.FORM[0]:
                    only = False
                    continue
            self.buf.append(b)
            if len(self.buf) == len(self.FORM):
                if sum(self.buf[:-5]) & 0xFF == int(self.buf[-4:-2], 16):
                    self.seen.append(tuple(int(x, 16) for x in self.buf[4:-5].split()))
                self.buf.clear()
        return only


DTE_RE = re.compile(rb"SB(DTE|ATI|RTT) ([\x20-\x2A\x2C-\x7E]{0,48}) ([0-9A-F]{2})\r\n")
DTE_SRC = {"M": "the setting", "A": "the modem's ATI0", "D": "default", "L": "the UART's latch", "C": "the card",
           "H": "no HELLO at 28800"}
MISTER_MODEM = "NetLink (MiSTer)"      # the MiSTer daemon's ATI0, the emulator kit's too
MISTER_CARD = "/media/fat"
DTE_BPS = 14400             # the serial line from a Saturn's modem while its console has not said (linkspeed.h)
DTE_CLOCK = 115200          # ... and what it says divides


class DteDiag:
    """The Saturn's reports of its serial line (linkspeed.h's SBDTE and SBATI), raw text in any mode. feed() returns
    each checked one as a log line; bps: the last said speed, 0 for none."""

    def __init__(self):
        self.buf = bytearray()
        self.bps = 0
        self.modem = ""                 # its modem's ATI0 text, from a dial
        self.rtt = 0                    # its POLLs' round trip on its own line, ms (linkrtt.h)

    def feed(self, data):
        self.buf += data
        out, end = [], 0
        for m in DTE_RE.finditer(self.buf):
            end = m.end()
            if sum(m.group(0)[:-5]) & 0xFF != int(m.group(3), 16):
                continue
            body = m.group(2).decode("ascii")
            if m.group(1) == b"ATI":
                self.modem = body
                out.append("modem: %r" % body)
                continue
            f = body.split(" ")
            if m.group(1) == b"RTT":
                if body.isdigit():
                    self.rtt = int(body)
                    out.append("its line: %d ms there and back" % self.rtt)
                continue
            if len(f) == 4 and f[0] in ("4", "8") and f[2].isdigit() and f[3].isdigit():
                self.bps = DTE_CLOCK // int(f[0])
                out.append("serial line: %d (%s), %s" % (
                    self.bps, DTE_SRC.get(f[1], f[1]),
                    "try %s" % f[2] if f[2] != "0" else "dialled here after %s fields" % f[3]))
        del self.buf[:end]
        if len(self.buf) > 128:
            del self.buf[:-64]
        return out


class SaturnLine:
    """The line to our own Saturn: a DreamPi's modem, a MiSTer, an emulator or an adapter. Only this part and SaturnCall
    know which; the rest asks here for its speed, round trip and kind, and hands over bytes. Who loads a disc is another
    matter: DiscLaunch, SaturnLoads."""

    def __init__(self):
        self.told_kind = CONN_UNKNOWN   # --connection: this helper's own word on how its Saturn is connected
        self.modem = ""                 # its modem's ATI0 text, as last said
        self.said_bps = 0               # its serial line, as our Saturn said it on this call (0: it did not)
        self.ms = 0                     # there and back, as it said on this call (0: it did not)
        self.keep_s = 0.0               # --keep-line: after LOADING or a return the call is kept this long (0: off)
        self.survives_reset = lambda: False     # the call stays up when our Saturn is reset (a MiSTer's does)
        # the Server's, while it runs:
        self.deliver = lambda data: False       # a classic game's bytes to our Saturn; whether they went out
        self.hangup = lambda: None              # its game sees carrier loss and redials
        self.drop = lambda why: None            # our Saturn was reset: end the call
        self.drain = lambda: None               # read what our Saturn sent that is still unread

    @property
    def bps(self):
        return self.said_bps or DTE_BPS

    @property
    def kind(self):
        """CONN_*, with CONN_FAST: --connection's word, else what its modem said."""
        kind = self.told_kind
        if not kind and self.modem:
            kind = (CONN_MODEM if self.modem != MISTER_MODEM else
                    CONN_MISTER if os.path.isdir(MISTER_CARD) else CONN_EMULATOR)
        return kind | (CONN_FAST if kind == CONN_MODEM and self.said_bps == 28800 else 0)

    def new_call(self):
        self.said_bps = self.ms = 0

    def heard(self, diag):
        """What our Saturn has said about its line on this call (a DteDiag)."""
        self.said_bps, self.modem, self.ms = diag.bps, diag.modem or self.modem, diag.rtt


def _lenstr(body, off, limit):
    """(bytes, next offset) for a len+bytes field, or (None, off) if it does not fit."""
    if off >= len(body) or body[off] > limit or off + 1 + body[off] > len(body):
        return None, off
    n = body[off]
    return bytes(body[off + 1:off + 1 + n]), off + 1 + n


def _pack_str(s, limit):
    b = s.encode("ascii", "replace")[:limit]
    return bytes([len(b)]) + b


def _ascii(raw):
    return raw.decode("ascii", "replace")


def _shown(raw):
    """A peer's text (a name, a title, news): printable ASCII, a ? for anything else. It is shown and logged."""
    return "".join(chr(c) if 0x20 <= c <= 0x7E else "?" for c in raw)


def _mac(key, *parts):
    return hmac.new(key, b"".join(parts), hashlib.sha256).digest()


def _helper_addr(addr):
    """False for an address no helper answers at: port 0, multicast, broadcast, unspecified."""
    try:
        ip = ipaddress.ip_address(addr[0])
    except ValueError:
        return False
    return 0 < addr[1] < 65536 and not (ip.is_multicast or ip.is_unspecified or ip.is_reserved)


def _port(v):
    """A UDP port as a state file has it, or 0 (none, or no port)."""
    return v if type(v) is int and 0 < v < 65536 else 0


def _private(ip):
    try:
        return ipaddress.ip_address(ip).is_private
    except ValueError:
        return False


def _lan(ip):
    """True for a home network's address: private, and not this host's own (127.x)."""
    try:
        ip = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback


def _global(ip):
    """True for an address of the internet itself: not a LAN's, and not a carrier's shared one (100.64.0.0/10)."""
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def ip12(ip):
    """The matchmaker's address form: 10.0.0.22 -> 0102396A42F2."""
    return "".join(x.zfill(3) for x in ip.split("."))


def ip_from12(s):
    return ".".join(str(int(s[i:i + 3])) for i in range(0, 12, 3))


# ---- STUN binding (RFC 5389), sent from the link socket so the mapping is the one peers reach ----

def stun_request(txid):
    return struct.pack(">HHI", 0x0001, 0, STUN_MAGIC) + txid


def stun_parse(data):
    """(txid, (ip, port)) for a binding success response, else None."""
    if len(data) < 20:
        return None
    mtype, mlen, cookie = struct.unpack(">HHI", data[:8])
    if mtype != 0x0101 or cookie != STUN_MAGIC or 20 + mlen > len(data):
        return None
    txid, off, mapped = data[8:20], 20, None
    while off + 4 <= 20 + mlen:
        at, al = struct.unpack(">HH", data[off:off + 4])
        val = data[off + 4:off + 4 + al]
        if at == 0x0020 and len(val) >= 8 and val[1] == 1:
            port = struct.unpack(">H", val[2:4])[0] ^ (STUN_MAGIC >> 16)
            ip = bytes(a ^ b for a, b in zip(val[4:8], struct.pack(">I", STUN_MAGIC)))
            return txid, (socket.inet_ntoa(ip), port)
        if at == 0x0001 and len(val) >= 8 and val[1] == 1:
            mapped = (socket.inet_ntoa(val[4:8]), struct.unpack(">H", val[2:4])[0])
        off += 4 + ((al + 3) & ~3)
    return (txid, mapped) if mapped else None


# ---- matchmaker clients: saturn.dreampipe.net through netlink.py, or a URL speaking the same API ----

def _mm_opp(ip, port):
    """A matchmaker row's opponent, or None when its port is not one a datagram can be sent to."""
    try:
        port = int(port)
    except (TypeError, ValueError):
        return None
    return (ip, port) if 0 < port < 65536 else None


class NetlinkMatchmaker:
    """Calls the installed netlink.py's own register/get_status/get_match/timed_out."""

    def __init__(self, netlink_dir=None):
        if netlink_dir:
            sys.path.insert(0, netlink_dir)
            sys.path.append(os.path.join(netlink_dir, "pylib"))
        import netlink
        self.N = netlink.Netlink
        self.shim = types.SimpleNamespace(logger=logging.getLogger("sbhelper.netlink"))
        log.info("matchmaker: netlink.py from %s", os.path.dirname(os.path.abspath(netlink.__file__)))

    def wait(self, room, ip, port):
        return bool(self.N.register(self.shim, room, ip12(ip), port))

    def status(self, room, ip):
        ok, opp = self.N.get_status(self.shim, room, ip12(ip))
        return _mm_opp(*opp) if ok else None

    def match(self, room, ip, port):
        ok, opp = self.N.get_match(self.shim, room, ip12(ip), port)
        return _mm_opp(*opp) if ok else None

    def timeout(self, room, ip):
        self.N.timed_out(self.shim, room, ip12(ip))


class HttpMatchmaker:
    """The same match_service.php requests by URL, stdlib only (a host whose netlink.py cannot import, tests)."""

    KEY = "mySuperSecretSaturnKey1234"
    # netlink.py's header; saturn.dreampipe.net answers urllib's default User-Agent with 406
    UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"

    def __init__(self, url=MATCH_URL):
        self.url = url

    def _get(self, **params):
        import json
        import urllib.parse
        import urllib.request
        params["key"] = self.KEY
        req = urllib.request.Request(self.url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": self.UA})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
        return json.loads(data.decode() or "{}") if data else {}

    def _opp(self, r, want):
        if r.get("status") != want:
            return None
        addr, port = r["opponent ip_address"]
        return _mm_opp(ip_from12(addr), port)

    def wait(self, room, ip, port):
        r = self._get(action="wait", gameID=room, client_ip=ip12(ip), port=port)
        return r.get("status") == "waiting for a match"

    def status(self, room, ip):
        return self._opp(self._get(action="status", gameID=room, client_ip=ip12(ip)), "matched")

    def match(self, room, ip, port):
        return self._opp(self._get(action="match", gameID=room, client_ip=ip12(ip), port=port), "found opponent")

    def timeout(self, room, ip):
        self._get(action="timeout", gameID=room, client_ip=ip12(ip))


def default_matchmaker(netlink_dir=None):
    """netlink.py's own client where it imports (the MiSTer); else the same requests by URL (a DreamPi, whose
    netlink.py runs under Python 2 and whose Python 3 has no requests)."""
    try:
        return NetlinkMatchmaker(netlink_dir)
    except ImportError as e:
        log.info("matchmaker: netlink.py unusable here (%s); calling %s directly", e, MATCH_URL)
        return HttpMatchmaker(MATCH_URL)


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


class Strangers:
    """Addresses we hold no link to: what is refused, what is logged of it, and whose packets are ignored for a while (too
    many bad ones, too many first contacts)."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.refused = {}               # (why, IP) -> held until (log_once), least recently logged first
        self.lines = [0.0, 0, 0]        # this window's end, refused-HELLO lines in it, and those not logged
        self.strikes = {}               # IP -> [strikes, first strike, ignored until]
        self.dh_starts = collections.deque()    # (when, IP): first-contact key agreements in DH_WINDOW_S
        self.lan_starts = collections.deque()   # (when, IP): LAN-lobby candidates made in LAN_CAND_WINDOW_S

    def refuse(self, why, addr, ext_port=None):
        self.L.stats["refused"] += 1
        now = self.L.clock()
        key = (why, addr[0])
        if now <= self.refused.get(key, -1e9):
            return                      # this reason from this IP was logged in the last REFUSED_LOG_S
        w = self.window(now)
        if w[1] >= REFUSED_LINES_MAX:
            w[2] += 1
            return
        w[1] += 1
        self.log_once(key, now, REFUSED_LOG_S)
        if ext_port is None:
            log.info("HELLO from %s:%d ignored: %s", addr[0], addr[1], why)
            return
        pend = ", ".join("%s:%d" % c.addr for c in self.L.contact.cands[:4]) + (
            " and %d more" % (len(self.L.contact.cands) - 4) if len(self.L.contact.cands) > 4 else "")
        log.info("HELLO from %s:%d ignored: %s (it claims port %d; pending: %s)", addr[0], addr[1], why, ext_port,
                 pend or "none")

    def window(self, now):
        """[ends, lines, not logged] for refused-HELLO lines this REFUSED_LOG_S; a new window logs the last count."""
        w = self.lines
        if now >= w[0]:
            if w[2]:
                log.info("%d more refused HELLOs not logged (at most %d lines per %.0f s)", w[2], REFUSED_LINES_MAX,
                         REFUSED_LOG_S)
            w[0], w[1], w[2] = now + REFUSED_LOG_S, 0, 0
        return w

    def log_once(self, key, now, hold):
        """True when key's log line may be written now, and then it is held for hold s (self.refused)."""
        t = self.refused
        if now <= t.get(key, -1e9):
            return False
        if key not in t and len(t) >= REFUSED_LOG_MAX:
            for k in [k for k, until in t.items() if now > until]:
                del t[k]
            if len(t) > REFUSED_LOG_MAX - REFUSED_LOG_MAX // 4:     # a quarter free, so a flood scans this rarely
                for k in list(itertools.islice(t, len(t) - (REFUSED_LOG_MAX - REFUSED_LOG_MAX // 4))):
                    del t[k]
        t.pop(key, None)
        t[key] = now + hold
        return True

    def known(self, addr):
        """An address we hold a link to, recently held one, or are reaching (a find, an introduction): never struck."""
        return (any(p.addr == addr and p.state != "gone" for p in self.L.peers.values()) or
                any(c.addr == addr for c in self.L.contact.cands) or any(v.addr == addr for v in self.L.intros.vouched) or
                any(r.get("addr") == addr for r in self.L.known.recent.values()))

    def blocked(self, addr, now):
        e = self.strikes.get(addr[0])
        return e is not None and now < e[2]

    def ignoring(self, addr, now):
        """True (and counted) when addr's IP struck out and addr is not one we know (its IP stays blocked)."""
        if not self.strikes or not self.blocked(addr, now) or self.known(addr):
            return False
        self.L.stats["blocked"] += 1
        return True

    def strike(self, addr, now, why, ext_port=None):
        if self.known(addr) or (ext_port and self.L.contact.loose_candidate(addr, ext_port)):
            return
        ip = addr[0]
        e = self.strikes.get(ip)
        if e is None or (now - e[1] > STRIKE_WINDOW_S and now >= e[2]):
            if e is None and len(self.strikes) >= STRIKE_ADDRS_MAX:
                self._trim(now)
            self.strikes.pop(ip, None)
            e = self.strikes[ip] = [0, now, 0.0]
        e[0] += 1
        self.L.stats["struck"] += 1
        if e[0] >= STRIKES_MAX and now >= e[2]:
            e[0], e[1], e[2] = 0, now, now + STRIKE_BLOCK_S
            log.info("%s ignored for %.0f s: %d bad packets (last from port %d: %s)", ip, STRIKE_BLOCK_S,
                     STRIKES_MAX, addr[1], why)

    def _trim(self, now):
        """The strike table full: one pass down to three quarters (a flood of new IPs scans it once per quarter),
        dropping the expired first, then the oldest, and blocked IPs only when nothing else is left."""
        old, live, blocked = [], [], []
        for ip, x in self.strikes.items():
            (blocked if now < x[2] else old if now - x[1] > STRIKE_WINDOW_S else live).append(ip)
        for ip in itertools.islice(itertools.chain(old, live, blocked),
                                   len(self.strikes) - (STRIKE_ADDRS_MAX - STRIKE_ADDRS_MAX // 4)):
            del self.strikes[ip]

    @staticmethod
    def _rate_ok(q, key, now, window, per_key, total):
        """Room in q (a deque of (when, key)) for one more from key in window: per_key each, total in all."""
        while q and now - q[0][0] >= window:
            q.popleft()
        if len(q) >= total or sum(1 for _, k in q if k == key) >= per_key:
            return False
        q.append((now, key))
        return True

    def dh_ok(self, addr, now):
        """Room for one more first-contact key agreement from addr's IP (DH_IP_MAX each, DH_GLOBAL_MAX in all)."""
        return self._rate_ok(self.dh_starts, addr[0], now, DH_WINDOW_S, DH_IP_MAX, DH_GLOBAL_MAX)

    def lan_cand_ok(self, addr, now):
        """Room for one more LAN-lobby candidate from addr's IP (LAN_CAND_IP_MAX each, LAN_CAND_MAX in all)."""
        return self._rate_ok(self.lan_starts, addr[0], now, LAN_CAND_WINDOW_S, LAN_CAND_IP_MAX, LAN_CAND_MAX)


class Household:
    """The other helpers behind our public address, and "Saturns in this house link over": which new links may be made,
    and by which way first. A link that is up stays."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.choice = "auto"            # HOUSE_MODES
        self.saved_ip = None            # the public IP the state file had: "home" needs it before STUN answers
        # Automatic: hid -> [since, addr, body, tried]: the public address of a helper on our LAN has its turn first;
        # its last HELLO from the home network is held meanwhile; tried: we do say HELLO to that public address
        # (False: not looked at yet, None: there is none to try)
        self.tries = {}
        self.dead = None                # (our public IP, wall time): it did not answer from inside; in the state file
        self.asked_stun = None          # when STUN was asked for a relink: once (no internet, no answer)
        self.forced = False             # --lan-addr was given: Automatic, whatever the choice says

    def choose(self, mode):
        if mode not in list(HOUSE_MODES):
            raise ValueError(mode)
        if mode != self.choice:
            log.info("Saturns in this house link over: %s -> %s", HOUSE_MODES[self.choice], HOUSE_MODES[mode])
            self.choice = mode
            self.L.known.save()

    def mode(self):
        return "auto" if self.forced else self.choice

    def ip(self):
        ext = getattr(self.L, "ext", None)
        return ext[0] if ext else self.saved_ip

    def path_blocked(self, addr):
        """The setting forbids a new link at addr: a LAN address, or (home) our own public one."""
        mode = self.mode()
        return _private(addr[0]) if mode == "internet" else mode == "home" and addr[0] == self.ip()

    def inside(self):
        """Seconds until the public path is tried again after it did not answer from inside this house; 0: now."""
        dead = self.dead
        if dead is None:
            return 0
        ip = self.ip()
        if ip and ip != dead[0]:
            log.info("our public address changed: the public path between Saturns in this house is tried again")
            self.dead = None
            self.L.known.save()
            return 0
        left = dead[1] + HOUSE_RETRY_S - self.L.wall()
        return left if 0 < left <= HOUSE_RETRY_S else 0     # past it, or a clock that went back

    def line(self, p):
        why = p.house_why
        left = 0 if why or self.mode() != "auto" or not _private(p.addr[0]) else self.inside()
        if left:
            why = HOUSE_INSIDE % ("%.0f h" % (left / 3600) if left >= 3600 else "%.0f min" % max(left / 60, 1))
        return "household link to %s over %s%s" % (p.label(), self.path(p), why)

    def first(self, now):
        """Automatic puts the public path first: our public address is known, or STUN was just asked for it (on
        joining the lobby, or for a relink) and has HOUSE_PUBLIC_S to answer. Not while it is on record that this
        public address does not answer from inside."""
        if self.mode() != "auto":
            return False
        if self.inside():
            return False
        ip = self.ip()
        if ip:
            return not _private(ip)
        asked = [t for t in (self.L.lobby.lan_since if self.L.lobby.joined else None, self.asked_stun) if t is not None]
        return bool(self.L.finder.stun_host) and bool(asked) and now - max(asked) < HOUSE_PUBLIC_S

    def early(self, since, now):
        """Not yet the home network's turn: the public address is tried alone for HOUSE_PUBLIC_S."""
        return now - since < HOUSE_PUBLIC_S and self.first(now)

    def hold(self, hid, addr, body, live, now):
        """Automatic: a HELLO from the home network waits while its helper's public address is tried. True: held."""
        port = struct.unpack(">H", body[4:6])[0]
        if not port or not _lan(addr[0]) or not self.first(now):
            return False                # no public port to try (an older helper, or no STUN answer there)
        if self.L.strangers.blocked(addr, now) and not self.L.strangers.known(addr):
            return False                # struck out: ignored below as ever, and no candidate is made for it
        if live is not None and live.addr == addr and live.state == "linked":
            return False                # the link there is, on its own address
        t = self.tries.get(hid)
        if t is None:
            if len(self.tries) >= DH_GLOBAL_MAX:
                return False
            c = next((c for c in self.L.contact.cands if c.lan_target == port), None)
            t = self.tries[hid] = [c.since if c else now, None, None, c is not None]
        if now - t[0] >= HOUSE_PUBLIC_S:
            return False
        t[1], t[2] = addr, body
        return True

    def tick(self, now):
        for hid, t in list(self.tries.items()):
            if t[2] is None:
                if now - t[0] >= HOUSE_PUBLIC_S + CANDIDATE_S:
                    del self.tries[hid]     # the next HELLO from there begins anew
            elif not self.early(t[0], now):
                addr, body, t[1], t[2] = t[1], t[2], None, None
                self.L.contact.on_hello(hid, addr, body, now)    # the public address did not answer: as it always was
            elif t[3] is False and self.ip():
                t[3] = self._reach(hid, t[1], t[2], now) or None      # None: nothing to try there

    def _reach(self, hid, addr, body, now):
        """A LAN announce we hold (or the answer to ours): a lobby candidate at that helper's public address, and
        our own announce now, so that it tries ours. True: the public address is being tried."""
        flags, port, echo = body[1], struct.unpack(">H", body[4:6])[0], body[14:22]
        p = self.L.peers.get(hid)
        if p is not None and p.state == "linked":
            return False
        pub = (self.ip(), port)
        if any(c.addr == pub for c in self.L.contact.cands):
            return True
        if not (flags & HELLO_FIRST and self.L.lobby.lan_ok(addr, flags, echo) and self.L.strangers.lan_cand_ok(addr, now)):
            return False
        self.L.lobby.lan_next = min(self.L.lobby.lan_next, now)
        return self.L.lobby._candidate(pub)

    @staticmethod
    def path(p):
        return "lan" if _private(p.addr[0]) else "public"

    def paths(self):
        return ", ".join("household link %s %s" % (p.name, self.path(p)) for p in self.L.peers.values()
                         if self.is_member(p))

    def is_member(self, p):
        return (p.members is not None and p.ext_ip is not None and self.L.ext is not None and p.ext_ip == self.L.ext[0]
                and p.state == "linked")

    def ok(self):
        """No household member's Saturn left recently, and we are the one that holds the household's entry."""
        hh = [p for p in self.L.peers.values() if self.is_member(p)]
        for p in hh:
            if not p.lflags & L_PRESENT and p.absent < HOUSE_BLOCK_S:
                return False
        holders = [self.L.hid] + [p.hid for p in hh if p.lflags & L_LOBBY and p.lflags & L_PRESENT and
                                not p.lflags & L_FULL]
        return min(holders) == self.L.hid

    def blocked(self):
        return any(self.is_member(p) and not p.lflags & L_PRESENT and p.absent < HOUSE_BLOCK_S
                   for p in self.L.peers.values())


class GameLists:
    """Which games each player's Saturn can load: the lists the helpers send each other, and who has none and why."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.listless = {}              # helper id -> since when its Saturn is on a menu that has sent no game list

    def of_peer(self, p):
        """{game: title} its Saturn can load: its list, a menu's last one while a newer is fetched; with none, the disc
        it announced."""
        if p.members is not None and not p.lflags & L_PLAIN and p.games and (
                p.games_have == p.games_gen or not p.game):
            return p.games
        return {p.game: p.title or self.L.view.title_for(p.game)} if p.game else {}

    def of_card(self, p):
        """(the games a player's card shows: the last list its menu sent, a disc it announced; whether its list may still
        come)"""
        return (self.of_peer(p), self.due(p.hid)) if p.games is None else (p.games, False)

    def none_shared(self, p):
        """We know both lists and no game is in both; another disc of a game counts as that game."""
        _, ours, plain = self.L.games_source()
        if plain or not ours or p.games is None or self._menu_says(p.hid, X_NO_CARD):
            return False
        theirs = list(p.games.items()) + ([(p.game, p.title)] if p.game else [])
        ours, theirs = ({x for g, t in games for x in (g, ROOM_GAME_IDS.get(g, (t or "").upper()))} for games in (ours, theirs))
        return not ours & theirs

    def missing(self, hid):
        """Its Saturn is on a menu and we have no game list from it."""
        if hid == self.L.hid:
            return not self.L.local["game"] and self.L.games_source()[2]
        p = self.L.peers.get(hid)
        return p is not None and not p.game and p.games is None

    def note(self, now):
        here = {p.hid: p.lflags & L_PRESENT for p in self.L.peers.values()}
        here[self.L.hid] = self.L.presence.here
        self.listless = {h: self.listless.get(h, now) for h in here
                         if (here[h] or h in self.listless) and self.missing(h)}

    def menu_flags(self):
        return ((X_SENDS_LIST if self.L.menu_ver >= STATUS_SATURN_VERSION else 0) |
                (X_NO_CARD if self.L.card_unread else 0))

    def _menu_says(self, hid, flag):
        p = self.L.peers.get(hid)
        return bool((self.menu_flags() if hid == self.L.hid else p.xflags if p is not None else 0) & flag)

    def sends_list(self, hid):
        """Its list comes even when it is empty: from a version 6 menu, or its helper's own folder."""
        p = self.L.peers.get(hid)
        return self._menu_says(hid, X_SENDS_LIST) or (p is not None and not p.lflags & L_PLAIN)

    def due(self, hid):
        """Its list may still come: what it lacks is not known."""
        return (self.missing(hid) and not self._menu_says(hid, X_NO_CARD) and
                self.L.clock() - self.listless.get(hid, self.L.clock()) < LIST_WAIT_S)

    def end_wait(self, hid):
        """A start does not wait for hid's list, unless one is sure to come."""
        if self.due(hid) and not self.sends_list(hid):
            self.listless[hid] = self.L.clock() - LIST_WAIT_S

    def no_games(self, hid):
        """Why that player is not counted (OUT_*): no games to load and no disc in; 0 when it is, or its list is due."""
        if self.missing(hid):
            if self._menu_says(hid, X_NO_CARD):
                return OUT_CARD
            return 0 if self.due(hid) else OUT_UNREAD if self.sends_list(hid) else OUT_NONE
        if hid == self.L.hid:
            return 0 if self.L.local["game"] or self.L.games_source()[1] else OUT_NONE
        p = self.L.peers.get(hid)
        return OUT_NONE if p is not None and not p.game and not p.games else 0

    def out_why(self, hid):
        """no_games, or OUT_UNREAD while its list is due."""
        return self.no_games(hid) or (OUT_UNREAD if self.due(hid) else 0)

    def on_question(self, p, body):
        if self.L.clock() - p.games_answered < GAMES_ANSWER_S:
            return
        gen, games, plain = self.L.games_source()
        if plain:
            return                      # no list now: not an empty one
        p.games_answered = self.L.clock()
        for start in range(0, max(1, len(games)), GAMES_ROWS):
            part = games[start:start + GAMES_ROWS]
            rows = b"".join(struct.pack(">I", g) + _pack_str(t, TITLE_MAX) for g, t in part)
            self.L._send(D_GAMES, struct.pack(">BHHB", gen & 0xFF, len(games), start, len(part)) + rows, p)

    def on_games(self, p, body):
        if len(body) < 6:
            return
        gen, total, start, n = struct.unpack(">BHHB", body[:6])
        off, part = 6, []
        for _ in range(n):
            if off + 5 > len(body):
                return
            g = struct.unpack(">I", body[off:off + 4])[0]
            t, off = _lenstr(body, off + 4, TITLE_MAX)
            if t is None:
                return
            part.append((g, _shown(t)))
        if p.games_part.get("gen") != gen:
            p.games_part = {"gen": gen}
        p.games_part[start] = part
        got = sum(len(v) for k, v in p.games_part.items() if k != "gen")
        if got >= total:
            p.games = {g: t for k, v in p.games_part.items() if k != "gen" for g, t in v}
            p.games_have, p.games_part = gen, {}
            log.info("%s: %d game%s in its online folder", p.label(), len(p.games), "" if len(p.games) == 1 else "s")


class PlayerView:
    """The players as our Saturn's menu and the page show them: names, where they are, pings, and STATE's rows."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.suffixes = {}              # hid -> the id bytes (hex) shown after its name, kept for the session
        self.old_told = set()           # the helpers out_of_date() has named to our player
        self.roster_gens = Generations()

    def ping_ms(self, p):
        """The whole way from our Saturn to a linked peer's and back in ms: our line, the helpers' way, its line. 0xFFFF
        while any of them is not known, so never too small a number."""
        if p is None or p.state != "linked" or p.rtt is None or not self.L.line.ms or not p.line_ms:
            return 0xFFFF
        return min(0xFFFE, self.L.line.ms + int(round(p.rtt * 1000)) + p.line_ms)

    def with_conn(self, ms, hid):
        """A ping as our Saturn reads it: with CAP_LINKS how that player is connected in the top four bits, ms below."""
        if not self.L.links_client:
            return ms
        return (self.L.conn_of(hid) & 15) << 12 | min(ms, 0xFFE if ms < 0xFFFF else 0xFFF)

    def ping_stepped(self, p):
        """ping_ms as the top of its PING_STEPS step, which moves only once ping_ms leaves it by PING_HOLD."""
        ms = self.ping_ms(p)
        if ms == 0xFFFF:
            p.ping_step = None
            return ms
        i = p.ping_step
        if i is None or not ping_in_step(ms, i):
            i = p.ping_step = next(k for k, top in enumerate(PING_STEPS) if ms <= top)
        return PING_STEPS[i]

    def shown_name(self, p):
        """p's name, with its helper id's first bytes once ours or another player's is the same (then all session)."""
        sfx = self.suffixes.get(p.hid)
        u = p.name.upper()
        if sfx is None and u and (u == self.L.local["name"].upper() or
                                  any(q is not p and q.state != "gone" and q.name.upper() == u
                                      for q in self.L.peers.values())):
            sfx = self.suffixes[p.hid] = self._suffix(p)
        return _suffixed(p.name, sfx) if sfx and p.name else p.name

    def _suffix(self, p):
        """As few id bytes as keep p's shown name apart from every other name shown, or due to be."""
        taken = {self.L.local["name"].upper()}
        for q in self.L.peers.values():
            if q is not p:
                taken.add(q.name.upper())
                q_sfx = self.suffixes.get(q.hid) or ("%02X" % q.hid[0] if q.name.upper() == p.name.upper() else None)
                if q_sfx:
                    taken.add(_suffixed(q.name, q_sfx).upper())
        for n in range(1, 4):
            if _suffixed(p.name, p.hid[:n].hex().upper()).upper() not in taken:
                break
        return p.hid[:n].hex().upper()

    def adopt_name(self, p, shown):
        """The name an introducer showed for p: take its suffix as ours."""
        base, _, sfx = shown.rpartition("-")
        name = base if p.name in ("", shown) else p.name
        if (p.hid not in self.suffixes and base and 2 <= len(sfx) <= 6 and len(sfx) % 2 == 0 and
                sfx == p.hid[:len(sfx) // 2].hex().upper() and _suffixed(name, sfx) == shown):
            self.suffixes[p.hid], p.name = sfx, name

    def out_of_date(self):
        """[(helper, line for our player, the same in NEWS_MAX)]: each shown player whose helper announces an older version
        than ours, and ours when a newer one is there. It is only said: nothing is refused or played differently."""
        ps = [p for p in self.shown() if p.state == "linked" and p.name]
        out = [(p.hid,) + RoomVersions._fit(*_old_lines(self.shown_name(p))) for p in ps if p.ver < self.L.version]
        if any(p.ver > self.L.version for p in ps):
            out.append((self.L.hid,) + ("Your DreamPi or PC is out of date",) * 2)
        return out

    def warn_out_of_date(self):
        for h, text, short in self.out_of_date():
            if h not in self.old_told:
                self.old_told.add(h)
                log.warning("%s (ours is version %d)", text, self.L.version)
                self.L.news.tell(text, short)

    def shown(self):
        """The peers a player sees: not one that left the lobby and kept only the household link."""
        return [p for p in self.L.listed() if not p.lflags & L_LEFT]

    def row_where(self, p, switching, lobby):
        where = {"lost": W_LOST, "gone": W_GONE}.get(p.state, p.where)
        game = p.game
        if where == W_PLAYING and p.partner != self.L.hid:
            where = W_WITH_OTHER
        if lobby and p.state == "linked" and p.xflags & X_RETURNING:
            return (W_RECONNECTING if p.xflags & X_RECONNECTING else W_RETURNING), 0
        if lobby and p.state == "linked" and p.xflags & X_RECONNECTING and \
                where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_RECONNECTING, 0
        if lobby and p.state == "linked" and p.lflags & L_LOADING and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_LOADING, p.pick or p.want or game
        if switching and p.pick and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_SWITCHING, p.pick
        if lobby and where == W_SWITCHBOARD and p.lflags & L_IDLE:
            return W_IDLE, game
        return where, game

    def state_body(self, switching=False, flags=0, ver=0, start=0, games_gen=0, held=None):
        """STATE; switching: the Saturn knows W_SWITCHING. A lobby Saturn (ver 5) gets one page from start, flag
        bytes for asking, and a trailer. A roster client's held: the roster gen its POLL says it holds."""
        lobby = ver >= LOBBY_SATURN_VERSION
        roster = lobby and self.L.roster_client
        everyone = self.shown()
        partner = self.L.partner.peer()
        now = self.L.clock()
        if roster:
            rows = [self._state_row(p, switching, lobby, partner, now, ver) for p in everyone]
            pings = [self.with_conn(self.ping_stepped(p), p.hid) for p in everyone] if self.L.pings_client else []
            gen = self.roster_gens("roster", (tuple(rows), tuple(pings)))
            if start == 0 and held == gen:
                start = len(everyone)        # no rows: the client's stand
            shown = everyone[start:start + STATE_PAGE]
            rows = b"".join(rows[start:start + STATE_PAGE])
        else:
            shown = everyone[start:start + STATE_PAGE] if lobby else everyone[:OLD_STATE_ROWS]
            rows = b"".join(self._state_row(p, switching, lobby, partner, now, ver) for p in shown)
        fl = self.L.flags | flags | (F_FINDING if self.L.lobby.phase == "look" else 0)
        if self.L.lobby.on and self.L.lobby.mm_error:
            fl |= F_FIND_ERROR
        body = bytes([fl, len(shown)]) + rows
        if lobby:
            body += bytes([min(len(everyone), 255), 0 if roster and not shown else start, self.lobby_state(),
                           partner.idx if partner else 0])
            body += struct.pack(">IBB", self.L.partner.want, int(self.L.partner.want_launch), games_gen & 0xFF)
            body += bytes(self.L.rooms.screen.gens())    # rooms gen, our room's gen (a client re-reads ROOMS?/ROOM?)
            secs = self.L.rooms.host_start.countdown()
            body += bytes([0xFF if secs is None else min(secs, 0xFE)])
        if roster:
            # then the roster gen, and with pings a u16 for each row (no count): five rows fill the 126 bytes
            return body + bytes([gen]) + b"".join(struct.pack(">H", v) for v in pings[start:start + len(shown)])
        if lobby and self.L.pings_client:
            # then this page's rows' pings (ms, 0xFFFF unknown): five fill the 126-byte body exactly
            body += bytes([len(shown)]) + b"".join(
                struct.pack(">H", self.with_conn(self.ping_ms(p), p.hid)) for p in shown)
        return body

    def status_of(self, hid, switching=True):
        """(where, game) shown for that player: lobby, room (game: the room's handle), loading, playing, returning,
        reconnecting or offline. A start's members read loading until their game says so, or the others play without
        them."""
        if hid == self.L.hid:
            if self.L.presence.returning:
                return W_RETURNING, 0
            where, game = self.L.presence.where(), self.L.local["game"]
            if self.L.presence.loading:
                return W_LOADING, self.L.partner.want or game
            away = self.L.presence.absent_s()
        else:
            p = self.L.peers.get(hid)
            if p is None:
                return W_OFFLINE, 0
            where, game = self.row_where(p, switching, True)
            away = p.absent
        if where in (W_AWAY, W_RECONNECTING):
            return (W_RECONNECTING if away < AWAY_GRACE_S else W_OFFLINE), 0
        if where == W_LOST:
            return W_OFFLINE, 0
        if where not in (W_CONNECTING, W_SWITCHBOARD, W_IDLE):
            return where, game
        r = self.L.rooms.room_of(hid)
        if r is None:
            return where, game
        if r.start and r.phase != PH_IDLE and hid in self.L.rooms.start_loading.included(r.start) and \
                (r.phase != PH_PLAYING or game == r.start["game"]) and \
                (r.rid, r.start["stamp"], hid) not in self.L.played:      # one that left the game is back in the room
            return W_LOADING, r.game
        return W_IN_ROOM, self.L.rooms.screen.handle(r.rid)      # the room's ROOMS handle: the Saturn names its host

    def _state_row(self, p, switching, lobby, partner, now, ver=0):
        if lobby and ver >= STATUS_SATURN_VERSION:
            where, game = self.status_of(p.hid, switching)
        else:           # an older menu reads 12 and 13 as the lobby and 11 not at all
            where, game = self.row_where(p, switching, lobby)
            where = W_RETURNING if where == W_RECONNECTING else where
        if lobby:
            mine = ((R_ASKED if self.L.partner.asked == p.hid else 0) | (R_PARTNER if partner is p else 0) |
                    (R_READY if self.L.partner.ready_for == p.hid else 0))
            theirs = ((R_THEY_ASKED if p.ask == self.L.hid and not p.hide_ask else 0) |
                      (R_DECLINED if now < p.declined_until else 0) | (R_THEY_READY if self.L.partner.they_ready(p) else 0) |
                      (R_NONE_SHARED if self.L.lists.none_shared(p) else 0))
        else:
            mine = int(self.L.partner.ready_for == p.hid or self.L.partner.asked == p.hid)
            theirs = int(self.L.partner.they_ready(p) or (p.state == "linked" and p.ask == self.L.hid))
        nm = self.shown_name(p).encode("ascii", "replace")[:12]
        return struct.pack(">BBIBB", p.idx, where, game, mine, theirs) + nm + bytes(12 - len(nm))

    def lobby_state(self):
        if not self.L.lobby.on:
            return LB_OFF
        if not self.L.presence.online:
            return LB_OFFLINE
        if self.L.presence.idle_left:
            return LB_IDLE_LEFT
        if self.L.presence.gone_left:
            return LB_GONE_LEFT
        if not self.L.lobby.joined:
            return LB_OFF
        if self.L.full():
            return LB_FULL
        return LB_LOOKING if self.L.lobby.phase == "look" else LB_IN

    def title_for(self, game):
        if game == self.L.local["game"]:
            return self.L.local["title"]
        for p in self.L.peers.values():
            if p.game == game and p.title:
                return p.title
            if p.games and game in p.games:
                return p.games[game]
        return ""


class Partner:
    """Asking another player to play: one partner at a time, then either picks a game and both load and start it. Here are
    the ask, the pick (want) and who is ready."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.asked = None               # the helper id our player asked to play, or whose ask it accepted
        self.want, self.want_t, self.want_done_t, self.want_until = 0, 0, 0, None
        self.want_picked = False        # want came from a pick (the partner loads it), not an old Saturn's READY
        self.want_launch = False        # this helper is loading the wanted disc
        self.ready_for = None           # the one peer (helper id) our Saturn chose to start with
        self.epoch = 0
        self.go_sent = None             # (key, nonce, next send) while both sides look ready

    def used_up(self, theirs=0):
        """The pick has done its work: it is forgotten, and no pick up to its time (or the partner's) is taken again."""
        self.want_done_t = max(self.want_t, theirs, self.want_done_t)
        self.forget_pick()

    def forget_pick(self):
        self.want, self.want_until, self.want_launch = 0, None, False

    def forget(self):
        self.asked = None
        self.forget_pick()

    def peer(self):
        """The other seat of the relay game our room is starting, else the peer we asked that asked us back."""
        if self.L.rooms.our_start.mate is not None and self.want:
            p = self.L.peers.get(self.L.rooms.our_start.mate)
            return p if p is not None and p.state == "linked" else None
        p = self.L.peers.get(self.asked) if self.asked else None
        return p if p is not None and p.state == "linked" and p.ask == self.L.hid else None

    def ask(self, idx):
        """Ask p to play, or accept p's ask. 0 or the E_ code."""
        p = self.L._peer_by_idx(idx)
        if p is None or p.state != "linked" or p.lflags & L_LEFT:
            return E_NO_PEER
        if self.L.relay.patch:
            return E_BUSY
        if self.asked != p.hid:
            self._set_asked(p.hid, "asked %s to play" % p.label() if p.ask != self.L.hid else
                          "accepted %s's ask" % p.label())
        p.hide_ask = False
        return 0

    def _set_asked(self, hid, why):
        self.asked = hid
        self.forget_pick()
        if why:
            log.info(why)
        self.update_ready()
        self.L._info_all()

    def decline(self, idx):
        p = self.L._peer_by_idx(idx)
        if p is None:
            return E_NO_PEER
        if p.state == "linked":
            for _ in range(3):
                self.L._send(D_DECLINE, b"", p)
        p.hide_ask = True
        log.info("declined %s's ask", p.label())
        if self.asked == p.hid:
            self._set_asked(None, None)
        return 0

    def on_decline(self, p):
        if self.asked != p.hid:
            return
        p.declined_until = self.L.clock() + DECLINED_S
        self._set_asked(None, "%s declined" % p.label())

    def pick(self, game):
        """Our player picked game to play with the partner: both systems load it, then start it."""
        p = self.peer()
        if p is None:
            return E_NOT_PARTNER
        if self.L.relay.patch:
            return E_BUSY
        self.want_t = max(self.want_t, p.want_t, self.want_done_t) + 1
        self.want, self.want_until, self.want_launch, self.want_picked = game, self.L.clock() + WANT_S, False, True
        log.info("picked %08X to play with %s (pick %d)", game, p.label(), self.want_t)
        self.update_ready()
        self.L._info_all()
        return 0

    def drop(self, why):
        """The pending start ends here (our client cannot load it); the same pick is never adopted again."""
        if not self.want:
            return
        p = self.peer()
        self.want_done_t = max(self.want_t, p.want_t if p else 0, self.want_done_t)
        log.info("pick %08X dropped: %s", self.want, why)
        self.forget_pick()
        self.update_ready()
        self.L._info_all()

    def adopt(self, p):
        if (p is not self.peer() or not p.want or p.want == self.want or p.want_t <= self.want_done_t or
                (p.want_t, p.hid) <= (self.want_t, self.L.hid)):
            return
        self.want, self.want_t, self.want_picked = p.want, p.want_t, True
        self.want_until, self.want_launch = self.L.clock() + WANT_S, False
        log.info("%s picked %08X to play with us", p.label(), p.want)
        self.L.on_want(p.want)

    def _target(self):
        """The peer the latch may start our current game with now, or None."""
        p = self.peer()
        g, L = self.L.local["game"], self.L.local
        if p is None or self.L.relay.patch or not g or L["where"] != W_SWITCHBOARD or \
                (self.L.lobby.on and not self.L.presence.here):
            return None
        if p.members is None:           # an older helper: its READY is for its own game
            return p.hid if p.game == g and self.want in (0, g) else None
        return p.hid if self.want == g else None

    def update_ready(self, quiet=False):
        if self.L.relay.patch:
            return                      # a start is agreed: ready stays as the peer saw it until our GO
        t = self._target()
        if t == self.ready_for:
            return
        self.ready_for = t
        self.epoch += 1
        self.go_sent = None
        if t is not None:
            log.info("ready to start %08X with %s (epoch %d)", self.L.local["game"], self.L.peers[t].label(),
                     self.epoch)
        if not quiet:
            self.L._info_all()
        self.L.relay.try_match()

    def ready(self, idx, game):
        """A Saturn before version 5: ask p and pick our current game in one step. 0, or the E_ code."""
        p = self.L._peer_by_idx(idx)
        if p is None or p.state != "linked":
            return E_NO_PEER
        if game != self.L.local["game"]:
            return E_OTHER_GAME
        if self.L.relay.patch:
            return E_BUSY
        if self.asked != p.hid or self.want != game:
            self.asked = p.hid
            self.want, self.want_until, self.want_launch, self.want_picked = game, None, False, False
            log.info("READY for %s in %08X", p.label(), game)
            self.update_ready()
            self.L._info_all()
        self.L.relay.try_match()
        return 0

    def unready(self):
        if self.L.relay.patch:
            return E_BUSY
        if self.asked is not None:
            log.info("ask cancelled")
        self._set_asked(None, None)
        self.clear_ready("UNREADY")
        return 0

    def clear_ready(self, why, forget=False):
        """A pending start ends (MY_GAME, HELLO, UNREADY, call end); forget: the ask and pick go too (a Saturn
        before version 5, whose READY was for one game)."""
        if self.L.relay.patch and not self.L.relay.patch.active:
            self.L.relay.end(why)
        if forget and (self.asked or self.want):
            log.info("ready cleared (%s)", why)
            self.forget()
        elif self.ready_for is not None:
            log.info("ready cleared (%s)", why)
        self.ready_for = None
        self.go_sent = None
        self.epoch += 1
        self.update_ready(quiet=True)
        self.L._info_all()

    def they_ready(self, p):
        """p chose to start its game with us, or is already in that game with us."""
        if p.state != "linked":
            return False
        return (p.where == W_SWITCHBOARD and self.L.hid in p.ready_for) or \
            (p.where == W_PLAYING and p.partner == self.L.hid)

    def tick(self, now):
        if self.want and self.want_until is not None and now >= self.want_until:
            log.info("pick %08X expired: both systems did not reach it in %.0f s", self.want, WANT_S)
            self.forget_pick()
            self.update_ready()


class ClassicRelay:
    """A classic NetLink game between two consoles: the match (both sides' GO), then its bytes as they come, and a call
    that drops and comes back."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.patch = None  # type: Patch  # pending or active
        self.done = collections.OrderedDict()   # relay id -> an ended one, whose late bytes are counted

    def _go_body(self, game, mine, theirs, nonce):
        return struct.pack(">IIII", game, mine, theirs, nonce)

    def _send_go(self, p, body, reply=False):
        self.L._send(D_GO, body + bytes([GO_REPLY if reply else 0]), p)
        self.L.stats["go_tx"] += 1

    def try_match(self):
        if self.patch or self.L.partner.ready_for is None or self.L.local["where"] != W_SWITCHBOARD:
            return
        p = self.L.peers.get(self.L.partner.ready_for)
        game = self.L.local["game"]
        if p is None or not self.L.partner.they_ready(p) or p.game != game:
            self.L.partner.go_sent = None
            return
        key = (p.hid, game, self.L.partner.epoch, p.epoch)
        now = self.L.clock()
        if self.L.partner.go_sent is None or self.L.partner.go_sent[0] != key:
            self.L.partner.go_sent = [key, struct.unpack(">I", os.urandom(4))[0] | 1, now]
        if now >= self.L.partner.go_sent[2]:
            self.L.partner.go_sent[2] = now + GO_RESEND_S
            self._send_go(p, self._go_body(game, self.L.partner.epoch, p.epoch, self.L.partner.go_sent[1]))
        g = p.go
        if g and g[0] == game and g[2] == self.L.partner.epoch and g[1] == p.epoch:
            self._commit(p, game, self.L.partner.go_sent[1], g[3])

    def _commit(self, p, game, mine, theirs):
        master = (mine, self.L.hid) > (theirs, p.hid)
        seed = mine if master else theirs
        body = self._go_body(game, self.L.partner.epoch, p.epoch, mine)
        self.patch = Patch(p.hid, p.idx, p.name, game, master, seed, (mine ^ theirs) or 1, body)
        self.patch.theirs = theirs
        self.L.partner.go_sent = None
        self._send_go(p, body)
        log.info("match with %s in %08X: %s, seed %08X, relay %08X; START waits for our Saturn's POLL", p.label(),
                 game, "master" if master else "slave", seed, self.patch.pid)

    def on_go(self, p, body):
        if len(body) < 16:
            return
        g = struct.unpack(">IIII", body[:16])
        pt = self.patch
        if pt and pt.hid == p.hid:
            if g[3] == pt.theirs and not body[16:17] == bytes([GO_REPLY]):
                self._send_go(p, pt.my_go, reply=True)  # it has not seen ours yet; a reply is never answered
            return
        p.go = g
        self.try_match()

    def start_body(self):
        """START for our Saturn's POLL while a match waits for its GO, else None."""
        pt = self.patch
        if not pt or pt.active:
            return None
        nm = pt.name.encode("ascii", "replace")[:12]
        return struct.pack(">BIBI", pt.idx, pt.game, int(pt.master), pt.seed) + nm + bytes(12 - len(nm))

    def go(self, idx, game):
        pt = self.patch
        if not pt or pt.active or pt.idx != idx or pt.game != game or pt.hid not in self.L.peers:
            return False
        pt.active = True
        self.L.partner.ready_for = None
        self.L.partner.used_up(self.L.peers[pt.hid].want_t)
        if pt.peer_joined:
            self.L.mark_played(self.L.peers[pt.hid])
        log.info("relay %08X to %s begins (our Saturn's GO)", pt.pid, self.L.peers[pt.hid].label())
        self.L.set_local(where=W_PLAYING, partner=pt.hid)
        return True

    def flush_early(self):
        pt = self.patch
        if pt and pt.active and pt.early:
            data, pt.early = bytes(pt.early), bytearray()
            if not self.L.line.deliver(data):
                pt.dropped += len(data)

    def send(self, data):
        """Our Saturn's bytes to the patched peer; dropped (and counted) when there is none."""
        pt = self.patch
        p = self.L.peers.get(pt.hid) if pt and pt.active else None
        if p is None or p.state == "gone":
            self.L.stats["relay_dropped"] = self.L.stats.get("relay_dropped", 0) + len(data)
            return
        for i in range(0, len(data), DATA_CHUNK):
            chunk = bytes(data[i:i + DATA_CHUNK])
            pt.hist.appendleft((pt.tx_seq, chunk))
            pt.tx_seq += 1
            pt.tx_bytes += len(chunk)
            body = struct.pack(">I", pt.pid) + b"".join(struct.pack(">IH", q, len(c)) + c for q, c in pt.hist)
            for _ in range(2):
                self.L._send(D_DATA, body, p)
            self.L.stats["data_tx"] += 2

    def on_data(self, p, body):
        if len(body) < 4:
            return
        pid = struct.unpack(">I", body[:4])[0]
        entries, off = [], 4
        while off + 6 <= len(body):
            q, n = struct.unpack(">IH", body[off:off + 6])
            if off + 6 + n > len(body):
                break
            entries.append((q, bytes(body[off + 6:off + 6 + n])))
            off += 6 + n
        pt = self.patch if self.patch and self.patch.pid == pid and self.patch.hid == p.hid else None
        old = self.done.get(pid) if pt is None else None
        if old is not None and old.hid != p.hid:
            old = None
        target = pt or old
        if target is None:
            self.L.stats["ignored"] += 1
            return
        self.L.stats["data_rx"] += 1
        for q, payload in sorted(entries):
            if q < target.rx_next:
                continue
            target.lost += q - target.rx_next
            target.rx_next = q + 1
            if old is not None:
                old.late += len(payload)
                old.last_late = self.L.clock()
            elif pt.active:
                pt.rx_bytes += len(payload)
                if not self.L.line.deliver(payload):
                    pt.dropped += len(payload)
            elif len(pt.early) + len(payload) <= EARLY_MAX:
                pt.rx_bytes += len(payload)
                pt.early += payload
            else:
                pt.dropped += len(payload)

    def end(self, why):
        """Ends the relay (or the pending start); returns its game, or 0."""
        pt, self.patch = self.patch, None
        if pt is None:
            return 0
        p = self.L.peers.get(pt.hid)
        log.info("relay %08X to %s ended (%s): %s", pt.pid, p.label() if p else pt.name, why, pt.summary())
        self.done[pt.pid] = pt
        while len(self.done) > DONE_KEEP:
            self.done.popitem(last=False)
        if pt.active:
            self.L.local["partner"] = NO_HID
            self.L._info_all()
            self.L.on_game_over(pt.game, why)
        return pt.game

    def hold(self, why, tell=True, hang_up=False, lost=False):
        """Our Saturn's call is down mid-game: keep the relay for the game's redial. tell: the peer mirrors it."""
        pt = self.patch
        if not pt or not pt.active or pt.held_since is not None:
            return
        pt.held_since = self.L.clock()
        if tell:
            pt.drops += 1
            pt.lost_drop = lost
            self.send_hangup(pt)
        log.info("relay %08X held (%s): waiting up to %.0fs for the game to call back", pt.pid, why, HELD_S)
        if hang_up:
            self.L.line.hangup()

    def send_hangup(self, pt):
        p = self.L.peers.get(pt.hid)
        if p and p.state != "gone":
            for _ in range(3):
                self.L._send(D_HANGUP, struct.pack(">IHB", pt.pid, pt.drops, int(pt.lost_drop)), p)

    def resume(self):
        """A new local call while the relay is live: the game's redial. Returns the game."""
        pt = self.patch
        if not pt or not pt.active:
            return 0
        p = self.L.peers.get(pt.hid)
        held = " after %.1fs" % (self.L.clock() - pt.held_since) if pt.held_since is not None else ""
        pt.held_since = None
        pt.resumes += 1
        log.info("relay %08X to %s: the game called back%s; relay resumed (call-back %d)", pt.pid,
                 p.label() if p else pt.name, held, pt.resumes)
        return pt.game

    def on_hangup(self, p, body):
        if len(body) < 7:
            return
        pid, n, lost = struct.unpack(">IHB", body[:7])
        pt = self.patch
        if not pt or not pt.active or pt.pid != pid or pt.hid != p.hid or n <= pt.peer_drops:
            return
        pt.peer_drops = n
        if lost and pt.lost_drop:
            pt.lost_drop = False
            log.info("relay %08X: %s dropped its call for the same silence; ours is already down", pid, p.label())
            return
        log.info("relay %08X: %s's call dropped (%d); dropping ours so both games redial", pid, p.label(), n)
        self.hold("its call dropped", tell=False, hang_up=True)

    def back(self, p):
        pt = self.patch
        if pt and pt.active and pt.hid == p.hid and pt.drops:
            self.send_hangup(pt)       # it may have missed our call dropping while it was lost

    def end_held(self, why):
        held = self.patch is not None and self.patch.held_since is not None
        self.end(why)
        if held:
            self.L.set_local(where=W_AWAY, partner=NO_HID)

    def playing(self):
        return bool(self.patch and self.patch.active)

    def tick(self, now):
        pt = self.patch
        if pt and pt.held_since is not None and now - pt.held_since > HELD_S:
            self.end_held("the game did not call back")

    def log_late(self, now):
        for pt in self.done.values():
            if pt.late != pt.late_logged and now - pt.last_late > 2.0:
                pt.late_logged = pt.late
                log.info("relay %08X: %d B arrived from the peer after it ended", pt.pid, pt.late)


class KnownPeers:
    """What the state file keeps across restarts: who we are, the helpers we were linked to lately, and whether we were
    in a room."""

    def __init__(self, links, file):
        self.L = links  # type: Links
        self.file = file
        self.recent = {}                # helper id -> {"addr", "name", "seen" (wall clock), "token", "played"}
        self.was_in_room = None         # when the file last said we were in a room (wall clock)
        self.next_save = links.clock() + SAVE_S
        self.room_settings = {}         # as a host: title -> what our player chose there (GameSettings)
        self.unsaved = False            # the file waits for the end of a game (save_later)

    def load(self):
        try:
            with open(self.file) as f:
                d = json.load(f)
            hid = bytes.fromhex(d["id"])
            if len(hid) != 8:
                raise ValueError("id")
            for k, v in d.get("peers", {}).items():
                token = bytes.fromhex(v.get("token", ""))
                if len(token) != TOKEN_LEN:
                    continue            # a version 3 entry: no token, so it can never link again
                self.recent[bytes.fromhex(k)] = {"addr": (str(v["addr"][0]), int(v["addr"][1])),
                                                 "name": str(v.get("name", "")), "seen": float(v["seen"]),
                                                 "token": token, "played": bool(v.get("played")),
                                                 "ext_port": _port(v.get("ext_port"))}
            log.info("identity %s from %s; %d recent peers", hid.hex(), self.file, len(self.recent))
            if d.get("house") in list(HOUSE_MODES):
                self.L.household.choice, self.L.household.saved_ip = d["house"], d.get("house_ip")
            dead = d.get("house_lan")
            if isinstance(dead, dict) and isinstance(dead.get("ip"), str) and type(dead.get("t")) in (int, float):
                self.L.household.dead = (dead["ip"], float(dead["t"]))
            self.room_settings = GameSettings.load(d.get("room_settings"))
            room = d.get("room")
            if isinstance(room, dict) and isinstance(room.get("t"), (int, float)):
                self.was_in_room = float(room["t"])
            return hid
        except (OSError, TypeError, ValueError, KeyError, IndexError) as e:
            hid = os.urandom(8)
            if self.file:
                log.info("new identity %s (%s: %s)", hid.hex(), self.file, e)
            self.L.hid = hid
            self.save()
            return hid

    def keep_linked(self):
        now = self.L.wall()
        for p in self.L.peers.values() if hasattr(self.L, "peers") else ():
            if p.state == "linked":
                self.recent[p.hid] = {"addr": p.addr, "name": p.name, "seen": now, "token": p.token,
                                      "played": p.played, "ext_port": p.ext_port}
        keep = sorted(self.recent.items(), key=lambda kv: -kv[1]["seen"])[:RECENT_MAX]
        self.recent = dict(keep)

    def save_later(self):
        """save, once the game that runs is over: its fsync would hold the game up. In memory it is kept at once."""
        if self.L.ls and self.L.ls.active:
            self.keep_linked()
            self.unsaved = True
        else:
            self.save()

    def save(self, in_room=None):
        self.keep_linked()
        self.unsaved = False
        if not self.file:
            return
        d = {"id": self.L.hid.hex(), "peers": {k.hex(): {"addr": list(v["addr"]), "name": v["name"], "seen": v["seen"],
                                                       "token": v["token"].hex(), "played": v["played"],
                                                       "ext_port": v.get("ext_port", 0)}
                                             for k, v in self.recent.items()}}
        if in_room is None:
            in_room = getattr(self.L, "rooms", None) is not None and self.L.rooms.room() is not None
        if in_room:
            d["room"] = {"t": self.L.wall()}
        if self.room_settings:
            d["room_settings"] = GameSettings.saved(self.room_settings)
        if self.L.household.choice != "auto":
            d["house"], d["house_ip"] = self.L.household.choice, self.L.household.ip()
        if self.L.household.dead:
            d["house_lan"] = {"ip": self.L.household.dead[0], "t": self.L.household.dead[1]}
        tmp = self.file + ".tmp"
        try:
            with open(tmp, "w") as f:
                f.write(json.dumps(d))          # json.dump's own code leaves a reference cycle a call
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.file)
        except OSError as e:
            log.warning("cannot write %s: %s", self.file, e)

    def is_recent(self, hid):
        r = self.recent.get(hid)
        return r is not None and self.L.wall() - r["seen"] < RECENT_S

    def recent_at(self, hid, addr):
        """addr is where the recent peer hid was last linked (or its forwarded port there)."""
        r = self.recent.get(hid)
        return r is not None and addr[0] == r["addr"][0] and addr[1] in (r["addr"][1], r.get("ext_port"))

    def forget(self, hid):
        self.L.contact.hs.pop(hid, None)
        self.L.contact.firsts.pop(hid, None)
        if self.recent.pop(hid, None) is not None:
            self.save_later()

    def tick(self, now):
        if (self.unsaved or now >= self.next_save) and not (self.L.ls and self.L.ls.active):    # its fsync holds a game up
            self.next_save = now + SAVE_S
            if self.unsaved or any(p.state == "linked" for p in self.L.peers.values()):
                self.save()


class Presence:
    """Our own Saturn as the others see it: here or away, idle, loading a disc, on its way back from a game; and how long
    its place is kept meanwhile."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.online = True              # the player's ONLINE choice
        self.here = False               # it is on the helper call: in the switchboard or a relayed game
        self.ever_here = False
        self.absent_since = links.clock()
        self.last_touch = links.clock()
        self.touch_counts = True        # False for a Saturn that cannot say it was touched (idle never applies)
        self.idle_left = self.gone_left = False
        self.loading = False            # we sent a load_core; the next HELLO ends it
        self.returning = False          # it left its game for the room: held as loading, shown returning
        self.returning_until = None
        self.reconnecting = False       # it went away unexpectedly while in a room (no BYE, LOADING or leave)
        self.said_bye = False           # it said BYE on this call: its going away is deliberate
        self.slow_back = False          # it is in a game (its GO), or on a disc with no menu: a reset there says nothing
        self.hold_said = False

    def set_here(self, present):
        """Our Saturn is (or is no longer) on the helper call and in the switchboard or a relayed game."""
        if present == self.here:
            return
        now = self.L.clock()
        self.here = present
        if present:
            self.ever_here, self.absent_since, self.gone_left = True, None, False
            self.reconnecting = self.said_bye = False
        else:
            self.absent_since, self.hold_said = now, False
            self.reconnecting = not (self.said_bye or self.loading or self.returning)
        self.L.chores_t = 0.0
        log.info("our Saturn is %s", "here" if present else "away")
        self.L.partner.update_ready(quiet=True)
        self.L._info_all()

    def held_away(self):
        """Our Saturn's call dropped unexpectedly, or it left a game, and we are still in its room: held for it to call back."""
        return (self.reconnecting or self.returning) and not self.here and self.L.rooms.mine is not None

    def away_hold_s(self):
        """How long our away Saturn keeps its room, seat and place in the lobby."""
        return LOAD_HOLD_S if self.loading or self.returning or (self.held_away() and self.slow_back) else GONE_LEAVE_S

    def away_said(self):
        """Held away for too long: told to peers, left out of starts and of the host's place."""
        late = RETURN_SAY_S if self.returning else RECONNECT_SAY_S
        return (self.held_away() and self.absent_since is not None and
                self.L.clock() - self.absent_since >= late)

    def set_returning(self, on):
        if on:
            self.returning_until = self.L.clock() + LOAD_HOLD_S
        if on != self.returning:
            self.returning = on
            log.info("our Saturn %s", "left its game for the room: room, seat and lobby held %.0f s" % LOAD_HOLD_S
                     if on else "is back from its game")
            self.L._info_all()

    def touch(self):
        self.last_touch = self.L.clock()
        if self.idle_left:
            self.idle_left = False
            log.info("our Saturn was touched: back to the lobby")

    def set_online(self, on):
        if on == self.online:
            return
        self.online = on
        if on:
            self.idle_left = self.gone_left = False
        log.info("the player went %s", "online" if on else "offline")

    def where(self):
        where = self.L.local["where"]
        if self.L.lobby.on and where == W_SWITCHBOARD and not self.here:
            return W_AWAY
        return where

    def absent_s(self):
        if not self.ever_here:
            return ABSENT_NEVER
        if self.here or self.absent_since is None:
            return 0
        return min(ABSENT_NEVER - 1, int(self.L.clock() - self.absent_since))


class Finder:
    """Reaching another player's helper when our Saturn asks for it (FIND), and the threads that ask the matchmaker and
    the STUN server: blocking calls live there, never in the loop; they answer through events."""

    def __init__(self, links, matchmaker, stun):
        self.L = links  # type: Links
        self.find = None  # type: Find  # while one runs
        self.gen = 0                    # counts them
        self.events = queue.Queue()     # what the threads say
        self.stun_wait = {}             # request id -> (where its answer goes, the event that wakes its thread)
        self.matchmaker = matchmaker    # an object, or a callable returning one (lazy import)
        self.stun_host = stun

    def start(self, room, role, addr=None):
        """False when every peer slot is taken."""
        self.cancel(quiet=True)
        if self.L.full():
            log.info("FIND refused: %d peers already", MAX_PEERS)
            return False
        room = room or self.L.room
        if self.L.lobby.on and role != ROLE_DIRECT:
            self.L.lobby.relook("FIND from the Saturn")
            return True
        self.L.flags = (self.L.flags & ~F_RESULTS) | F_FINDING
        self.gen += 1
        self.find = Find(room, role, self.gen)
        if role == ROLE_DIRECT:
            log.info("FIND direct %s:%d", addr[0], addr[1])
            self.L.contact.add_candidate(addr)
            return True
        log.info("FIND room %s role %s", room, ("wait", "join", "auto")[role])
        f = self.find
        f.thread = threading.Thread(target=self._run, args=(f,), daemon=True)
        f.thread.start()
        return True

    def cancel(self, quiet=False):
        if self.find:
            self.find.stop.set()
            log.info("FIND cancelled%s", " (a new one replaces it)" if quiet else "")
        self.find = None
        self.L.contact.cands = []
        self.L.flags &= ~F_FINDING

    def post(self, *ev):
        self.events.put(ev)
        try:
            self.L.wake_w.send(b"x")
        except OSError:
            pass

    def service(self):
        if callable(self.matchmaker) and not hasattr(self.matchmaker, "match"):
            self.matchmaker = self.matchmaker()
        return self.matchmaker

    def stun(self, f):
        try:
            host = socket.gethostbyname(self.stun_host[0])
        except OSError as e:
            log.warning("STUN %s: %s", self.stun_host[0], e)
            return None
        for _ in range(3):
            holder, ev = {}, threading.Event()
            self.post("stun", (host, self.stun_host[1]), holder, ev)
            if ev.wait(1.5) and holder.get("addr"):
                return holder["addr"]
            if f.stop.is_set():
                return None
        log.warning("STUN %s:%d: no answer", host, self.stun_host[1])
        return None

    def _run(self, f):
        result, registered, ext, mm = F_FIND_NONE, False, None, None
        try:
            mm = self.service()
            ext = self.stun(f)
            if not ext:
                result = F_FIND_ERROR
                return
            log.info("STUN: link port %d is %s:%d outside", self.L.port, ext[0], ext[1])
            self.post("ext", ext)
            deadline = time.monotonic() + FIND_S
            mode = "wait" if f.role == ROLE_WAIT else "join"
            last_stun = time.monotonic()
            until = deadline
            while not f.stop.is_set() and time.monotonic() < deadline:
                if mode == "join":
                    opp = mm.match(f.room, ext[0], ext[1])
                    log.info("matchmaker match room %s -> %s", f.room, "%s:%d" % opp if opp else "nobody waiting")
                    if opp:
                        self.post("candidate", f, opp, ext)
                        result = None
                        return
                    if f.role == ROLE_JOIN:
                        return
                    mode = "wait"
                    until = min(deadline, time.monotonic() + random.uniform(10, 20))
                    continue
                if not registered:
                    registered = mm.wait(f.room, ext[0], ext[1])
                    log.info("matchmaker wait room %s as %s:%d -> %s", f.room, ext[0], ext[1],
                             "registered" if registered else "failed")
                    if not registered:
                        f.stop.wait(1.0)
                        continue
                opp = mm.status(f.room, ext[0])
                if opp:
                    registered = False
                    log.info("matchmaker status room %s -> matched %s:%d", f.room, opp[0], opp[1])
                    self.post("candidate", f, opp, ext)
                    result = None
                    return
                if time.monotonic() - last_stun > STUN_S:
                    last_stun = time.monotonic()
                    now_ext = self.stun(f)
                    if now_ext and now_ext != ext:
                        log.info("STUN: mapping moved to %s:%d; registering again", now_ext[0], now_ext[1])
                        mm.timeout(f.room, ext[0])
                        registered, ext = False, now_ext
                        self.post("ext", ext)
                if f.role == ROLE_AUTO and time.monotonic() > until:
                    mm.timeout(f.room, ext[0])
                    log.info("matchmaker timeout room %s (trying a match again)", f.room)
                    registered, mode = False, "join"
                    continue
                f.stop.wait(1.0)
        except Exception as e:
            log.warning("FIND failed: %s: %s", type(e).__name__, e)
            result = F_FIND_ERROR
        finally:
            if registered and mm is not None and ext:
                try:
                    mm.status(f.room, ext[0])     # consume a match the peer's HELLO beat us to
                    mm.timeout(f.room, ext[0])
                    log.info("matchmaker timeout room %s (deregistered)", f.room)
                except Exception as e:
                    log.info("matchmaker timeout room %s failed: %s", f.room, e)
            if result is not None:
                self.post("find_end", f, result)

    def take_events(self):
        try:
            while self.L.wake_r.recv(256):
                pass
        except OSError:
            pass
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                return
            kind = ev[0]
            if kind == "stun":
                _, addr, holder, done = ev
                txid = os.urandom(12)
                self.stun_wait[txid] = (holder, done)
                try:
                    self.L.udp.sendto(stun_request(txid), addr)
                except OSError as e:
                    log.debug("STUN send: %s", e)
            elif kind == "ext":
                self.L.ext = ev[1]
            elif kind == "candidate":
                _, f, opp, ext = ev
                if f is not self.find:
                    continue
                lan = opp[1] if opp[0] == ext[0] else 0     # same public address: no hairpin assumed
                self.L.contact.add_candidate(tuple(opp), lan)
            elif kind == "mm":
                self.L.lobby.on_mm(*ev[1:])
            elif kind == "find_end":
                _, f, result = ev
                if f is self.find:
                    self.find = None
                    self.L.contact.cands = []
                    self.L.flags = (self.L.flags & ~(F_FINDING | F_RESULTS)) | result
                    log.info("FIND ended: %s", "error" if result == F_FIND_ERROR else "nobody found")


class FirstContact:
    """HELLO: how two helpers prove who they are and agree on a key. First contact (Diffie-Hellman, only to a candidate of
    ours), or proof of a token we hold: a recent peer's or an introduction's."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.dh_x = int.from_bytes(os.urandom(32), "big")
        self.dh_pub = pow(2, self.dh_x, DH_P).to_bytes(DH_LEN, "big")
        self.hs = {}                    # helper id -> Handshake
        self.firsts = {}                # ... -> its last first-contact one, though an introduction's may have replaced it
        self.cands = []                 # addresses we say HELLO to: Candidates
        self.next_idx = 1
        self.started = links.clock()
        self.relink_next = {}           # helper id -> when a recent peer is called again

    def _tokens(self, hid):
        """Tokens a HELLO from hid may prove: a live link's or a recent peer's, and a handshake's in progress."""
        out = []
        p = self.L.peers.get(hid)
        if p is not None and p.state != "gone":
            out.append(p.token)
        elif self.L.known.is_recent(hid):
            out.append(self.L.known.recent[hid]["token"])
        for h in (self.hs.get(hid), self.firsts.get(hid)):
            if h is not None and h.pending() and h.key not in out:
                out.append(h.key)
        return out

    def hello(self, addr, n, echo=NO_NONCE, key=None, first=False, reply=False, target=0, lan=False):
        ext = self.L.ext[1] if self.L.ext else 0
        flags = (HELLO_REPLY if reply else 0) | (HELLO_FIRST if first else 0) | (HELLO_LAN if lan else 0)
        head = struct.pack(">BBHH", self.L.version, flags, target, ext) + n + echo + (self.dh_pub if first else b"")
        mac = _mac(key, b"hello", self.L.hid, head)[:HELLO_MAC] if key else bytes(HELLO_MAC)
        self.L._sendto(DGRAM + bytes([D_HELLO]) + self.L.hid + head + mac, addr)
        self.L.stats["hello_tx"] += 1

    def say_hello(self, now):
        """To each candidate, again every HELLO_S; one that never answers is dropped, and a FIND may end with it."""
        for c in list(self.cands):
            if now >= c.deadline:
                self.cands.remove(c)
                why = HOUSE_WHY[self.L.household.mode()] if c.lan_target or self.L.household.path_blocked(c.addr) else ""
                log.info("candidate %s:%d did not answer HELLO in %.0fs: %s", c.addr[0], c.addr[1], CANDIDATE_S,
                         why or "not a switchboard")
                if c.lobby:
                    if self.L.lobby.look_cand == c.addr:
                        self.L.lobby.look_cand = None   # a dead helper's entry: look again
                    continue
                if self.L.finder.find and not self.cands:
                    f = self.L.finder.find
                    self.L.finder.find = None
                    log.info("FIND ended: nobody answered")
                    self.L.flags = (self.L.flags & ~(F_FINDING | F_RESULTS)) | F_FIND_NONE
                    if f.role != ROLE_DIRECT and self.L.ext:
                        threading.Thread(target=self.L.lobby.deregister, args=(f.room, self.L.ext[0]), daemon=True).start()
                continue
            if now >= c.next_hello:
                c.next_hello = now + HELLO_S
                if not self.L.household.path_blocked(c.addr):
                    self.hello(c.addr, c.n, first=True)
                if c.lan_target and self.L.household.mode() != "internet":
                    if not self.L.household.early(c.since, now):
                        self.L.intros.lan_hello(c.lan_target, c.n, first=True)

    def add_candidate(self, addr, lan_target=0):
        now = self.L.clock()
        for p in self.L.active():
            if p.addr == addr or (p.ext_ip == addr[0] and p.ext_port == addr[1]):    # as Lobby._candidate
                self.resolve(p)
                return
        self.cands.append(Candidate(addr, now, lan_target))

    def resolve(self, p):
        """The current find reached p: new since it started, or a peer we already had."""
        if not self.L.finder.find:
            return
        known = p.gen < self.L.finder.find.gen
        log.info("FIND reached %s%s", p.label(), " (already linked: no new link)" if known else "")
        self.L.finder.find.stop.set()
        self.L.finder.find = None
        self.cands = []
        self.L.flags = (self.L.flags & ~(F_FINDING | F_RESULTS)) | (F_FIND_KNOWN if known else F_FIND_FOUND)

    def first_candidate(self, addr, ext_port):
        lan = ipaddress.ip_address(addr[0]).is_private
        for c in self.cands:
            if c.addr == addr or (lan and c.lan_target and c.lan_target == ext_port):
                return c        # the matchmaker's answer, or that helper on our own LAN (one NAT, no hairpin)
        return None

    def loose_candidate(self, addr, ext_port):
        """A public address whose router rewrote the source port: the one candidate at its IP and claimed port."""
        if _private(addr[0]):
            return None
        hits = [c for c in self.cands if c.addr == (addr[0], ext_port)]
        return hits[0] if len(hits) == 1 else None

    def _pair_key(self, pub, hid):
        shared = pow(pub, self.dh_x, DH_P).to_bytes(DH_LEN, "big")
        return hashlib.sha256(b"sbl2 pair" + shared + min(hid, self.L.hid) + max(hid, self.L.hid)).digest()

    def _verify(self, key, hid, head, mac):
        return key is not None and hmac.compare_digest(_mac(key, b"hello", hid, head)[:HELLO_MAC], mac)

    def _keeps(self, hid, h, now):
        """First contact and an introduction may reach the same two helpers at once. As with two introductions the lower
        helper id keeps the one it heard first and the other follows, so both end on one key. Only for a moment: the
        other's answer may be lost."""
        return self.L.hid < hid and h.pending() and now - h.t < HS_KEEP_S

    def on_hello(self, hid, addr, body, now):
        if len(body) < 22:
            if not self.L.strangers.ignoring(addr, now):
                self.L.strangers.strike(addr, now, "a HELLO too short")
            return
        ver, flags, target, ext_port = struct.unpack(">BBHH", body[:6])
        if target and (self.L.ext is None or target != self.L.ext[1]):
            return                      # a LAN broadcast for another helper
        first, reply = flags & HELLO_FIRST, flags & HELLO_REPLY
        n, echo = body[6:14], body[14:22]
        off = 22 + (DH_LEN if first else 0)
        if len(body) != off + HELLO_MAC or n == NO_NONCE:
            if not self.L.strangers.ignoring(addr, now):
                self.L.strangers.strike(addr, now, "a malformed HELLO", ext_port)
            return
        head, mac = body[:off], body[off:]
        p = self.L.peers.get(hid)
        live = p if p is not None and p.state != "gone" else None
        if self.L.household.path_blocked(addr) and not (live and live.state == "linked" and live.addr == addr):
            if live is None or live.state != "linked":
                self.L.strangers.refuse(HOUSE_WHY[self.L.household.mode()], addr, ext_port)
            return
        if self.L.household.hold(hid, addr, body, live, now):
            return
        h = self.hs.get(hid)
        keys = self._tokens(hid)
        key = next((k for k in keys if self._verify(k, hid, head, mac)), None)
        authed = key is not None
        key = key or (keys[0] if keys else None)
        if not authed and first:
            cand = self.first_candidate(addr, ext_port)
            if live is not None:
                if cand is not None:
                    self.resolve(live)     # the find reached a player already linked: no second link
                return
            if h is not None and h.vouch is not None and self._keeps(hid, h, now):
                return
            loose = None if cand is not None else self.loose_candidate(addr, ext_port)
            cand = cand or loose
            if cand is None and self.L.strangers.ignoring(addr, now):
                return                      # struck out; a find of ours to it still gets through (cand)
            if cand is None and self.L.lobby.lan_ok(addr, flags, echo):
                if not self.L.strangers.lan_cand_ok(addr, now):
                    self.L.stats["lan_capped"] += 1
                    self.L.strangers.refuse("LAN first contacts arriving too fast", addr, ext_port)
                    return
                cand = Candidate(addr, now, lobby=True)
                if echo == self.L.lobby.lan_n:
                    cand.n = self.L.lobby.lan_n         # an answer to our announce: it echoes the announce's nonce
                self.cands.append(cand)
            if cand is None:
                self.L.strangers.refuse("first contact, but not from the player our find is reaching", addr, ext_port)
                return
            pub = int.from_bytes(body[22:22 + DH_LEN], "big")
            if not 1 < pub < DH_P - 1:
                self.L.strangers.refuse("bad first-contact key", addr, ext_port)
                # struck only from a LAN address
                self.L.strangers.strike(addr, now, "a bad first-contact key", ext_port)
                return
            old = self.firsts.get(hid)
            if (h is None or h.pub != pub) and old is not None and old.pub == pub:
                h = self.hs[hid] = old      # the key is there: no second key agreement
                h.t = now
            elif h is None or h.pub != pub:
                if not self.L.strangers.dh_ok(addr, now):
                    self.L.stats["dh_capped"] += 1
                    self.L.strangers.refuse("first contacts arriving too fast", addr, ext_port)
                    return
                h = Handshake(self._pair_key(pub, hid), cand.n, pub=pub, until=now + PENDING_S, t=now)
                self.hs[hid] = self.firsts[hid] = h
                h.lan = cand.addr != addr and loose is None
                if loose is not None:
                    log.info("HELLO from %s:%d answers our find's %s:%d (its router rewrote the port)", addr[0],
                             addr[1], cand.addr[0], cand.addr[1])
            key = h.key
            authed = self._verify(key, hid, head, mac)
            if echo != NO_NONCE and not authed:
                self.L.strangers.refuse("first-contact reply that does not match", addr, ext_port)
                self.L.strangers.strike(addr, now, "a first-contact reply that does not match", ext_port)   # as above
                return
        elif not authed:
            was = h.vouch if h is not None and live is None else None
            met = h is not None and h.pub is not None and live is None      # in a first contact with it
            alone = live is None and was is None and self.L.known.recent_at(hid, addr)     # it may not have our token
            v = self.L.intros.vouch_for(hid, head, mac) if key is None or was is not None or met or alone else None
            if was is not None and v is not None and v.addr != was.addr:
                v = None                    # not another introduction of the same helper
            if v is None:
                if not self.L.strangers.ignoring(addr, now):
                    self.L.strangers.refuse("wrong token for %s" % hid.hex()[:8] if keys else
                                          "no token we issued or were vouched", addr, ext_port)
                    self.L.strangers.strike(addr, now, "a HELLO with the wrong token" if keys else
                                          "a HELLO with no token of ours", ext_port)
                return
            if self.L.clock() < self.L.hung_up.get(hid, 0):
                self.L.strangers.refuse("introduced, but we hung up on it", addr, ext_port)
                return
            if was is not None and self.L.hid < hid:
                return      # introduced twice: the lower helper id keeps the first token it hears, the other follows it
            if met and self._keeps(hid, h, now):
                return
            if v.hid is None:
                v.hid, v.next_hello = hid, now + RELINK_FAST_S
            authed, key = True, v.token
            if h is None or h.key != key:
                h = self.hs[hid] = Handshake(key, v.n, vouch=v, until=v.until, t=now)
        if h is None or h.key != key:
            old = self.firsts.get(hid)
            h = self.hs[hid] = old if old is not None and old.key == key else Handshake(key)
        if live is not None and authed and live.sess_nonces == (n, echo):
            if not reply:               # its copy of our session's HELLO went missing
                self.hello(addr, echo, n, key, reply=True)
            if self.L.finder.find and (self.first_candidate(addr, ext_port) or self.loose_candidate(addr, ext_port)):
                self.resolve(live)
            return
        if authed and echo == h.n:
            self._establish(hid, addr, h, n, ext_port, ver, reply, now)
            return
        self.hello(addr, h.n, n, key, first=h.pub is not None)

    def _establish(self, hid, addr, h, theirs, ext_port, ver, reply, now):
        """hid proved the token on a HELLO answering our nonce: a new session (a new link, or a rekey)."""
        mine = h.n
        lo, hi = (mine, theirs) if self.L.hid < hid else (theirs, mine)
        sess = _mac(h.key, b"session", lo, hi)
        t = self.L.household.tries.pop(hid, None)
        why = HOUSE_LATE if t is not None and t[3] and _private(addr[0]) else ""
        if self.L.household.mode() == "auto" and self.L.ext:
            if why:
                # the next links do not wait for it (saved below)
                self.L.household.dead = (self.L.ext[0], self.L.wall())
                log.info("the public address did not answer from inside this house: Saturns here link over the home "
                         "network at once, and it is tried again after %.0f h", HOUSE_RETRY_S / 3600)
            elif addr[0] == self.L.ext[0] and self.L.household.dead:
                self.L.household.dead = None                          # it answers from inside after all
        p = self.L.peers.get(hid)
        moved = p is not None and p.state != "gone" and _private(p.addr[0]) != _private(addr[0])
        if p is not None and p.state != "gone":
            log.info("%s: new session (its helper restarted, or we did)", p.label())
            if p.state == "lost":
                p.state, p.since = "linked", now
                self.L.relay.back(p)
        else:
            if self.L.full():
                log.info("HELLO from %s:%d refused: %d peers already", addr[0], addr[1], MAX_PEERS)
                return
            if p is not None:
                del self.L.peers[hid]
            p = self.L.peers[hid] = Peer(self._new_idx(), hid, addr, now, h.key)
            p.ext_port = ext_port       # Lobby.linked compares it
            r = self.L.known.recent.get(hid)
            if h.pub is not None:
                p.found = p.intro_due = True
                p.gen = self.L.finder.gen if self.L.finder.find else 0
                if r is not None:
                    log.info("first contact again from %s: its old token and played mark are dropped", hid.hex()[:8])
                log.info("linked to %s (helper ver %d%s)", p.label(), ver, ", via LAN broadcast" if h.lan else "")
                self.resolve(p)
                self.L.lobby.linked(p)
            elif h.vouch is not None:
                p.vouched_by, p.name = h.vouch.by, h.vouch.name
                self.L.view.adopt_name(p, h.vouch.name)
                self.L.intros.lan_tries.pop(h.vouch.addr[1], None)
                by = self.L.peers.get(h.vouch.by)
                log.info("introduced link to %s (vouched for by %s)", p.label(), by.label() if by else h.vouch.by.hex())
            else:
                if r is not None:
                    p.name, p.played = r["name"], r["played"]
                self.L.stats["relinks"] += 1
                log.info("relinked to recent peer %s (helper ver %d%s)", p.label(), ver,
                         "; played with before" if p.played else "")
        at = (addr, h.vouch.addr if h.vouch is not None else addr)      # its router may have changed the port
        self.L.intros.vouched = [v for v in self.L.intros.vouched if v.hid != hid and v.addr not in at]
        p.sess, p.sess_nonces, p.ver = sess, (theirs, mine), ver
        p.tx_ctr = p.rx_max = p.rx_mask = p.rx_ctr = 0
        p.room_ctr = None
        p.addr, p.last_rx, p.ext_port, p.house_why = addr, now, ext_port, why
        if moved and self.L.household.is_member(p):
            log.info(self.L.household.line(p))
        self.firsts.pop(hid, None)
        self.hs[hid] = Handshake(h.key)  # a fresh nonce: a replay of this exchange proves nothing
        self.L.known.save_later()
        if not reply:
            self.hello(addr, mine, theirs, h.key, reply=True)
        self.L._info(p)

    def _new_idx(self):
        used = {p.idx for p in self.L.peers.values()}
        while self.next_idx in used or self.next_idx in (0, 0xFF):
            self.next_idx = self.next_idx % 254 + 1
        idx = self.next_idx
        self.next_idx = idx % 254 + 1
        return idx

    def expire(self, now):
        for hs in (self.hs, self.firsts):
            for hid, h in list(hs.items()):
                if h.until is not None and now >= h.until:
                    del hs[hid]

    def relink(self, now):
        """HELLO to recent peers we hold no link to (a restart on either side), as the matchmaker's answer would."""
        if self.L.full():
            return
        held = {p.addr: p for p in self.L.peers.values() if p.state == "linked"}
        taken = set(held) | {(a[0], p.ext_port) for a, p in held.items()}
        for hid, r in list(self.L.known.recent.items()):
            p = self.L.peers.get(hid)
            if (p is not None and p.state == "linked") or not self.L.known.is_recent(hid):
                continue
            addr = p.addr if p is not None else r["addr"]
            real = (addr[0], p.ext_port if p is not None else r.get("ext_port", 0))
            if not real[1] or real == addr or real in taken or _private(addr[0]):
                real = None             # else its forwarded port: its router may have dropped the one it rewrote to
            if addr in held and real is None:
                log.info("recent peer %s forgotten: %s holds its address %s:%d now", hid.hex()[:8],
                         held[addr].label(), addr[0], addr[1])
                self.L.known.forget(hid)
                continue
            if self.L.household.path_blocked(addr):
                continue
            if now < self.relink_next.get(hid, 0):
                continue
            fast = now - self.started < RELINK_FAST_FOR or (p is not None and now - p.since < RELINK_FAST_FOR)
            self.relink_next[hid] = now + (RELINK_FAST_S if fast else RELINK_SLOW_S)
            h = self.hs.get(hid)
            if h is not None and h.vouch is not None:
                continue                    # an introduction's exchange with it is under way
            if h is None or h.key != r["token"]:
                h = self.hs[hid] = Handshake(r["token"])
            if (_lan(addr[0]) and self.L.household.mode() == "auto" and self.L.household.ip() is None and
                    self.L.finder.stun_host and self.L.household.asked_stun is None and not self.L.lobby.mm_busy and
                    not self.L.household.inside()):
                self.L.household.asked_stun = now       # Automatic: our public address first, and we do not know it yet
                self.L.lobby.mm_issue("stun")
            if _lan(addr[0]) and self.L.household.first(now):
                # Automatic: a helper last linked on our LAN is called at our public address first, on its
                # forwarded port (an older state file has none: the port it has at home)
                t = self.L.household.tries.setdefault(hid, [now, None, None, False])
                ip, port = self.L.household.ip(), (p.ext_port if p is not None else r.get("ext_port", 0)) or addr[1]
                if ip is not None and (ip, port) not in taken:
                    t[3] = True
                    self.hello((ip, port), h.n, key=h.key)
                if now - t[0] < HOUSE_PUBLIC_S:
                    self.relink_next[hid] = min(self.relink_next[hid], t[0] + HOUSE_PUBLIC_S)
                    continue
            if addr not in held:
                self.hello(addr, h.n, key=h.key)
            if real:
                self.hello(real, h.n, key=h.key)
                if self.L.strangers.log_once(("relink", hid), now, INTRO_LOG_S):
                    log.info("recent peer %s at %s:%d is called at %s:%d too (its forwarded port)",
                             hid.hex()[:8], addr[0], addr[1], real[0], real[1])


class Introductions:
    """Two of our peers that are not linked yet hear of each other from us, with a token for both; and what we do when a
    peer introduces one to us."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.vouched = []               # those introduced to us: Vouches
        self.sent = {}                  # (hid, hid) -> when we last introduced that pair
        self.seen = {}                  # (hid, hid) -> when we first saw that pair unlinked
        self.lan_tries = {}             # public port -> introductions' LAN rounds sent to it, until one links

    def introduce(self, n):
        """An older helper (no member list) is introduced the version 5 way: to the players we played with."""
        if n.members is not None:
            return
        friends = [q for q in self.L.listed() if q is not n and q.played and q.state == "linked" and q.sess]
        for q in friends[:MAX_PEERS - 1]:
            if not self.pair(n, q):
                continue
            log.info("introduced %s to %s (played with them), and them to it", n.label(), q.label())

    def _addr(self, to, about):
        """Where to reaches about, or None while we cannot say."""
        addr = about.addr
        if _private(addr[0]) and not _private(to.addr[0]):
            if not (self.L.ext and about.ext_port):
                return None
            addr = (self.L.ext[0], about.ext_port)    # a helper on our LAN, as the outside reaches it
        elif about.ext_port and addr[0] == about.ext_ip:
            addr = (addr[0], about.ext_port)        # not the port its router gave its packets to us; its claim: port only
        return addr

    def pair(self, a, b):
        """Introduce a and b to each other; nothing is sent unless both halves can be (half is a 30 s dead end)."""
        if self._addr(a, b) is None or self._addr(b, a) is None:
            return False
        token = os.urandom(TOKEN_LEN)
        self._send(a, b, token)
        self._send(b, a, token)
        return True

    def _send(self, to, about, token):
        addr = self._addr(to, about)
        if addr is None:
            return False
        salt = os.urandom(8)
        pad = _mac(to.sess, b"intro", salt)
        nm = self.L.view.shown_name(about).encode("ascii", "replace")[:12]
        body = (salt + bytes(a ^ b for a, b in zip(token, pad)) + socket.inet_aton(addr[0]) +
                struct.pack(">H", addr[1]) + bytes([len(nm)]) + nm)
        for _ in range(3):
            self.L._send(D_INTRO, body, to)
        self.L.stats["intro_tx"] += 1
        return True

    def on_intro(self, p, body, now):
        if len(body) < 47 or self.L.out_of_lobby():
            return
        if not (p.members is not None or p.played or (p.found and now - p.since < INTRO_WINDOW_S)):
            log.info("introduction from %s ignored: not a player we have played with", p.label())
            return
        pad = _mac(p.sess, b"intro", body[:8])
        token = bytes(a ^ b for a, b in zip(body[8:40], pad))
        addr = (socket.inet_ntoa(body[40:44]), struct.unpack(">H", body[44:46])[0])
        name, _ = _lenstr(body, 46, 12)
        if name is None or any(v.token == token for v in self.vouched):
            return
        if not _helper_addr(addr) or addr in (tuple(self.L.ext or ()), self._bound()):
            if self.L.strangers.log_once(("intro to", addr), now, INTRO_LOG_S):
                log.info("introduction from %s to %s:%d ignored: no helper's address", p.label(), addr[0], addr[1])
            return
        if self.L.household.mode() == "internet" and _private(addr[0]):
            if self.L.strangers.log_once(("intro to", addr), now, INTRO_LOG_S):
                log.info("introduction from %s to %s:%d ignored: %s", p.label(), addr[0], addr[1],
                         HOUSE_WHY["internet"])
            return
        owner = next((q for q in self.L.peers.values() if q.addr == addr and q.state == "linked"), None)
        if owner is not None:
            key = ("intro of " + _shown(name), addr)        # two helpers behind one public address on one port
            shown = _shown(name).upper()
            same = owner.name and (shown == owner.name.upper() or shown.startswith(owner.name.upper() + "-"))
            if not same and self.L.strangers.log_once(key, now, INTRO_LOG_S):               # re-sent: once
                log.info("introduction of %s at %s:%d ignored: that address is already %s's (two helpers behind one "
                         "public address on one UDP port? give one its own --udp-port and forward it)",
                         _shown(name), addr[0], addr[1], owner.label())
            return
        if self.L.full():
            log.info("introduction from %s to %s ignored: %d peers already", p.label(), _shown(name), MAX_PEERS)
            return
        p.intros = [t for t in p.intros if now - t < VOUCH_S]
        if len(p.intros) >= INTROS_PER_PEER:
            if self.L.strangers.log_once(("intros from", p.hid), now, INTRO_LOG_S):
                log.info("introductions from %s ignored: %d in %.0f s", p.label(), INTROS_PER_PEER, VOUCH_S)
            return
        p.intros.append(now)
        self.L.stats["intro_rx"] += 1
        self.vouched = [v for v in self.vouched if now < v.until][-(MAX_PEERS - 1):] + [
            Vouch(token, addr, _shown(name), p.hid, now)]
        log.info("%s introduced %s at %s:%d", p.label(), _shown(name), addr[0], addr[1])
        self.L.contact.cands = [c for c in self.L.contact.cands if not (c.lobby and c.addr == addr)]
        if self.L.lobby.phase == "look" and self.L.lobby.look_cand == addr:
            self.L.lobby.look_cand, self.L.lobby.look_next = None, now  # a member after all: the look goes on past it

    def vouch_for(self, hid, head, mac):
        now = self.L.clock()
        for v in self.vouched:
            if now < v.until and v.hid in (None, hid) and self.L.contact._verify(v.token, hid, head, mac):
                return v
        return None

    def _bound(self):
        try:
            return tuple(self.L.udp.getsockname()[:2])
        except OSError:
            return None

    def say_hello(self, now):
        """To each helper introduced to us, until it answers or VOUCH_S are over."""
        for v in list(self.vouched):
            if now >= v.until:
                self.vouched.remove(v)
                log.info("introduction to %s at %s:%d ended: no link in %.0fs", v.name, v.addr[0], v.addr[1], VOUCH_S)
            elif now >= v.next_hello:
                v.next_hello = now + (HELLO_S if v.hid is None else RELINK_FAST_S)      # heard: an answer was lost
                if not self.L.household.path_blocked(v.addr):
                    self.L.contact.hello(v.addr, v.n, key=v.token)
                if v.hid is None and self.L.ext and v.addr[0] == self.L.ext[0] and self.L.household.mode() != "internet":
                    if not self.L.household.early(v.until - VOUCH_S, now):
                        self.vouch_lan(v, now)     # one household: our router may not hairpin

    def vouch_lan(self, v, now):
        if now < v.lan_next or v.lan_rounds >= LAN_HELLO_ROUNDS:
            return
        port = v.addr[1]
        if self.lan_tries.get(port, 0) >= LAN_HELLO_MAX:
            return
        busy = [w for w in self.vouched if w is not v and w.hid is None and w.lan_rounds and now < w.lan_next]
        if not v.lan_rounds and len(busy) >= LAN_HELLO_TARGETS:
            return
        v.lan_next, v.lan_rounds = now + LAN_HELLO_S, v.lan_rounds + 1
        if len(self.lan_tries) >= 4 * MAX_PEERS and port not in self.lan_tries:
            self.lan_tries.clear()
        self.lan_tries[port] = self.lan_tries.get(port, 0) + 1
        self.lan_hello(port, v.n, key=v.token)

    def lan_hello(self, target, n, key=None, first=False):
        """HELLO broadcast on our LAN for the helper whose public port is target (its LAN port may differ)."""
        for port in set(self.L.lobby.lan_ports) | set(self.L.broadcast_ports) | {target}:
            self.L.contact.hello((self.L.lobby.lan_addr, port), n, key=key, first=first, target=target)

    def mesh(self, now):
        """Introduce every two of our peers that are not linked to each other, if we are the lowest helper id
        linked to both (so one helper does it). Lists come in INFO; an older helper has none and is left out."""
        ps = [q for q in self.L.peers.values() if q.state == "linked" and q.sess and q.members is not None and
              not q.lflags & (L_FULL | L_LEFT)]
        for i, a in enumerate(ps):
            for b in ps[i + 1:]:
                key = (min(a.hid, b.hid), max(a.hid, b.hid))
                if b.hid in a.members or a.hid in b.members:
                    self.seen.pop(key, None)
                    continue
                if min((a.members & b.members) | {self.L.hid}) != self.L.hid:
                    continue
                if now - self.seen.setdefault(key, now) < MESH_SETTLE_S:
                    continue                # lists lag a second: another introduction may already be landing
                if now - self.sent.get(key, -1e9) < MESH_RETRY_S:
                    continue
                if self.pair(a, b):
                    self.sent[key] = now
                    log.info("introduced %s and %s", a.label(), b.label())
        if len(self.sent) + len(self.seen) > 4 * MAX_PEERS * MAX_PEERS:
            self.sent = {k: t for k, t in self.sent.items() if now - t < MESH_RETRY_S}
            self.seen = {}


class Lobby:
    """The one lobby everybody meets in: look once, then wait in the matchmaker's room so that newcomers find us; never
    while our Saturn is away. One member, the door, keeps the waiting entry."""

    def __init__(self, links, on, mm_sync):
        self.L = links  # type: Links
        self.on = on                    # --lobby
        self.joined = False
        self.phase = None               # "look" or "listen" while in the lobby
        self.look_kind = None           # "join", "heal" (once, if the join look found nobody) or "refresh"
        self.look_tries = self.look_nobody = 0
        self.look_next = 0.0
        self.look_cand = None
        self.need_heal = None           # the HEAL_S or ALONE_S a look waits for once our wait is in
        self.merge_at, self.merge_step, self.look_out = None, 0, False   # the heal ladder (MERGE_S)
        self.alone_n, self.look_own = 0, False      # looks made again after ALONE_S; this look took our own entry
        self.entry = False              # we believe the matchmaker holds a waiting entry for us
        self.entry_lost = False         # a look found nobody, not even it: the next status says who took it
        self.entry_ip = None
        self.door, self.door_seen = False, {}   # we are our lobby's door; hid -> when it became a door candidate
        self.next_status = self.next_rewait = self.heal_at = None
        self.mm_q = queue.Queue()
        self.mm_busy = 0
        self.mm_plan = []
        self.mm_sync = mm_sync
        self.mm_error = False
        self.mm_thread = None  # type: threading.Thread
        self.mm_issued = -1e9
        self.mm_retry_at = None
        self.stun_next = None
        self.lan_ports = LAN_PORTS
        self.lan_addr = "255.255.255.255"
        self.lan_n, self.lan_since, self.lan_next = NO_NONCE, 0.0, 0.0

    def join(self):
        self.joined, self.heal_at, self.need_heal = True, None, None
        self.merge_at, self.merge_step, self.alone_n = None, 0, 0
        self.lan_n, self.lan_since, self.lan_next = os.urandom(8), self.L.clock(), self.L.clock()
        log.info("joining the lobby in room %s", self.L.room)
        self.start_look("join")
        self.L._info_all()

    def start_look(self, kind, status=True):
        """match until we reach a helper we are not linked to. A waiting entry is read first and not timed out:
        a timeout is per address and would erase a household member's entry, which this look may be meant to find;
        if ours is the oldest, match hands us ourselves and we skip past it."""
        self.phase, self.look_kind, self.look_cand = "look", kind, None
        self.look_tries = self.look_nobody = 0
        self.look_out = self.look_own = False
        self.look_next = self.L.clock()
        if self.entry and status:
            self.mm_plan = ["status"]

    def leave(self, why):
        """Hang up on every lobby link (household links stay: they carry the stock-session guard)."""
        self.joined, self.phase, self.look_cand, self.heal_at = False, None, None, None
        self.merge_at, self.merge_step = None, 0
        self.L.rooms.leave_all(why)
        n = 0
        for p in list(self.L.peers.values()):
            if p.state == "gone" or self.L.household.is_member(p) or \
                    (self.L.relay.patch and self.L.relay.patch.hid == p.hid):
                continue
            self.L._bye(p)
            self.L._peer_ended(p, "we left the lobby")
            del self.L.peers[p.hid]
            self.L.known.forget(p.hid)
            n += 1
        self.L.contact.cands = [c for c in self.L.contact.cands if not c.lobby]
        self.L.intros.vouched = []
        log.info("left the lobby (%s): hung up on %d", why, n)
        self.L._info_all()

    def relook(self, why):
        if not self.joined or self.phase == "look" or self.mm_plan:
            return
        log.info("looking again (%s)", why)
        self.start_look("refresh")

    def lan_ok(self, addr, flags, echo):
        """First contact on our LAN while we are in the lobby: an announce, or the answer to ours."""
        return (self.joined and _private(addr[0]) and not self.L.full() and
                (flags & HELLO_LAN or (echo == self.lan_n and echo != NO_NONCE)))

    def lan_announce(self, now):
        if now < self.lan_next or self.L.household.mode() == "internet":
            return
        if self.L.ext is None and self.L.household.early(self.lan_since, now):
            return                      # Automatic: STUN first, so that the announce names our public port
        fast = now - self.lan_since < LAN_FAST_FOR
        self.lan_next = now + (LAN_FAST_S if fast else LAN_SLOW_S)
        for port in sorted(set(self.lan_ports) | {self.L.port}):
            self.L.contact.hello((self.lan_addr, port), self.lan_n, first=True, lan=True)

    def _door_candidate(self, p, now):
        if p.state != "linked" or not p.sess or p.members is None or now - p.last_rx > DOOR_QUIET_S:
            return False
        if p.lflags & (L_LOBBY | L_PRESENT | L_FULL | L_LEFT) != L_LOBBY | L_PRESENT:
            return False
        return p.ext_ip is None or not any(     # its household's Saturn may be in a stock wait (Household.blocked)
            q is not p and q.ext_ip == p.ext_ip and q.state == "linked" and q.members is not None and
            not q.lflags & L_PRESENT and q.absent < HOUSE_BLOCK_S for q in self.L.peers.values())

    def _update_door(self, now):
        """The lowest helper id among us and the linked lobby members that can wait is the lobby's door: only it
        keeps a matchmaker entry. Every member reads the same INFO flags, so they agree once the mesh settles."""
        seen = {}
        for p in self.L.peers.values():
            if self._door_candidate(p, now):
                seen[p.hid] = self.door_seen.get(p.hid, now)
        self.door_seen = seen
        door = all(h > self.L.hid or now - t < DOOR_SETTLE_S for h, t in seen.items())
        if door != self.door:
            self.door = door
            if self.joined:
                log.info("lobby door: %s", "us" if door else "another member")
            if door and self.joined and not self.entry:
                self.need_heal = HEAL_S     # a lobby that lost its door may have split: look once it waits

    def _want_entry(self):
        return (self.joined and self.phase == "listen" and self.L.presence.here and not self.L.full() and
                self.L.ext is not None and self.L.household.ok() and self.door)

    def mm_issue(self, op):
        now = self.L.clock()
        args = ()
        if op in ("match", "wait"):
            if self.L.ext is None:
                return
            args = (self.L.ext[0], self.L.ext[1])
        elif op in ("status", "timeout"):
            ip = self.entry_ip if op == "timeout" and self.entry_ip else (self.L.ext[0] if self.L.ext else None)
            if ip is None:
                return
            args = (ip,)
        if op == "wait":
            self.entry_ip = self.L.ext[0]
        if op == "status":
            self.next_status = now + POLL_S
        self.mm_issued = now
        self.mm_busy += 1
        self.L.stats["mm"] += 1
        if self.mm_sync:
            self._mm_run(op, args)
            return
        if self.mm_thread is None:
            self.mm_thread = threading.Thread(target=self._mm_worker, daemon=True)
            self.mm_thread.start()
        self.mm_q.put((op, args))

    def _mm_worker(self):
        while True:
            op, args = self.mm_q.get()
            if op is None:
                return
            self._mm_run(op, args)

    def _mm_run(self, op, args):
        try:
            r = self._stun_blocking() if op == "stun" else getattr(self.L.finder.service(), op)(self.L.room, *args)
            ok = True
        except Exception as e:
            r, ok = "%s: %s" % (type(e).__name__, e), False
        self.L.finder.post("mm", op, args, ok, r)

    def _stun_blocking(self):
        f = types.SimpleNamespace(stop=threading.Event())
        return self.L.finder.stun(f)

    def on_mm(self, op, args, ok, r):
        now = self.L.clock()
        self.mm_busy -= 1
        if not ok or (op == "stun" and r is None):
            if not self.mm_error:
                log.warning("matchmaker %s room %s failed: %s; trying again in 10 s", op, self.L.room,
                            r if op != "stun" else "no STUN answer")
            self.mm_error, self.mm_retry_at = True, now + 10.0
            self.mm_plan = []
            if op == "wait":
                self.entry, self.entry_lost = True, False       # it may have landed: the next look tells
                self.next_rewait = now
            return
        self.mm_error = False
        if op == "stun":
            if self.L.ext and tuple(r) != tuple(self.L.ext):
                log.info("STUN: mapping moved to %s:%d", r[0], r[1])
                if self.entry:
                    self.mm_plan = ["timeout", "wait"]
            self.L.ext = tuple(r)
            self.stun_next = now + REWAIT_S[0]
            self.L._info_all()
        elif op == "wait":
            self.entry, self.entry_lost = bool(r), False
            log.info("matchmaker wait room %s as %s:%d -> %s", self.L.room, args[0], args[1],
                     "waiting" if r else "refused")
            if r:
                self.next_status = now + POLL_S
                self.next_rewait = now + random.uniform(*REWAIT_S)
                if self.need_heal:
                    self.need_heal, self.heal_at = None, now + random.uniform(*self.need_heal)
            else:
                self.mm_retry_at = now + 10.0       # netlink.py says "refused" when it cannot connect
        elif op == "timeout":
            self.entry = self.entry_lost = False
            log.info("matchmaker timeout room %s", self.L.room)
        elif op == "status":
            if r:
                log.info("matchmaker status room %s -> matched %s:%d", self.L.room, r[0], r[1])
                if tuple(r) != tuple(self.L.ext or ()):   # our look took our own entry, then the wait failed
                    self._candidate(tuple(r))
            if self.entry_lost:                 # _want_entry says who waits again: not the plan, no timeout
                self.entry = self.entry_lost = False
                self.mm_plan = []
            elif r:
                if "wait" not in self.mm_plan and "timeout" not in self.mm_plan:
                    self.mm_plan.append("wait")     # popped from the queue: back to the end of it at once
        elif op == "match":
            log.info("matchmaker match room %s -> %s", self.L.room, "%s:%d" % tuple(r) if r else "nobody waiting")
            if self.phase != "look":
                return
            if r and self.L.ext and r[0] == self.L.ext[0]:
                self.entry = False          # an address has one entry: this was it, ours or a household member's
            if not r:
                self.look_nobody += 1
                if self.look_kind == "join" and self.look_nobody < 2:
                    self.look_next = now + LOOK_RETRY_S
                else:
                    self._end_look(nobody=True)
                    if self.entry:          # match hands out our own entry too: it is gone, or was just taken
                        self.entry_lost, self.mm_plan = True, ["status"]
            elif self.L.ext and tuple(r) == tuple(self.L.ext):
                self.look_own = True        # our own entry, popped: past it is the next waiter
                self.look_next = now
            elif self._candidate(tuple(r)):
                self.look_cand = tuple(r)
            elif self.look_kind == "join":
                self._end_look()            # a helper we already have: we are in its lobby
            else:
                self.look_next = now        # a member we already have, popped: try the next one

    def _end_look(self, nobody=False):
        if self.phase != "look":
            return
        self.need_heal = HEAL_S if nobody and self.look_kind == "join" else None
        if (nobody and self.look_kind == "heal" and self.look_own and self.alone_n < ALONE_TRIES and
                not any(p.state == "linked" for p in self.L.peers.values())):
            self.alone_n += 1
            self.need_heal = ALONE_S
        elif self.look_kind == "heal":
            if self.look_out:                   # it reached another clique: the ladder starts over
                self.merge_step = 0
            if self.merge_step < MERGE_STEPS:   # until that many heals in a row meet only our own clique
                self.merge_at = self.L.clock() + random.uniform(*MERGE_S) * 2 ** self.merge_step
                self.merge_step += 1
        self.phase, self.look_kind, self.look_cand = "listen", None, None

    def _candidate(self, addr):
        """True if addr is new to us and we are now saying HELLO to it."""
        for p in self.L.active():
            if p.addr == addr or (p.ext_ip == addr[0] and p.ext_port == addr[1]):
                return False
        if any(v.addr == addr for v in self.L.intros.vouched):
            return False                # being introduced: a first contact beside it would fight its handshake
        if any(c.addr == addr for c in self.L.contact.cands):
            return True
        lan = addr[1] if self.L.ext and addr[0] == self.L.ext[0] else 0     # same public address: no hairpin assumed
        self.L.contact.cands.append(Candidate(addr, self.L.clock(), lan, lobby=True))
        return True

    def linked(self, p):
        self.alone_n = 0
        self.L.contact.cands = [c for c in self.L.contact.cands if not (
            c.lobby and (c.addr in (p.addr, (p.addr[0], p.ext_port)) or (c.lan_target and c.lan_target == p.ext_port)))]
        if self.phase == "look" and self.look_cand is not None:
            self.look_out = True
            self._end_look()

    def tick(self, now):
        if self.L.ls and self.L.ls.active:
            self.L.presence.last_touch = now           # a lockstep game sends no POLLs: playing it is not being idle
        if not self.on:
            return
        if self.joined:
            why = None
            if not self.L.presence.online:
                why = "the player went offline"
            elif self.L.presence.touch_counts and now - self.L.presence.last_touch >= IDLE_LEAVE_S and self.L.rooms.room() is None:
                # a room member waiting for friends stays: idleness shows, it never drops a seat from a start
                why, self.L.presence.idle_left = "idle for %.0f minutes" % (IDLE_LEAVE_S / 60), True
            elif (not self.L.presence.here and not self.L.relay.playing() and self.L.presence.absent_since is not None and
                  now - self.L.presence.absent_since >= self.L.presence.away_hold_s()):
                why = "our Saturn has been away %.0f minutes" % ((now - self.L.presence.absent_since) // 60)
                self.L.presence.gone_left = True
            elif (not self.L.presence.here and self.L.presence.away_hold_s() > GONE_LEAVE_S and
                  self.L.presence.absent_since is not None and
                  not self.L.presence.hold_said and
                  now - self.L.presence.absent_since >= GONE_LEAVE_S):
                self.L.presence.hold_said = True
                log.info("our Saturn has been away %.0f minutes, %s: its room and seat are held up to %.0f minutes",
                         GONE_LEAVE_S / 60, "reconnecting" if self.L.presence.held_away() else "loading", LOAD_HOLD_S / 60)
            if why:
                self.leave(why)
        elif self.L.presence.online and self.L.presence.here and not self.L.presence.idle_left and not self.L.presence.gone_left:
            self.join()
        if self.joined:
            self.lan_announce(now)
        self._update_door(now)
        if self.mm_busy:
            return
        if self.entry and not (self.joined and self.L.presence.here and not self.L.household.blocked()):
            self.mm_plan = []
            self.mm_issue("timeout")       # never stay waiting while away: a stock wait may follow
            return
        if self.mm_retry_at is not None:
            if now < self.mm_retry_at:
                return
            self.mm_retry_at = None
        if now - self.mm_issued < MM_GAP_S and self.mm_plan != ["timeout"]:  # a taker now is lost
            return
        if self.mm_plan:
            if self.mm_plan[0] != "status" or self.next_status is None or now >= self.next_status:
                self.mm_issue(self.mm_plan.pop(0))
            return
        want = self._want_entry()
        if self.entry and not want and self.phase != "look":
            if not self.L.household.ok():
                self.entry = False      # a household member holds it now; its wait replaced ours
                log.info("the household's lobby entry is held by another helper")
            elif self.door:
                self.mm_issue("timeout")
            else:                       # another member is the door: a pairing made just now still reaches us
                self.mm_plan = ["status", "timeout"]
            return
        if not self.joined:
            return
        if self.L.finder.stun_host and (self.L.ext is None or (self.stun_next is not None and now >= self.stun_next and
                                                    not self.entry)):
            self.mm_issue("stun")
            return
        if self.L.ext is None:
            return
        if self.phase == "look":
            if self.look_cand is not None or now < self.look_next:
                return
            tries = LOOK_TRIES
            if self.look_kind == "heal":        # past every member of our own clique popped first
                tries = min(max(LOOK_TRIES, sum(1 for q in self.L.active() if q.state == "linked") + 1), MAX_PEERS + 1)
            if self.look_tries >= tries or self.L.full():
                self._end_look()
            else:
                self.look_tries += 1
                self.mm_issue("match")
                return
        if want and not self.entry:
            self.mm_issue("wait")
            return
        if not self.entry:
            # not the door: a member that found nobody still heals (match only), as the door would
            if self.door or self.phase != "listen" or not self.L.presence.here or self.L.full():
                return
            if self.need_heal:
                self.need_heal, self.heal_at = None, now + random.uniform(*self.need_heal)
        if self.heal_at is not None and now >= self.heal_at:
            self.heal_at = None
            # after ALONE_S the match goes first: a status waits for its POLL_S step, where such looks meet again
            self.start_look("heal", status=not self.alone_n)
        elif self.merge_at is not None and now >= self.merge_at:
            self.merge_at = None
            self.start_look("heal")
        elif not self.entry:
            return
        elif now >= self.next_rewait:
            if self.L.finder.stun_host:
                self.stun_next = now
            self.start_look("refresh")
        elif now >= self.next_status:
            self.mm_issue("status")

    def deregister(self, room, ip):
        try:
            self.L.finder.service().timeout(room, ip)
            log.info("matchmaker timeout room %s (deregistered)", room)
        except Exception as e:
            log.info("matchmaker timeout room %s failed: %s", room, e)


class Links:
    """Peer links on one UDP socket; driven by the Server's loop (tick + on_readable)."""

    silence_log = True                  # --silence-log: a Saturn silent mid-game is logged (SessionLog.silence_watch)
    active_player = True                # --active-player: this helper's as the lockstep host (OwnTurn.want)
    debug_remote = False                # --debug-remote: ctl may hold our Saturn's pad in a lockstep game

    def __init__(self, port=DEFAULT_UDP_PORT, host="0.0.0.0", room=DEFAULT_ROOM, matchmaker=None,
                 stun=DEFAULT_STUN, clock=time.monotonic, broadcast_ports=(DEFAULT_UDP_PORT,), state_file=None,
                 wall=time.time, lobby=False, udp=None, mm_sync=False):
        self.clock = clock
        self.wall = wall
        if udp is None:
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            udp.bind((host, port))
            udp.setblocking(False)
        self.udp = udp
        self.port = self.udp.getsockname()[1]
        self.known = KnownPeers(self, state_file)
        self.presence = Presence(self)
        self.strangers = Strangers(self)
        self.household = Household(self)
        self.lists = GameLists(self)
        self.view = PlayerView(self)
        self.partner = Partner(self)
        self.relay = ClassicRelay(self)
        self.finder = Finder(self, matchmaker, stun)
        self.contact = FirstContact(self)
        self.intros = Introductions(self)
        self.lobby = Lobby(self, lobby, mm_sync)
        self.hid = self.known.load()
        self.dgram_error_log = 0.0      # when the next datagram error may be logged with its traceback
        self.room = room
        self.broadcast_ports = broadcast_ports
        self.peers = {}  # type: dict[bytes, Peer]
        self.local = {"name": "", "game": 0, "title": "", "where": W_AWAY, "partner": NO_HID, "pick": 0}  # type: dict
        self.line = SaturnLine()        # to our own Saturn
        self.info_seq = 0
        self.flags = 0
        self.ext = None
        self.wake_r, self.wake_w = socket.socketpair()
        self.wake_r.setblocking(False)
        self.wake_w.setblocking(False)
        self.notes = Notes(self)
        self.stats = dict(tx=0, rx=0, info_tx=0, info_rx=0, hello_tx=0, bye_tx=0, ignored=0, go_tx=0, data_tx=0,
                          data_rx=0, relinks=0, refused=0, bad_tag=0, replayed=0, intro_tx=0, intro_rx=0, mm=0,
                          struck=0, blocked=0, dh_capped=0, lan_capped=0, dgram_errors=0)
        # the lobby
        self.xcaps = X_PADW4 | X_VIA    # INFO's capability bits we always announce
        self.version = VERSION          # the helper version our HELLO announces
        self.edge_paths = {}            # Per player, as lockstep host: a seat's helper -> (when, its last budget)
        self.sync = "host"              # --sync: "edge" starts a lockstep session edge-decided when every helper can
        self.chores_t = 0.0             # in a game: when the lobby and rooms are looked over next (0: in this pass)
        self.hung_up = {}               # hid -> until when we refuse it (INFO lists it so nobody introduces it)
        # asking to play, and the pending start
        self.partner.want, self.partner.want_t, self.partner.want_done_t, self.partner.want_until = 0, 0, 0, None
        self.on_want = lambda game: None    # the partner picked a game: the Helper loads it if it can
        self.on_game_over = lambda game, why: None      # a game our Saturn was playing ended
        self.hook_reset = lambda game: False            # a switch to game: our Saturn's hook resets it (no launcher)
        self.leave_to_room = lambda: False              # our Saturn leaves its game: True when we load a disc for it
        self.retry_boot = lambda game: None             # our Saturn's game never ran: how its disc loads again, or None
        self.reset_needed = False                       # a switch left our Saturn in the old game: its player resets
        self.edge_own = None            # Per player: (when, our path's time), what our next game starts at
        self.played = set()             # (room, start stamp, hid): that member played in that start
        self.games_source = lambda: (0, [], True)   # (gen, [(id, title)], plain)
        self.ls = None  # type: Lockstep  # when a session file is given (or a room starts one)
        self.lag_probe = None           # --lag-probe's scenario (LagProbe.parse), for every session
        self.lt = None                  # the Helper's LinkTest
        self.my_save = None             # our Saturn's save for its disc (b"": it has none), from SAVE_PUT
        self.my_packed = None           # ... as save_pack makes it, when our Saturn sent it so
        self.my_save_game = 0
        self.save_due = False           # our Saturn said it sends one (HELLO cap) and has not yet
        self.save_total = 0             # its size, from the first SAVE_PUT on (0: none, or not known yet)
        self.save_t = 0.0               # when our Saturn's last save frame (SAVE_PUT, SAVE?) came: a START waits from it
        self.start_cancelled = lambda game, why: None   # a room's start ended before our Saturn's GO
        self.has_menu = lambda: False   # our Saturn is on a disc that can go back to Aether's menu
        self.going_home = lambda: False     # ... and is on its way there
        self.ram4 = False               # our Saturn's last HELLO said that the 4 MB RAM cartridge is in
        self.rooms_client = False       # our Saturn's program shows rooms
        self.menu_ver = 0               # the version of the menu our Saturn is on (it loads discs itself), else 0
        self.card_unread = False        # that menu says its card did not answer
        self.pings_client = False       # our Saturn says CAP_PINGS (or is Aether's menu): STATE / ROOM carry pings
        self.roster_client = False      # our Saturn says CAP_ROSTER: STATE's roster gen, pings in PING_STEPS
        self.seats_client = False       # our Saturn says CAP_ROOM_SEATS
        self.links_client = False       # ... CAP_LINKS
        self.status_client = False      # our Saturn is STATUS_SATURN_VERSION: ROOM rows' status byte, the new lobby codes
        self.rooms = Rooms(self)
        self.news = PlayerNews(self)
        self.rooms.upkeep.restarted(self.known.was_in_room)
        self.disc = None                # (game, (files, whole) our Saturn sent, (files, whole) of its file here)
        self.discs = DiscCheck(self)
        self.file_ids = lambda game, fresh=False: None  # the pair of the disc file this helper would load (the Helper's)
        self.versions = RoomVersions(self)

    # -- sending --

    def _sendto(self, data, addr):
        try:
            self.udp.sendto(data, addr)
            self.stats["tx"] += 1
        except OSError as e:
            log.debug("send to %s:%d: %s", addr[0], addr[1], e)

    def _send(self, dtype, body, p):
        """An authenticated datagram on p's link: counter, body, tag."""
        if p.sess is None:
            return
        p.tx_ctr += 1
        data = DGRAM + bytes([dtype]) + self.hid + struct.pack(">I", p.tx_ctr) + body
        self._sendto(data + _mac(p.sess, data)[:TAG_LEN], p.addr)

    def _info(self, p):
        self.info_seq += 1
        L = self.local
        if p.ver >= LOBBY_HELPER_VERSION:
            ready = [self.partner.ready_for] if self.partner.ready_for else []
        else:
            ready = [self.partner.asked] if self.partner.asked else []  # an older helper reads it as READY in its game
        body = (struct.pack(">IBII", self.info_seq, self.presence.where(), L["game"], self.partner.epoch) +
                _pack_str(L["name"], 12) + _pack_str(L["title"], TITLE_MAX) + bytes([len(ready)]) + b"".join(ready) +
                L["partner"] + struct.pack(">I", L["pick"]))
        gen, _, plain = self.games_source()
        now = self.clock()
        members = [q.hid for q in self.peers.values() if q.state == "linked" and q.sess][:MAX_PEERS]
        members += [h for h, t in self.hung_up.items() if now < t and h not in members][:MAX_PEERS]
        ext = socket.inet_aton(self.ext[0]) if self.ext else bytes(4)
        body += (bytes([self._lflags(plain)]) + struct.pack(">H", self.presence.absent_s()) + ext +
                 (self.partner.asked or NO_HID) +
                 struct.pack(">IIB", self.partner.want, self.partner.want_t if self.partner.want_picked else 0,
                             gen & 0xFF) +
                 bytes([len(members)]) + b"".join(members))
        # then our stamp, the echo of its last one and how long we held it (ms): its round trip to us. An
        # older helper stops reading at the members.
        hold = min(0xFFFF, int((now - p.echo_at) * 1000)) if p.echo else 0
        xf = (X_RETURNING if self.presence.returning else 0) | (X_RECONNECTING if self.presence.away_said() else 0) | \
            (X_EDGE if self.sync == "edge" else 0) | self.xcaps | self.lists.menu_flags()
        body += struct.pack(">IIH", self._ms(now), p.echo, hold) + bytes([xf])
        body += struct.pack(">H", self.ext[1] if self.ext else 0)     # HELLO's may predate our STUN answer
        body += bytes([self.conn_of(self.hid), min(255, -(-self.line.ms // 4))])      # and its line, in 4 ms, up
        body += bytes([HAS_RAM4 if self.ram4 else 0])
        self._send(D_INFO, body, p)
        self.stats["info_tx"] += 1
        p.next_info = self.clock() + INFO_S
        if self.disc and (p.disc_sent is None or p.disc_sent[0] != self.disc or now - p.disc_sent[1] >= DISC_RESEND_S):
            self._send_disc(p, now)

    def _send_disc(self, p, now):
        g, sat, f = self.disc
        self._send(D_DISC, struct.pack(">IIIII", g, sat[0], sat[1], f[0], f[1]), p)
        p.disc_sent = (self.disc, now)

    def set_disc(self, game, sat, here):
        """Our Saturn said HELLO from game: sat, the (files, whole) ids it sent, here, those of the disc file on this
        host (0: unknown)."""
        d = (game, tuple(sat), tuple(here))
        self.versions.disc_said(game, d[1])
        if d == self.disc:
            return
        self.disc = d
        now = self.clock()
        for p in self.peers.values():
            if p.state == "linked" and p.sess:
                self._send_disc(p, now)
        self.discs.check()

    def _on_disc(self, p, body):
        if len(body) < 20:
            return
        g, s0, s1, f0, f1 = struct.unpack(">IIIII", body[:20])
        d = (g, (s0, s1), (f0, f1))
        if d != p.disc:
            p.disc = d
            self.discs.check()

    @staticmethod
    def _ms(now):
        return (int(now * 1000) & 0xFFFFFFFF) or 1

    def _lflags(self, plain):
        now = self.clock()
        f = (L_LOBBY if self.lobby.joined else 0) | (L_PRESENT if self.presence.here else 0)
        f |= L_LOADING if self.presence.loading or self.presence.returning else 0
        f |= L_PLAIN if plain else 0
        f |= L_FULL if self.full() else 0
        f |= L_ROOMS if self.rooms_client else 0
        f |= L_LEFT if self.out_of_lobby() else 0
        if self.presence.here and self.presence.touch_counts and now - self.presence.last_touch >= IDLE_S:
            f |= L_IDLE
        return f

    def _bye(self, p, reason=BYE_HANGUP):
        for _ in range(3):
            self._send(D_BYE, bytes([reason]), p)
        self.stats["bye_tx"] += 3

    def _info_all(self):
        for p in self.peers.values():
            if p.state in ("linked", "lost"):
                self._info(p)

    def set_local(self, **kw):
        changed = {k: v for k, v in kw.items() if self.local.get(k) != v}
        if not changed:
            return
        self.local.update(changed)
        self.chores_t = 0.0
        self._note_play(self.hid, self.local["where"])
        self.partner.update_ready(quiet=True)
        self._info_all()
        self.relay.try_match()

    # -- the Saturn's requests --

    def active(self):
        return [p for p in self.peers.values() if p.state != "gone"]

    def listed(self):
        return sorted(self.peers.values(), key=lambda p: p.idx)

    def out_of_lobby(self):
        return self.lobby.on and not self.lobby.joined

    def conn_of(self, hid):
        """How that player's Saturn is connected: CONN_*, with CONN_FAST."""
        if hid != self.hid:
            p = self.peers.get(hid)
            return p.conn if p is not None else CONN_UNKNOWN
        return self.line.kind

    def _note_play(self, hid, where):
        r = self.rooms.room_of(hid) if where == W_PLAYING else None
        if r is not None and r.start:
            self.played.add((r.rid, r.start["stamp"], hid))

    def drop(self, idx):
        hit = [p for p in self.peers.values() if idx == 0xFF or p.idx == idx]
        for p in hit:
            if p.state != "gone":
                self._bye(p)
            self._peer_ended(p, "we hung up")
            del self.peers[p.hid]
            self.known.forget(p.hid)
            self.hung_up[p.hid] = self.clock() + RECENT_S
            log.info("hung up on %s", p.label())
        return bool(hit)

    def full(self):
        return len(self.active()) >= MAX_PEERS

    def shutdown(self):
        if self.finder.find:
            self.finder.find.stop.set()
        self.relay.end("helper stopping")
        in_room = self.rooms.room() is not None
        self.rooms.leave_all("helper stopping")
        self.known.save(in_room)       # the next start tells its player the room did not come with it
        for p in self.peers.values():
            if p.state != "gone":
                self._bye(p, BYE_STOPPING)
        if self.lobby.entry and self.lobby.entry_ip:
            t = threading.Thread(target=self.lobby.deregister, args=(self.room, self.lobby.entry_ip), daemon=True)
            t.start()
            t.join(3.0)
            self.lobby.entry = False
        self.lobby.mm_q.put((None, ()))
        log.info("links closed: %s", " ".join("%s %d" % kv for kv in sorted(self.stats.items())))

    # -- the loop side --

    def on_readable(self, sock):
        if sock is self.wake_r:
            self.chores_t = 0.0
            self.finder.take_events()
            return
        addr = None
        for _ in range(UDP_READS):
            try:
                data, addr = self.udp.recvfrom(2048)
                self._datagram(data, addr)
            except (BlockingIOError, InterruptedError):
                return
            except OSError as e:
                log.debug("recv: %s", e)
                return
            except Exception:                   # one datagram's bug must not stop the helper
                self.stats["dgram_errors"] += 1
                now = self.clock()
                if now >= self.dgram_error_log:     # the log is on our disk: a traceback now and then
                    self.dgram_error_log = now + DGRAM_ERROR_LOG_S
                    log.exception("datagram from %s ignored after an error (%d so far)", addr,
                                  self.stats["dgram_errors"])
                if addr is not None:
                    self.strangers.strike(addr, now, "a datagram that raised")

    def _datagram(self, data, addr):
        now = self.clock()
        if data[4:5] not in LS_STREAM:
            self.chores_t = 0.0
        if data[:4] != DGRAM:
            got = stun_parse(data)
            if got and got[0] in self.finder.stun_wait:
                holder, done = self.finder.stun_wait.pop(got[0])
                holder["addr"] = got[1]
                done.set()
            else:
                self.stats["ignored"] += 1
            return
        if len(data) < 13:
            if not self.strangers.ignoring(addr, now):
                self.stats["ignored"] += 1
                self.strangers.strike(addr, now, "a datagram too short")
            return
        dtype, hid = data[4], bytes(data[5:13])
        if hid == self.hid:
            return
        if dtype == D_HELLO:
            self.contact.on_hello(hid, addr, bytes(data[13:]), now)
            return
        p = self.peers.get(hid)
        if p is None or p.state == "gone" or p.sess is None or len(data) < 17 + TAG_LEN:
            self.stats["ignored"] += 1
            return
        if not hmac.compare_digest(_mac(p.sess, data[:-TAG_LEN])[:TAG_LEN], data[-TAG_LEN:]):
            if not self.strangers.ignoring(addr, now):
                self.stats["bad_tag"] += 1
                self.strangers.strike(addr, now, "a datagram whose tag does not match")
            return
        p.rx_ctr = struct.unpack(">I", data[13:17])[0]
        if not self._fresh(p, p.rx_ctr):
            self.stats["replayed"] += 1
            return
        body = bytes(data[17:-TAG_LEN])
        self.stats["rx"] += 1
        p.last_rx = now
        if p.addr != addr:
            log.info("%s moved to %s:%d", p.label(), addr[0], addr[1])
            p.addr = addr
        if p.state == "lost" and dtype != D_BYE:
            log.info("%s is back after %.1fs", p.label(), now - p.since)
            self.chores_t = 0.0
            p.state, p.since = "linked", now
            self.relay.back(p)
        if dtype == D_INFO:
            self._on_info(p, body)
        elif dtype == D_GO:
            self.relay.on_go(p, body)
        elif dtype == D_DATA:
            self.relay.on_data(p, body)
        elif dtype == D_HANGUP:
            self.relay.on_hangup(p, body)
        elif dtype == D_INTRO:
            self.intros.on_intro(p, body, now)
        elif dtype == D_DECLINE:
            self.partner.on_decline(p)
        elif dtype == D_GAMES_Q:
            self.lists.on_question(p, body)
        elif dtype == D_GAMES:
            self.lists.on_games(p, body)
        elif (D_LS_START <= dtype <= D_LS_END or
              dtype in (D_LS_HEALTH, D_LS_MAP, D_LS_SEAT, D_LS_SAVE, D_LS_STOP, D_LS_EDGE, D_LS_LOCAL,
                        D_LS_ACT)) and self.ls:
            self.ls.on_datagram(dtype, p, body)
        elif dtype == D_LT and self.lt:
            self.lt.on_datagram(p, body)
        elif dtype == D_ROOM:
            self.rooms.messages.on_room(p, body)
        elif dtype == D_ROOM_REQ:
            self.rooms.messages.on_request(p, body)
        elif dtype == D_ROOM_NO:
            self.rooms.messages.on_refusal(p, body)
        elif dtype == D_NOTE:
            self.notes.on_datagram(p, body)
        elif dtype == D_DISC:
            self._on_disc(p, body)
        elif dtype == D_PICK:
            self.versions.on_pick(p, body)
        if p.intro_due and dtype == D_INFO:
            p.intro_due = False         # its first INFO: it holds the session too, and we know its name
            self.intros.introduce(p)
        elif dtype == D_BYE:
            if body[:1] == bytes([BYE_STOPPING]):
                if p.state == "linked":
                    p.state, p.since = "lost", now
                    p.last_rx = now - LOSS_S
                    log.info("%s: its helper is stopping (BYE); kept to relink", p.label())
                    self._peer_ended(p, "its helper stopped")
                return
            p.state, p.since = "gone", now
            log.info("%s hung up (BYE)", p.label())
            self._peer_ended(p, "it hung up")
            self.known.forget(p.hid)

    @staticmethod
    def _fresh(p, ctr):
        """False for a counter this session has already seen (a replay) or one too old to tell."""
        if ctr > p.rx_max:
            shift = ctr - p.rx_max
            p.rx_mask = ((p.rx_mask << shift) | 1) & ((1 << REPLAY_WINDOW) - 1) if shift < REPLAY_WINDOW else 1
            p.rx_max = ctr
            return True
        d = p.rx_max - ctr
        if d >= REPLAY_WINDOW or (p.rx_mask >> d) & 1:
            return False
        p.rx_mask |= 1 << d
        return True

    def mark_played(self, p):
        if not p.played:
            p.played = True
            log.info("played with %s: it may now be introduced to newcomers", p.label())
            self.known.save_later()

    def _on_info(self, p, body):
        if len(body) < 13:
            return
        _seq, where, game, epoch = struct.unpack(">IBII", body[:13])
        name, off = _lenstr(body, 13, 12)
        title, off = _lenstr(body, off, TITLE_MAX)
        if name is None or title is None:
            return
        n = body[off] if off < len(body) else 0
        if off + 1 + 8 * n > len(body):
            return
        ready = {bytes(body[off + 1 + 8 * i:off + 9 + 8 * i]) for i in range(n)}
        off += 1 + 8 * n
        partner = bytes(body[off:off + 8]) if off + 8 <= len(body) else NO_HID
        pick = struct.unpack(">I", body[off + 8:off + 12])[0] if off + 12 <= len(body) else 0
        off += 12
        if off + 25 <= len(body):
            lflags, absent = body[off], struct.unpack(">H", body[off + 1:off + 3])[0]
            ext_ip = socket.inet_ntoa(body[off + 3:off + 7])
            ask = bytes(body[off + 7:off + 15])
            want, want_t, ggen = struct.unpack(">IIB", body[off + 15:off + 24])
            m = body[off + 24]
            if off + 25 + 8 * m > len(body):
                return
            house = self.household.is_member(p)
            p.members = {bytes(body[off + 25 + 8 * i:off + 33 + 8 * i]) for i in range(m)}
            at = off + 25 + 8 * m
            if at + 10 <= len(body):    # its stamp, our echoed one and its hold: a round trip
                now = self.clock()
                theirs, echo, hold = struct.unpack(">IIH", body[at:at + 10])
                p.echo, p.echo_at = theirs, now
                x = (self._ms(now) - echo - hold) & 0xFFFFFFFF
                if echo and x < 60000:
                    p.rtt = x / 1000.0 if p.rtt is None else 0.8 * p.rtt + 0.2 * x / 1000.0
                    p.rtt_samples.append((now, x / 1000.0))
            p.xflags = body[at + 10] if at + 11 <= len(body) else 0
            ext_port = struct.unpack(">H", body[at + 11:at + 13])[0] if at + 13 <= len(body) else 0
            p.ext_port = ext_port or p.ext_port
            p.conn = body[at + 13] if at + 14 <= len(body) else 0
            p.line_ms = body[at + 14] * 4 if at + 15 <= len(body) else 0
            p.ram4 = bool(at + 16 <= len(body) and body[at + 15] & HAS_RAM4)
            p.lflags, p.absent = lflags, absent
            p.ext_ip = ext_ip if ext_ip != "0.0.0.0" else None
            if p.ext_ip != p.addr[0] and _global(p.addr[0]):
                p.ext_ip = None         # only a claim: from outside it is the address we see, or nobody's
            if not house and self.household.is_member(p):
                log.info(self.household.line(p))
            p.ask = ask if ask != NO_HID else None
            p.want, p.want_t, p.games_gen = want, want_t, ggen
        else:                           # an older helper: its ready_for is its READY in its own game
            p.members, p.lflags, p.absent, p.ext_ip, p.xflags, p.conn, p.line_ms = None, 0, ABSENT_NEVER, None, 0, 0, 0
            p.ram4 = False
            p.ask = self.hid if self.hid in ready else (next(iter(ready)) if ready else None)
            p.want = game if self.hid in ready else 0
        r = self.rooms.room_of(p.hid) if p.xflags & X_NO_MEMORY else None
        # one that comes this soon after a pick may still speak of the game before
        p.small_for = r.game if r is not None and self.clock() - r.game_t >= INFO_S else 0
        if p.ask != self.hid:
            p.hide_ask = False
        self.stats["info_rx"] += 1
        name, title = _shown(name), _shown(title)
        they = self.hid in ready
        if (name, where, game, title, partner, they, pick) != (p.name, p.where, p.game, p.title, p.partner,
                                                               self.hid in p.ready_for, p.pick):
            what = {W_CONNECTING: "connecting", W_SWITCHBOARD: "in the switchboard" if game else "in a menu",
                    W_AWAY: "away",
                    W_PLAYING: "playing with us" if partner == self.hid else "playing with someone else"}
            log.info("%s: %s %s %08X %r%s%s", p.label(), name, what.get(where, where), game, title,
                     "; picked %08X" % pick if pick else "", "; ready to start with us" if they else "")
        if where == W_PLAYING and p.where == W_SWITCHBOARD and game == p.game:
            p.play_t = self.clock()
        p.name, p.where, p.game, p.title, p.pick = name, where, game, title, pick
        self._note_play(p.hid, where)
        p.ready_for, p.epoch, p.partner = ready, epoch, partner
        pt = self.relay.patch
        if pt and pt.hid == p.hid:
            if where == W_PLAYING and partner == self.hid:
                pt.peer_joined = True
                if pt.active:
                    self.mark_played(p)
            elif pt.peer_joined and pt.held_since is not None:
                self.relay.end_held("it left the game")
            elif pt.peer_joined and pt.active and not pt.peer_left:
                pt.peer_left = True
                self.on_game_over(pt.game, "%s left the game" % p.label())
        if pt and not pt.active and pt.hid == p.hid and not self.partner.they_ready(p):
            self.relay.end("it is no longer ready")
        self.partner.adopt(p)
        if (p.members is not None and not p.lflags & L_PLAIN and p.games_have != p.games_gen and
                self.clock() - p.games_asked > GAMES_ASK_S):
            p.games_asked = self.clock()
            self._send(D_GAMES_Q, bytes([p.games_gen & 0xFF]), p)
        if p.lflags & L_PLAIN:
            p.games, p.games_have = None, p.games_gen
        self.partner.update_ready()
        self.relay.try_match()

    def _peer_by_idx(self, idx):
        for p in self.peers.values():
            if p.idx == idx and p.state != "gone":
                return p
        return None

    def _peer_ended(self, p, why):
        if self.relay.patch and self.relay.patch.hid == p.hid:
            self.relay.end(why)
        if self.partner.asked == p.hid:
            self.partner.forget()
        if self.partner.ready_for == p.hid:
            self.partner.clear_ready(why)

    def tick(self):
        now = self.clock()
        try:
            self._look_round(now)
        finally:                        # a fault in the lobby does not stop a game: its frames go out here
            if self.ls:
                self.ls.tick()
        self.relay.log_late(now)
        self.known.tick(now)

    def _look_round(self, now):
        """Everything that waits for a moment: calls to other helpers, lost peers, what a start or a return waits for."""
        self.discs.tick(now)
        self.household.tick(now)
        self.contact.say_hello(now)
        self.intros.say_hello(now)
        self.contact.expire(now)
        if self.strangers.lines[2]:
            self.strangers.window(now)   # the refused-HELLO lines not logged, once their window ends
        self._watch_peers(now)
        self.relay.tick(now)
        self.partner.tick(now)
        if self.presence.returning and now >= self.presence.returning_until:
            self.presence.set_returning(False)
        if now >= self.chores_t or not self._game_runs():
            self.chores_t = now + CHORES_S
            self._chores(now)
        self.relay.try_match()

    def _watch_peers(self, now):
        for p in list(self.peers.values()):
            if p.state == "linked" and now - p.last_rx > LOSS_S:
                p.state, p.since, self.chores_t = "lost", now, 0.0
                log.info("lost %s: silent for %.1fs", p.label(), now - p.last_rx)
                self.known.save_later()
                if self.relay.patch and self.relay.patch.active and self.relay.patch.hid == p.hid:
                    self.relay.hold("peer lost", hang_up=True, lost=True)
                    if self.partner.ready_for == p.hid:
                        self.partner.clear_ready("peer lost")
                else:
                    self._peer_ended(p, "peer lost")
            elif p.state == "lost" and now - p.since > LOST_KEEP_S:
                if self.relay.patch and self.relay.patch.hid == p.hid:
                    self.relay.end_held("peer forgotten")
                del self.peers[p.hid]
                log.info("forgot %s", p.label())
                continue
            elif p.state == "gone" and now - p.since > GONE_KEEP_S:
                del self.peers[p.hid]
                continue
            if p.state != "gone" and now >= p.next_info:
                if p.state == "linked" and not p.rx_max and p.sess_nonces:      # our last HELLO may be lost: again
                    self.contact.hello(p.addr, p.sess_nonces[1], p.sess_nonces[0], p.token, reply=True)
                self._info(p)

    def _game_runs(self):
        """Our Saturn is in a lockstep game that nobody is starting or stopping."""
        ls, r = self.ls, self.rooms.room()
        return ls is not None and ls.sid is not None and ls.active and ls.leaving.stop is None and \
            (r is None or r.phase == PH_PLAYING)

    def _chores(self, now):
        """What looks only at the clock and at lists. In a running game it waits CHORES_S, so whatever else it must
        answer at once sets chores_t to 0."""
        self.contact.relink(now)
        self.lobby.tick(now)
        self.intros.mesh(now)
        self.lists.note(now)
        self.rooms.upkeep.tick(now)
        self.view.warn_out_of_date()

    def next_due(self):
        now = self.clock()
        due = [p.next_info for p in self.peers.values() if p.state != "gone"]
        due += [c.next_hello for c in self.contact.cands] + [c.deadline for c in self.contact.cands]
        due += [v.next_hello for v in self.intros.vouched] + [v.until for v in self.intros.vouched]
        if self.peers or self.known.recent or self.lobby.on:
            due.append(now + 0.25)
        if self.ls and self.ls.next_due() is not None:
            due.append(now + self.ls.next_due())
            if self._game_runs():
                due.append(self.chores_t)
        return max(0.0, min(due) - now) if due else None

    def close(self):
        self.udp.close()
        self.wake_r.close()
        self.wake_w.close()


# -- lockstep: the Saturn's byte stream, the host's relay, a seat's feed, and the session between helpers --

def ls_chk(data):
    c = 0x5A
    for b in data:
        c = (((c << 1) | (c >> 7)) & 0xFF) ^ b
    return c


def ls_up(run, pad, info=0, width=1, v2=False, lead=None):
    """The Saturn's packet for one run of the game's input step: its pad as sampled then (high byte first). v2 (A6): the
    hook sends a run only when its pad changed or every few runs; a run it skipped had the pad of the run before.
    lead (A4, a hook that took LS_RATE): LEAD, the byte before the check."""
    body = bytes([run & 0xFF]) + (pad & ((1 << 8 * width) - 1)).to_bytes(width, "big") + bytes([info & 0xFF])
    if lead is not None:
        body += bytes([lead & 0xFF])
    sync = LS_UPSYNC3 if lead is not None else LS_UPSYNC2 if v2 else SYNC
    return bytes([sync]) + body + bytes([ls_chk(body)])


def ls_rate(frame, runs):
    """The hook sends a run every `runs` runs (1, or LS_UPK) and its packets start A4 from then on."""
    body = bytes([frame & 0xFF, runs])
    return bytes([LS_RATE]) + body + bytes([ls_chk(body)])


def ls_reset():
    """The hook resets its console (a v3 hook whose LEAD has LS_LEAD_RESET)."""
    body = b"RS"
    return bytes([LS_RESET]) + body + bytes([ls_chk(body)])


def ls_pad_reset(pkt):
    """A packet ending in A9 gets a 00 after it: a hook that skips the packet takes the A9 as RESET's first byte and
    the byte after it as RESET's second, so the next packet's sync would be lost (every go-back from there, too)."""
    return pkt + b"\x00" if pkt[-1] == LS_RESET else pkt


def ls_local(to, n, seat):
    """Runs [to - n, to) are the hook's to play from its own pad in row place `seat`, every other pad idle."""
    body = bytes([to & 0xFF, min(n, 255), seat])
    return bytes([LS_LOCAL]) + body + bytes([ls_chk(body)])


def ls_local_window(rate):
    """LS_LOCAL_S in runs at a step rate."""
    return min(max(int(math.ceil(LS_LOCAL_S * rate)), LS_LOCAL_RUNS[0]), LS_LOCAL_RUNS[1])


def ls_up_local(run, pads, info=0, lead=LS_LEAD_NONE, width=2):
    """A hook's packet at a run it played alone: the pad it played then and at the two runs before."""
    body = bytes([run & 0xFF]) + ls_row(pads, width) + bytes([info & 0xFF, lead & 0xFF])
    return bytes([LS_UPLOCAL]) + body + bytes([ls_chk(body)])


class LsUp(tuple):
    """An up packet (run low byte, pad, info, LEAD or None); hist: the pads of the two runs before (A3), or None."""
    hist = None


def ls_span(frame, n):
    """n bundles from frame on, each the same as the one before it (a v2 hook)."""
    body = bytes([frame & 0xFF, n])
    return bytes([LS_SPAN]) + body + bytes([ls_chk(body)])


def ls_down(frame, prev, cur, width=1):
    """A bundle as the hook takes it: frame low byte, a mask of the seats whose pad changed (seats 1-8, then 9-12
    in a second byte when there are more than 8), then those pads. prev and cur are rows: width bytes per seat."""
    mask, pads, seats = 0, bytearray(), len(cur) // width
    for i in range(seats):
        a, b = prev[i * width:(i + 1) * width], cur[i * width:(i + 1) * width]
        if a != b:
            mask |= 1 << i
            pads += b
    body = bytes([frame & 0xFF, mask & 0xFF] + ([mask >> 8] if seats > 8 else [])) + bytes(pads)
    return bytes([SYNC]) + body + bytes([ls_chk(body)])


def ls_pad(b, width=1):
    """A pad the game takes as a pad. One byte (Saturn Bomberman): all four directions at once is its mark for no
    pad, except LS_SYNC itself; nobody sends LS_ABSENT. Two bytes (Guardian Heroes) and a transport slot: as sent."""
    if width >= 2:
        return b & ((1 << 8 * width) - 1)
    return b & 0x3F if b & 0xF0 == 0xF0 and b != LS_SYNC[1] else b & 0xFF


def ls_row(pads, width):
    return b"".join(p.to_bytes(width, "big") for p in pads)


def ls_start_seed(seats, width=1):
    return LS_MAGIC << 16 | seats << 8 | width


def ls_session_seed(sid):
    """The game's RNG seed for a session: every seat derives the same one from the session id."""
    return zlib.crc32(struct.pack(">I", sid)) or 1


class LsRecorder:
    """The bundles a host sends, as an lsrec file (notes/design.md, *Recorded inputs*): "lsrec 1 seats S width W", then
    "# seed XXXXXXXX" (the session seed the game played with, when known), "FRAME HEX" whenever the bundle differs from
    the one before (it holds until the next line), and "end N"."""

    def __init__(self, path, seats, width, seed=None):
        self.f = open(path, "w")
        self.f.write("lsrec 1 seats %d width %d\n" % (seats, width))
        if seed is not None:
            self.f.write("# seed %08X\n" % seed)
        self.prev, self.n = None, 0

    def add(self, frame, row):
        if frame != self.n:
            return
        self.n += 1
        if row != self.prev or not self.n % LS_DIGEST_EVERY:      # a checkpoint line: a file cut short ends there
            self.f.write("%d %s\n" % (frame, row.hex()))
            self.prev = row
        if not self.n % LS_DIGEST_EVERY:
            self.f.flush()

    def close(self):
        if self.f.closed:
            return
        self.f.write("end %d\n" % self.n)
        self.f.close()


def ls_rec_seed(path):
    """The session seed an lsrec file was played with ("# seed XXXXXXXX" among its first lines), or None (an older
    file: its seed was ls_session_seed of the recording's session id, which its name may give)."""
    with open(path) as f:
        for _ in range(8):
            w = f.readline().split()
            if len(w) == 3 and w[:2] == ["#", "seed"]:
                return int(w[2], 16)
    return None


def ls_rec_load(path):
    """(seats, width, [bundle per frame]) of an lsrec file; one with no end line holds the frames to its last line."""
    with open(path) as f:
        head = f.readline().split()
        if head[:2] != ["lsrec", "1"] or head[2] != "seats" or head[4] != "width":
            raise ValueError("%s: not an lsrec 1 file" % path)
        seats, width = int(head[3]), int(head[5])
        rows, row = [], None
        for line in f:
            w = line.split()
            if not w or w[0].startswith("#"):
                continue
            if w[0] == "end":
                rows += [row] * (int(w[1]) - len(rows))
                break
            frame, b = int(w[0]), bytes.fromhex(w[1])
            if len(b) != seats * width or frame < len(rows) or row is None and frame:
                raise ValueError("%s: bad line %r" % (path, line.strip()))
            rows += [row] * (frame - len(rows))
            rows.append(b)
            row = b
    return seats, width, rows


class LsUpParser:
    """Up packets from the Saturn's byte stream, LsUp (run low byte, pad, info, LEAD or None); resyncs on the next sync
    after a bad one (v2: an A6, A4 or A3 seen)."""

    def __init__(self, width=1):
        self.width = width
        self.buf = bytearray()
        self.bad = 0
        self.v2 = False

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = next((k for k, b in enumerate(self.buf) if b in (SYNC, LS_UPSYNC2, LS_UPSYNC3, LS_UPLOCAL)), -1)
            if i < 0:
                self.buf.clear()
                return out
            del self.buf[:i]
            v3, w = self.buf[0] in (LS_UPSYNC3, LS_UPLOCAL), self.width
            pads = 3 if self.buf[0] == LS_UPLOCAL else 1
            n = 4 + pads * w + v3
            if len(self.buf) < n:
                return out
            if ls_chk(self.buf[1:n - 1]) == self.buf[n - 1]:
                self.v2 = self.v2 or self.buf[0] != SYNC
                k = n - 2 - v3
                up = LsUp((self.buf[1], int.from_bytes(self.buf[2:2 + w], "big"), self.buf[k],
                           self.buf[n - 2] if v3 else None))
                if pads == 3:
                    up.hist = tuple(int.from_bytes(self.buf[2 + i * w:2 + (i + 1) * w], "big") for i in (1, 2))
                out.append(up)
                del self.buf[:n]
            else:
                self.bad += 1
                del self.buf[:1]


class LsDownParser:
    """The hook's receiver, byte for byte (patches/bomberman/hook.c): bundles in order, deltas on the last one."""

    def __init__(self, seats, width=1):
        self.seats, self.width = seats, width
        self.next = 0
        self.last = bytes(seats * width)
        self.st, self.need, self.body = 0, 0, bytearray()
        self.bad = 0
        self.v2 = False                 # a span of 0 came: the helper takes A6
        self.rate = None                # the runs of the last LS_RATE (a v3 hook then sends A4)
        self.is_rate = False
        self.masks = 2 if seats > 8 else 1
        self.resets = 0
        self.locals = []                # (to low byte, n, seat) of each LS_LOCAL taken (an LS_ACTIVE hook)

    def feed(self, data):
        out = []
        for b in data:
            if self.st in (0, 1, 6):
                if self.st and b == self.next & 0xFF:
                    self.body, self.st = bytearray([b]), 2 if self.st == 1 else 7
                else:
                    self.st = 1 if b == SYNC else 6 if b in (LS_SPAN, LS_RATE) else 9 if b == LS_RESET else \
                        13 if b == LS_LOCAL else 0
                    self.is_rate = b == LS_RATE
                    self.body = bytearray()
            elif self.st >= 13:
                if self.st < 16:
                    self.body.append(b)
                    self.st += 1
                else:
                    self.st = 0
                    if ls_chk(self.body) == b:
                        self.locals.append(tuple(self.body))
                    else:
                        self.bad += 1
            elif self.st >= 9:              # the hooks take the byte after any A9 as RESET's 52, sync or not
                self.st = self.st + 1 if b == (0x52, 0x53, 0x9E)[self.st - 9] else 0
                if self.st == 12:
                    self.resets += 1
                    self.st = 0
            elif self.st == 7:
                self.body.append(b)
                self.st = 8
            elif self.st == 8:
                self.st = 0
                if ls_chk(self.body) != b:
                    self.bad += 1
                    continue
                if self.is_rate:
                    self.v2, self.rate = True, self.body[1]
                    continue
                self.v2 = self.v2 or not self.body[1]
                for _ in range(self.body[1]):
                    out.append((self.next, self.last))
                    self.next += 1
            elif self.st in (2, 5):
                lo = self.st == 2
                if b >> (min(self.seats, 8) if lo else self.seats - 8):
                    self.bad += 1
                    self.st = 0
                    continue
                self.body.append(b)
                if lo and self.masks == 2:
                    self.st = 5
                    continue
                mask = int.from_bytes(self.body[1:1 + self.masks], "little")
                self.need, self.st = bin(mask).count("1") * self.width, 3 if mask else 4
            elif self.st == 3:
                self.body.append(b)
                self.need -= 1
                if not self.need:
                    self.st = 4
            else:
                self.st = 0
                if ls_chk(self.body) != b:
                    self.bad += 1
                    continue
                cur, k, w = bytearray(self.last), 1 + self.masks, self.width
                mask = int.from_bytes(self.body[1:1 + self.masks], "little")
                for i in range(self.seats):
                    if mask >> i & 1:
                        cur[i * w:(i + 1) * w] = self.body[k:k + w]
                        k += w
                self.last = bytes(cur)
                out.append((self.next, self.last))
                self.next += 1
        return out


class Bucket:
    """At most `rate` a second, `most` saved up."""

    def __init__(self, rate, most, now):
        self.rate, self.most, self.t, self.left = rate, most, now, float(most)

    def fill(self, now):
        self.left = min(self.most, self.left + max(0.0, now - self.t) * self.rate)
        self.t = now
        return int(self.left)

    def take(self, now):
        ok = self.fill(now) >= 1
        self.left -= ok
        return ok


class LsRelay:
    """The host's collector: every session console's pad for a frame in, one bundle per frame out, the same for every
    seat. A source is a console in the session (a seat or a watcher); ports[p] is the source whose pad port p plays
    (None: an idle pad), and may change between any two bundles.

    A local stretch (loc; OwnTurn): frames [x, y) are one source's own pad as its console played it at that run,
    every other pad idle. It ends at lim, the furthest that console may have played on its own by then."""

    def __init__(self, seats, delay, clock=time.monotonic, width=1, sources=None):
        self.seats, self.delay, self.clock, self.width = seats, delay, clock, width
        self.nsrc = max(seats, sources or 0)
        self.ports = list(range(seats))
        self.map_from = 0               # the first frame bundled with the current ports
        self.pads = {}                  # pad frame (run + delay) -> [pad or None per source]
        self.next = 0                   # the next frame to bundle
        self.pnext = 0                  # the next pad frame to bundle: next - shift
        self.shift = 0                  # input delay added since the start: + a bundle repeated, - a pad frame dropped
        self.repeat = 0                 # repeats still to add
        self.lower = 0                  # pad frames still to drop, each equal to the bundle before it
        self.changed = 0                # the last frame the delay changed at
        self.breaks = 0                 # a change waits for this many bundles in a row equal to the last (0: never)
        self.quiet = 0                  # bundles in a row equal to the one before (a sync point counts as a break)
        self.bundles = collections.OrderedDict()
        self.pframes = {}               # frame bundled -> the pad frame it plays (a repeat: the one it repeats)
        self.arrived = {}               # pad frame -> when each source's pad for it came in
        self.leads = {}                 # pad frame bundled -> each source's lead, s, on the last played pad in
        self.dead = set()               # sources given up on (they never hold a frame)
        self.no_show = LS_NO_SHOW_S     # the wait for a source's first run
        self.heard = [clock()] * self.nsrc  # when each source's helper last spoke on the session
        self.alive = [clock()] * self.nsrc  # when each source's console last showed life, as its helper says
        self.spared = set()             # sources with no first run no_show into the session, still showing life
        self.hashes = {}                # frame -> {source: hash}
        self.hash_low = 0               # ... none for a frame below this
        self.consoles = set()           # sources a game console plays: they send state hashes
        self.absent = set()             # ports with nobody at the start: their pad is unplugged for the session
        self.at = None                  # an edge session's next frame released: nothing is bundled, `next` stays 0
        self.check_at = {}              # source -> the last frame it sent a check of
        self.checked = {}               # source -> (its checks compared with another console's, the last one's frame)
        self.checked_n = 0              # frames whose checks were compared
        self.desync = 0
        self.first_desync = None
        self.parts = False              # the hooks check in parts (LS_PARTS), as the host's own Saturn says
        self.part_first = {}            # part -> (the frame it first differed at, the last frame it was equal or None)
        self.part_ok = {}               # part -> the last frame every console's check of it was equal
        self.hints = 0                  # LS_HINTS checks that differed
        self.late = 0
        self.last = [0] * self.nsrc     # frames each source's pad was the last one in
        self.hold = None                # bundle nothing from this frame on: every console stops at the same run
        self.head = 0                   # the pad frame waited for once HostBundles.emit_later's are bundled (never under pnext)
        self.got = {}                   # source -> its pads are in for every pad frame from pnext up to this one
        self.first_t = {}               # frame -> when its first pad came in
        self.late_sum, self.late_n, self.last_mark = [0.0] * self.nsrc, [0] * self.nsrc, [0] * self.nsrc
        self.lined_up = False           # every seat has reached its first run: bundle 0 goes out
        self.t_start = clock()
        self.record = None              # an LsRecorder: every bundle goes to it too
        self.replay = None              # [bundle per frame]: sent in place of the pads, paced by the consoles' runs
        self.loc = None                 # the local stretch: dict(src, port, x, lim, y: None until it is ending)
        self.loc_want = None            # (source, port) the host wants local now, or None
        self.loc_w = LS_LOCAL_RUNS[0]   # lim stays this many frames past the next one to bundle
        self.loc_cool_n = 0             # frames after a stretch a waiting player's START ended before another begins
        self.loc_cool = 0               # ... the frame that allows
        self.loc_last = None            # (source, y, x) of the last stretch: its pads from runs x to y - 1 were played in it
        self.loc_pad = 0                # the last pad of it: held until the pads sampled after it come round
        self.passed = {}                # source -> (pad frame, pad): the newest of its pads a stretch passed by
        self.mute = {}                  # source -> buttons held since a stretch ended over them: idle until let go
        self.mute_due = False           # a stretch passed frames by, and none was bundled as ever since
        self.loc_p0 = 0                 # the first pad frame of that stretch
        self.starts = {}                # source -> (first, last) pad frame of its newest press of START
        self.loc_from = 0               # no stretch begins before this frame (two or more competed: LS_RACE_RUNS)
        self.lpads = {}                 # run -> the stretch source's pad as its console played it
        self.latch = {}                 # port -> the pad frame of a START kept in the stretch
        self.loc_events = []            # (what, source, port, x, frame, why) for the log
        self.loc_ended = {}             # source -> the last run its game ended its own turn at, inside a stretch

    def remap(self, ports):
        """Ports play these sources from the next frame bundled on (absent ports stay unplugged). Returns that frame,
        or None when nothing changes."""
        ports = [None if p in self.absent else s for p, s in enumerate(ports[:self.seats])]
        ports += [None] * (self.seats - len(ports))
        if ports == self.ports:
            return None
        self.ports, self.map_from = ports, self.loc_close()
        return self.map_from

    def loc_close(self):
        """A local stretch ends at its limit. Returns the first frame bundled as ever (with no stretch: the next)."""
        l = self.loc
        if l is None:
            return self.next
        if l["y"] is None:
            l["y"] = l["lim"]
        return max(l["y"], self.next)

    def lend(self, src, run):
        """The stretch's console says its game ended the turn at this run: it played none from it on alone, so the
        stretch ends there and not at the limit."""
        l = self.loc
        if l is not None and src == l["src"] and run >= l["x"] and (l["y"] is None or run < l["y"]):
            l["y"] = max(run, self.next)
            l.setdefault("why", "its game ended the turn")
            self.loc_ended[src] = run
            if run <= l["x"]:           # refused at its first run: its game saw a heat the reports missed
                self.loc_from = max(self.loc_from, run + LS_RACE_RUNS)
            if self.loc_want == (src, l["port"]):
                self.loc_want = None

    def lput(self, src, run, pad):
        """The stretch's console played this pad at this run."""
        l = self.loc
        if l is not None and src == l["src"] and max(l["x"], self.next) <= run < self.next + LS_KEEP and \
                (l["y"] is None or run < l["y"]):
            self.lpads.setdefault(run, ls_pad(pad, self.width))

    def _loc_step(self):
        """The stretch the next frame is in, or None: it ends, and one begins, only here, between two frames."""
        l = self.loc
        if l is not None:
            why = None
            if l["src"] in self.dead and (l["y"] is None or l["y"] > self.next):
                l["y"], why = self.next, "its console is gone"
            elif l["y"] is None and self.loc_want != (l["src"], l["port"]):
                l["y"] = l["lim"]
            if l["y"] is not None and self.next >= l["y"]:
                self.loc_events.append(("end", l["src"], l["port"], l["x"], self.next, why or l.get("why")))
                self.loc_last, self.loc, l = (l["src"], l["y"], l["x"]), None, None
                self.lpads.clear()
        if l is None and self.loc_want is not None and self.replay is None and self.lined_up and \
                self.pnext >= self.delay and self.next >= max(self.loc_cool, self.loc_from) and not self.repeat:
            src, port = self.loc_want
            # another player's START that is in for a frame still to come is played first
            if src not in self.dead and port < self.seats and port not in self.absent and self.ports[port] == src and \
                    not any(s != src and s in self.starts and self.starts[s][0] >= self.pnext for s in self._played()):
                self.loc = l = dict(src=src, port=port, x=self.next, lim=self.next + self.loc_w, y=None)
                if not self.mute_due:
                    self.loc_p0 = self.pnext
                self.loc_events.append(("begin", src, port, self.next, self.next, None))
        return l

    def _played(self):
        return [s for p, s in enumerate(self.ports) if s is not None and p not in self.absent and s not in self.dead]

    def put(self, src, frame, pad):
        if src in self.dead or frame >= self.pnext + LS_KEEP:
            return
        l = self.loc
        start = LS_START_BIT << 8 * (self.width - 1)
        fresh = False                   # a START pressed at this pad frame or after the stretch began, not held into it
        if self.width != LS_TRANSPORT and pad & start and pad not in (LS_SYNC[self.width], LS_ABSENT[self.width]):
            a, b = self.starts.get(src, (frame, frame))
            a, b = (a, max(b, frame)) if a <= frame <= b + 1 else (frame, frame)
            self.starts[src] = a, b
            fresh = (l is not None or self.mute_due) and a >= self.loc_p0
        if fresh and src != (l["src"] if l is not None else self.loc_last[0]) and src in self.ports:
            # a waiting player's START (a pause, a join) is not lost: the stretch ends and the frame after it plays it.
            # Its console trails the stretch's, so the pad may be for a frame already passed: any from p0 on was
            # played by nobody
            self.latch.setdefault(self.ports.index(src), frame)
            if l is not None and l["y"] is None:
                l["y"] = l["lim"]
                l["why"], self.loc_cool = "a waiting player's START", l["y"] + self.loc_cool_n
        if frame < self.pnext:
            self.late += 1
            if frame >= self.passed.get(src, (0, 0))[0]:
                self.passed[src] = frame, ls_pad(pad, self.width)
            return
        row = self.pads.get(frame)
        now = self.clock()
        if row is None:
            row = self.pads[frame] = [None] * self.nsrc
            self.first_t[frame] = now
        if row[src] is None:
            row[src] = ls_pad(pad, self.width)
            self.arrived.setdefault(frame, [None] * self.nsrc)[src] = now
            self.late_sum[src] += now - self.first_t[frame]
            self.late_n[src] += 1
            if frame == max(self.head, self.pnext) and not (
                    self.missing() if frame == self.pnext else self._lacking(frame)):
                self.last[src] += 1

    def put_in(self, src, first, n, data):
        """A D_LS_IN's n pads (data: their bytes) for the pad frames from `first` on. Most were in the ones before it
        too: put() takes only those that are not in, or all of them while one has START (its press is worked out there)."""
        if src in self.dead:
            return
        w, i, got = self.width, 0, max(self.got.get(src, 0), self.pnext)
        pad = lambda k: int.from_bytes(data[k * w:(k + 1) * w], "big")      # noqa: E731
        if w == LS_TRANSPORT or not any(b & LS_START_BIT for b in data[:n * w:w]):
            k = min(n, self.pnext - first)
            if k > 0:
                self.late += k
                if first + k - 1 >= self.passed.get(src, (0, 0))[0]:
                    self.passed[src] = first + k - 1, ls_pad(pad(k - 1), w)
            i = max(0, min(n, got - first))
        for k in range(i, n):
            self.put(src, first + k, pad(k))
        if first <= got:
            self.got[src] = max(got, min(first + n, self.pnext + LS_KEEP))

    def _watching(self):
        """Consoles in the session that play no port: they must reach a sync point too, or their game splits off."""
        played = set(self.ports)
        return [s for s in sorted(self.consoles) if isinstance(s, int) and s not in played and s not in self.dead]

    def missing(self):
        l = self.loc
        if l is not None and (l["y"] is None or self.next < l["y"]):
            return [] if self.next in self.lpads else [l["src"]]
        if self.pnext < self.delay:
            if self.lined_up:
                return []
            # a console that boots faster must not run into the intro movie alone: it would wait for the others
            # there, frozen, and a MiSTer does not come back from that
            row = self.pads.get(self.delay, [None] * self.nsrc)
            gone = [s for s in self._played() if row[s] is None]
            self.lined_up = not gone
            return gone
        return self._lacking(self.pnext)

    def _lacking(self, f):
        row = self.pads.get(f)
        if row is None:                 # none of them is in
            return self._played()
        gone = [s for s in self._played() if row[s] is None]
        if not gone and self._syncing(row):
            gone = [s for s in self._watching() if row[s] is None]
        return gone

    def complete(self):
        """A packet is in and is bundled later in this pass: the frames it completed are waited for no more."""
        self.head = max(self.head, self.pnext)
        while self.loc is None and self.pnext >= self.delay and self.head in self.pads and not self._lacking(self.head):
            self.head += 1

    def _syncing(self, row):
        return any(row[s] == LS_SYNC[self.width] for s in self._played() if s in self.consoles)

    def add_delay(self, n):
        """Every console plays its pads n frames later from the next frame bundled: that many repeats of the last
        bundle, the same on every seat. n < 0: that many frames sooner, each by leaving out a pad frame equal to the
        bundle before it, so no press or release is lost."""
        if n >= 0:
            k = min(n, self.lower)
            self.lower -= k
            self.repeat += n - k
        else:
            k = min(-n, self.repeat)
            self.repeat -= k
            self.lower += -n - k

    def delay_now(self):
        """The input delay once every change asked for is made."""
        return self.delay + self.shift + self.repeat - self.lower

    def emit(self, most=None):
        """Frames newly bundled, in order (at most `most`). With no source played nothing would ever hold a frame:
        none is bundled then."""
        out = []
        while (self.hold is None or self.next < self.hold) and (most is None or len(out) < most) and \
                (self.replay is not None or self._played()):
            at_break = self.quiet >= self.breaks
            if self.replay is not None:
                if self.next >= len(self.replay):
                    self.hold = self.next       # the recording ends: every console stops at the same run
                    break
                if self.missing():
                    break
                self.pads.pop(self.pnext, None)
                self.first_t.pop(self.pnext, None)
                arr = self.arrived.pop(self.pnext, None)
                self.pnext += 1
                self._bundle(self.replay[self.next], self.pnext - 1, arr)
                out.append(self.next - 1)
                continue
            l = self._loc_step()
            if l is not None:
                if self.next not in self.lpads:
                    break
                pad = self.loc_pad = self.lpads.pop(self.next)
                for s, x in enumerate(self.pads.get(self.pnext, ())):
                    if x is not None:
                        self.passed[s] = self.pnext, x
                self.mute_due = True
                self.mute.pop(l["src"], None)       # its console plays its own pad as it is
                for d in (self.pads, self.first_t, self.arrived):
                    d.pop(self.pnext, None)     # this pad frame is played by nobody
                self.pnext += 1
                self.quiet = 0
                self._bundle(ls_row([LS_ABSENT[self.width] if p in self.absent else pad if p == l["port"] else 0
                                     for p in range(self.seats)], self.width), self.next + self.delay, None)
                if l["y"] is None:
                    l["lim"] = max(l["lim"], self.next + self.loc_w)
                out.append(self.next - 1)
                continue
            if self.repeat and self.next and self.pnext >= self.delay and at_break:
                if self.record:
                    self.record.add(self.next, self.bundles[self.next - 1])
                self.bundles[self.next] = self.bundles[self.next - 1]
                self.pframes[self.next] = self.pframes.get(self.next - 1)
                self.repeat -= 1
                self.shift += 1
                self.changed = self.next
                self.quiet += 1
                self.next += 1
                out.append(self.next - 1)
                continue
            if self.missing():
                break
            f = self.pnext
            row = self.pads.pop(f, [None] * self.nsrc)
            self.first_t.pop(f, None)
            arr = self.arrived.pop(f, None)
            sync = LS_SYNC[self.width]
            pads = []
            # sampled in the last stretch (one before it began was played by nobody yet)
            was = self.loc_last is not None and self.loc_last[2] <= f - self.delay < self.loc_last[1]
            if self.mute_due:
                self._mute_held(f, row)
            for p, s in enumerate(self.ports):
                if p in self.absent:
                    pads.append(LS_ABSENT[self.width])
                elif f < self.delay or s is None or s in self.dead or row[s] is None:
                    pads.append(0)
                elif was and s == self.loc_last[0]:
                    pads.append(self.loc_pad)   # not idle: a button it holds would be pressed twice
                elif p in self.latch and self.latch[p] < f and row[s] != sync:
                    pads.append(row[s] | LS_START_BIT << 8 * (self.width - 1))
                else:
                    pads.append(row[s])
                if s in self.mute and pads[-1] not in (sync, LS_ABSENT[self.width]):
                    self.mute[s] &= pads[-1]
                    pads[-1] &= ~self.mute[s]
            self.latch.clear()
            if was:
                arr = None                  # no loop is timed on a pad from before the stretch ended
            syncing = f >= self.delay and self._syncing(row)
            if syncing:
                # a console waits at a sync point: every port with no console (empty, or a bench player) is there too
                live = lambda p: self.ports[p] is not None and self.ports[p] in self.consoles and \
                    self.ports[p] not in self.dead and p not in self.absent
                pads = [pads[p] if live(p) else sync for p in range(self.seats)]
                if any(row[s] != sync for s in self._watching()) and all(x == sync for x in pads):
                    pads[0] = 0         # a watching console is not there yet: the wait goes on (a ready pad reads 0)
            b = ls_row(pads, self.width)
            same = b == self.bundles.get(self.next - 1)
            if self.lower and self.next and f >= self.delay and same and at_break:
                self.lower -= 1
                self.shift -= 1
                self.changed = self.next
                self.pnext += 1
                continue
            self.quiet = max(self.quiet + 1, self.breaks) if syncing else self.quiet + 1 if same else 0
            self._bundle(b, f, arr)
            self.pnext += 1
            out.append(self.next - 1)
        return out

    def _mute_held(self, f, row):
        """The first frame bundled as ever after a stretch: a button a waiting player held into it was pressed in the
        stretch or before (the game would have seen a hold), so it is idle until it is let go. The START that ended the
        stretch is played."""
        self.mute_due = False
        for p, s in enumerate(self.ports):
            fr, pad = self.passed.get(s, (None, 0))
            if s is None or p in self.absent or s == self.loc_last[0] or fr != f - 1 or row[s] is None or \
                    self.width == LS_TRANSPORT or LS_SYNC[self.width] in (pad, row[s]):
                continue
            held = pad & row[s]
            if p in self.latch:
                held &= ~(LS_START_BIT << 8 * (self.width - 1))
            self.mute[s] = held

    def _bundle(self, b, f, arr):
        """Bundle b as the next frame, playing pad frame f (arr: when each source's pad for f came in, or None)."""
        if self.record:
            self.record.add(self.next, b)
        self.bundles[self.next] = b
        self.pframes[self.next] = f
        last = max([arr[s] for s in self._played() if arr[s] is not None] or [None]) if arr else None
        if last is not None:
            self.leads[f] = [None if t is None else max(0.0, last - t) for t in arr]
        while len(self.bundles) > LS_KEEP:
            self.leads.pop(self.pframes.pop(self.bundles.popitem(last=False)[0], None), None)
        self.next += 1

    def parts_text(self):
        """Each part's first differing check (and the last equal one before it), when the hooks check in parts."""
        if not self.parts:
            return ""
        def one(p):
            if p not in self.part_first:
                return "%s -" % p
            f, ok = self.part_first[p]
            return "%s %d%s" % (p, f, "" if ok is None else " (equal at %d)" % ok)
        return "; checks first differed: %s; %s differed %d times" % (
            ", ".join(one(p) for p in LS_PARTS if p not in LS_HINTS), "/".join(LS_HINTS), self.hints) + \
            "".join(" (first %s)" % one(p) for p in LS_HINTS if p in self.part_first)

    def lead_of(self, frame, src):
        """How long before the last played pad in for the pad frame bundle `frame` plays this source's came in, s
        (None: not known). A console ahead of the session waits that long at the host, and no delay covers it."""
        ld = self.leads.get(self.pframes.get(frame))
        return ld[src] if ld is not None and isinstance(src, int) and src < len(ld) else None

    def heard_from(self, src):
        self.heard[src] = self.clock()

    def seen_alive(self, src, t):
        if 0 <= src < self.nsrc:
            self.alive[src] = max(self.alive[src], t)

    def window(self):
        """Per port since the last call, of the source playing it: (mean ms its pads came after the first pad of the
        same frame, or None; frames the host held for it at the head, its pad the last one in)."""
        out = []
        for s in self.ports:
            if s is None:
                out.append((None, 0))
            else:
                out.append((self.late_sum[s] * 1000.0 / self.late_n[s] if self.late_n[s] else None,
                            self.last[s] - self.last_mark[s]))
        self.late_sum, self.late_n, self.last_mark = [0.0] * self.nsrc, [0] * self.nsrc, list(self.last)
        return out

    def check_lost(self, own):
        """Sources newly given up on: their helper has been silent LS_LOST_S (a loading console's helper is not)."""
        now = self.clock()
        gone = [s for s in range(self.nsrc) if s != own and s not in self.dead and now - self.heard[s] >= LS_LOST_S]
        self.dead.update(gone)
        return gone

    def check_no_show(self, own, gone=None, played=None):
        """Sources newly given up on before bundle 0: no pad for their first run and no life from their console for
        self.no_show (a game that never booted), while another seat's is in, or while all are so and we only watch.
        Never once bundle 0 is out, and never our own. Per player says which have no first run (gone, of played)."""
        if gone is None:
            if self.lined_up:
                return []
            gone, played = self.missing(), self._played()
        now = self.clock()
        if len(gone) == len(played) and any(s == own or now - self.alive[s] < self.no_show for s in gone):
            return []
        late = [s for s in gone if s != own]
        gone = [s for s in late if now - self.alive[s] >= self.no_show]
        self.spared = set(late) - set(gone) if now - self.t_start >= self.no_show else set()
        self.dead.update(gone)
        return gone

    def put_hash(self, src, frame, h):
        if src in self.dead:
            return
        if isinstance(src, int):
            self.consoles.add(src)
        self.check_at[src] = max(frame, self.check_at.get(src, 0))
        now = self.frame_now()
        if not now - LS_KEEP <= frame < now + LS_KEEP:
            return
        row = self.hashes.setdefault(frame, {})
        if row.get(src) == h:           # sent again: it was compared when it came first, and when each other's did
            return
        if src not in row:
            others = [k for k in row if k != "bad"]
            if len(others) == 1:        # the frame's first compare: its first check counts with this one
                self.checked_n += 1
            for k in others + [src] if len(others) == 1 else [src] if others else []:
                n, last = self.checked.get(k, (0, 0))
                self.checked[k] = n + 1, max(last, frame)
        row[src] = h
        part = LS_PARTS[frame >> 2 & 3] if self.parts else None
        vals = [v for k, v in row.items() if k != "bad"]
        if len(set(vals)) > 1 and not row.get("bad"):
            row["bad"] = True
            if part is not None and part not in self.part_first:
                self.part_first[part] = (frame, self.part_ok.get(part))
            if part in LS_HINTS:
                self.hints += 1
            else:
                self.desync += 1
                if self.first_desync is None:
                    self.first_desync = (frame, dict((k, v) for k, v in row.items() if k != "bad"))
        elif part is not None and part not in self.part_first and len(vals) >= max(2, len(self.consoles)):
            self.part_ok[part] = max(frame, self.part_ok.get(part, -1))
        while self.hash_low < now - LS_KEEP:
            self.hashes.pop(self.hash_low, None)
            self.hash_low += 1

    def frame_now(self):
        return self.next if self.at is None else self.at

    def unchecked(self):
        """{source: why its checks are not being compared, or "" when only the others' are missing}."""
        now, out = self.frame_now(), {}
        for s in [s for s in range(self.nsrc) if s not in self.dead]:
            sent, last = self.check_at.get(s), self.checked.get(s, (0, None))[1]
            if last is None or last < now - LS_KEEP:
                out[s] = "no checks from %s" if sent is None else "" if sent >= now - LS_KEEP else \
                    "none from %%s since run %d" % sent
        return out

    def desync_text(self, name):
        """The desync count, and which consoles' checks it is of. name: a source's player."""
        no = self.unchecked()
        seat = lambda s: "seat %d" % (s + 1) if s < self.seats else "watcher %s" % name(s)      # noqa: E731
        yes = ["%s %d" % (seat(s), self.checked[s][0]) for s in sorted(self.checked)
               if s not in no and s not in self.dead]
        gone = ["%s%s" % (seat(s), " (%s)" % (w % name(s)) if w else "") for s, w in sorted(no.items())]
        return "desyncs %s%s%s; checks compared: %s%s" % (
            self.desync if self.checked_n else "unknown",
            " (first at frame %d: %r)" % self.first_desync if self.first_desync else "", self.parts_text(),
            "%d runs, %s" % (self.checked_n, ", ".join(yes) or "none now") if self.checked_n else "none",
            "; not compared: " + ", ".join(gone) if gone else "")


class RoundTrips:
    """What our Saturn's waits for bundles say about its line, whatever kind that is: the round trip, whether it has room
    for a packet every run, and the input delay it asks for. All of it measured in the game, nothing known beforehand."""

    def __init__(self):
        self.rtt = None                 # smoothed: a bundle sent to the end of our Saturn's wait for it
        self.t = 0.0                    # when the last wait was measured
        self.spike = None               # (first, last) wait of the current spell of spike round trips
        self.loops = collections.deque(maxlen=LS_LOOP_RUNS)   # each bundle: our pad in to it back, less our lead
        self.loop = None                # at the last wait: LS_LOOP_Q of those plus the round trip
        self.samples = collections.deque(maxlen=256)    # (when, s) each wait's round trip, for --sync edge
        self.need = 0                   # frames of input delay its loop asks for (0: it has not waited)
        self.ask = None                 # the last wait's ask as a time (s): the host counts it in runs at its rate
        self.waits = 0                  # waits measured: the host takes `need` afresh when this changes
        self.wait_run = 0               # the run of the last one
        self.fast = False               # its round trip was short once: every run from then on, unless ...
        self.slow_line = False          # ... sending every run filled its line: rare until it is fast again
        self.slow_n = self.fast_n = 0   # round trips in a row past LS_SLOW_RTT / under LS_FAST_RTT

    def want_every(self):
        return self.fast and not self.slow_line

    def nak_after(self):
        """How long a bundle asked for may be in flight before it is taken as lost."""
        return max(LS_NAK_S, LS_NAK_RTTS * self.rtt) if self.rtt else LS_NAK_S

    def wait(self, run, x, now, fps, rate, every, rare):
        """A wait on `run` ended, x s after its bundle was sent. every, rare: its hook sends every run, or (A6 on) every
        LS_UPK. The ask is the loop the input delay must cover: our pad in to the bundle that plays it back from the
        host (less our lead on the last pad in there), LS_LOOP_Q of the last LS_LOOP_S of bundles', plus the round trip."""
        self.samples.append((now, x))
        self._smooth(x, now)
        self.t = now
        self.fast = self.fast or self.rtt <= LS_FAST_RTT
        if self.loops:
            # every bundle's time back, not this wait's: a wait happens only on a bundle later than the delay
            # covers, so a loop timed on waits alone is the delay or more and the ask would climb to the cap
            q = sorted(list(self.loops)[-ls_runs(LS_LOOP_S, rate):])
            self.loop = q[min(len(q) - 1, int(LS_LOOP_Q * len(q)))] + self.rtt
        # a rare hook's pad reaches us up to LS_UPK - 1 runs after its run: the loop misses that much
        ask = max(self.loop or 0.0, self.rtt)
        self.need = int(math.ceil(ask * max(fps, 1.0))) + ls_margin(fps) + (LS_UPK - 1) * rare
        # no rate yet: the count above is all it asks (a first wait spans the start)
        # (the first seconds' runs/s has the wait in it, and a hook about to send every run is late once)
        late = (LS_UPK - 1) * (rare and not self.want_every())
        self.ask = ask + late / max(fps, LS_RATE_FPS[0]) if fps > 0 else None
        self.waits += 1
        self.wait_run = run
        self._line_filled(x, every)

    def _smooth(self, x, now):
        # a spike (a few hundred ms) is not the line: its waits come one after another, and once the delay covers
        # the line they are its only waits, so smoothed in (or quantiled: they are most of the samples) they take
        # the round trip, the ask and the floor under any lowering to the spike for good (#34). Its waits still
        # count (they put a lowering back); only waits that slow for LS_SPIKE_S move the round trip
        spike = False
        if self.rtt is not None and x > LS_SPIKE_X * self.rtt:
            first = now if self.spike is None or now - self.spike[1] > LS_SPIKE_S else self.spike[0]
            self.spike, spike = (first, now), now - first < LS_SPIKE_S
        else:
            self.spike = None
        if spike:
            pass
        elif self.rtt is not None and now - self.t >= LS_RTT_STALE_S:
            self.rtt = 0.8 * min(self.rtt, x) + 0.2 * x     # from a slower spell long gone, or this wait is the
        else:                                               # odd one
            self.rtt = x if self.rtt is None else 0.8 * self.rtt + 0.2 * x

    def _line_filled(self, x, every):
        self.slow_n = self.slow_n + 1 if x > LS_SLOW_RTT else 0
        self.fast_n = self.fast_n + 1 if x <= LS_FAST_RTT else 0
        if every and not self.slow_line and self.slow_n >= LS_SLOW_SAMPLES:
            self.slow_line = True
            log.info("lockstep: round trip %.0f ms sending every run (%d in a row): back to every %d runs",
                     self.rtt * 1000, self.slow_n, LS_UPK)
        elif self.slow_line and self.fast_n >= LS_FAST_SAMPLES:
            self.slow_line = False
            log.info("lockstep: round trip %.0f ms, %d in a row under %.0f ms: every run again", self.rtt * 1000,
                     self.fast_n, LS_FAST_RTT * 1000)


class SendRoom:
    """How many bytes our Saturn can take now without losing one: its hook reads a 16-byte FIFO once or twice a field (A6,
    A4), or (A5, `v2` False) its packets earn them."""

    def __init__(self, seats, width):
        # every packet must earn room for the largest bundle, or a bundle where every pad changed is never sent
        self.burst = max(LS_BURST, 4 + (seats > 8) + seats * width)
        self.burst_max = max(LS_BURST_MAX, self.burst)
        self.credit = 0
        self.win = collections.deque()  # (time, bytes) sent to an A6/A4 hook within the last LS_FIFO_WIN_S
        self.win_bytes = 0
        self.read2 = False              # its hook reads its FIFO twice a field (LS_CAP_READ2): LS_FIFO_WIN2_S
        self.since_step = 0             # bytes sent it since its last packet for a current run (a FIFO read)

    def earn(self):
        self.credit = min(self.credit + self.burst, self.burst_max)

    def forget(self, now):
        """What it has read by now is room again."""
        while self.win and self.win[0][0] <= now - self.win_s():
            self.win_bytes -= self.win.popleft()[1]

    def left(self, v2, loading):
        """loading: it reads nothing, so no more than its FIFO after its last packet."""
        if not v2:
            return self.credit
        if loading:
            return min(LS_FIFO - self.win_bytes, LS_FIFO - self.since_step)
        return LS_FIFO - self.win_bytes

    def spend(self, v2, now, n):
        if v2:
            self.win.append((now, n))
            self.win_bytes += n
            self.since_step += n
        else:
            self.credit -= n

    def wake_in(self, now):
        """Seconds until the FIFO window has room again (A6, A4 with bundles waiting)."""
        return max(0.001, self.win[0][0] + self.win_s() - now) if self.win else LS_FIELD_S

    def win_s(self):
        """No more than LS_FIFO bytes in any window this long: LS_FIFO_WIN2_S for a hook that reads twice a field."""
        return LS_FIFO_WIN2_S if self.read2 else LS_FIFO_WIN_S


class HeldBundles:
    """How many bundles our Saturn's hook had in hand at its steps, as its packets say (LEAD): what the delay is more than
    the line needs."""

    def __init__(self):
        self.held = collections.deque()     # (run, fewest bundles its hook held at a step up to that run)
        self.least = collections.deque()    # ... those with none as low after them: a window's fewest is its first
        self.since = None               # the first run LEAD covers

    def add(self, run, n, rate):
        """Its hook held n bundles at a step up to this run."""
        if self.since is None:
            self.since = run
        lo = run - ls_runs(LS_LOWER_S, rate)
        while self.least and self.least[-1][1] >= n:
            self.least.pop()
        for d in (self.held, self.least):
            d.append((run, n))
            while d and d[0][0] < lo:
                d.popleft()

    def spare(self, rate):
        """(fewest bundles its hook held at a step, the first run that covers) over the last LS_LOWER_S of runs, or
        None before it has that many."""
        win = ls_runs(LS_LOWER_S, rate)
        if not self.held or self.held[-1][0] - self.since < win:
            return None
        lo = self.held[-1][0] - win         # the window at the rate now: it may be shorter than at the last trim
        return next(h for r, h in self.least if r >= lo), max(self.since, lo)


class LsFeed:
    """Our Saturn's side of a session: its up packets in, the bundles out at its own pace."""

    def __init__(self, seat, seats, delay, clock=time.monotonic, width=1):
        self.seat, self.seats, self.delay, self.clock, self.width = seat, seats, delay, clock, width
        self.parser = LsUpParser(width)
        self.fifo = SendRoom(seats, width)
        self.trips = RoundTrips()
        self.tail = b""                # the rest of a packet the FIFO window cut (A6, A4): sent before anything else
        self.cut = (0, 0)               # ... the bundles in it
        self.stalled = False            # its last packet said it waits for a bundle
        self.step_t = None              # when its last packet for a current run came (a step or a wait: a FIFO read)
        self.loading = False            # it went quiet past a run's gap after that packet (LS_LOAD_S)
        self.run = -1                   # the latest run of the game's input step we have its pad for
        self.pad = 0
        self.bundles, self.low = {}, 0  # low: no bundle under this frame is held
        self.have = 0                   # bundles held for every frame below this
        self.sent = 0                   # the next bundle to send the Saturn
        self.sent_at = {}
        self.pframe = {}                # bundle frame -> the pad frame it plays, as the host said (the delay moves)
        self.lead = {}                  # bundle frame -> how long our pad for it waited at the host for the last one
        self.pad_t = {}                 # pad frame -> when our Saturn's pad for it reached us
        self.lead_sum = self.lead_n = self.unsent = 0    # bundles already sent past each run when it began
        self.up_bytes = self.down_bytes = self.packets = self.naks = self.gaps = self.resent = 0
        self.aux_raw = {}
        self.aux = dict((k, 0) for k in LS_AUX[1:])
        self.hashes = []                # (frame, hash) not yet passed on
        self.parts = False              # its hook's checks come in parts (LS_CAP_PARTS in a wait's packet)
        self.probe = False              # its hook is a lag probe build (LS_CAP_PROBE)
        self.probe_runs = collections.deque(maxlen=64)  # the runs its watched value changed at, not yet taken
        self.probe_last = None
        self.digest = hashlib.sha1()
        self.digests = []               # (frames, hex) at each LS_DIGEST_EVERY
        self.hash_log = None            # a bench's file: "run hash" for each state hash our console sent
        self.stuck = StuckReport()
        self.last_rx = clock()
        self.down_rx = 0                # bytes sent it when its last bytes came (a silence's "sent it since")
        self.keepalive = False          # its hook sends an old run when it has sent nothing for a few fields
        self.max_quiet = 0.0            # the longest silence from our Saturn since its first keepalive
        self.p1_start = None            # the first frame P1's pad holds START
        self.v2, self.queue, self.queue_v2 = False, LS_QUEUE, LS_QUEUE2
        self.probe_t = None
        self.waiting = None             # the run our Saturn said it waits for
        self.wait_t = 0.0               # ... since
        self.waited = collections.deque(maxlen=64)  # (when, s) each of its waits that ended, for Per player
        self.waited_long = [0, 0.0]     # those that may cost a picture (EDGE_PICTURE_S): how many, s in all
        self.lead_f = -1                # the newest bundle a LEAD sample was taken on
        self.lead_samples = collections.deque(maxlen=256)   # (when, s) each step's LEAD bound on it (A4), for edge
        self.fifo_samples = collections.deque(maxlen=256)   # (when, s) a bundle's wait for the FIFO window, for edge
        self.ready_t = {}               # frame -> when it could go (inside the queue, not loading): its FIFO wait
        self.resent_fr = set()          # frames sent again by a go-back: their sent_at is the later copy's
        self.gap_t = None               # the first packet after a silence: bundles sent before it may have sat out
        self.v3 = False                 # its hook took a LS_RATE: its packets carry LEAD
        self.every = False              # its hook says it sends every run
        self.can_reset = False          # its hook takes LS_RESET
        self.leaving = False            # its player pressed A+B+C+Start: its pad is idle from that run on
        self.leave_t = None             # when it was pressed
        self.leave_down = False         # LEAD's leave bit in its latest packet for a current run
        self.leave_hook = False         # LEAD said it, not ctl: this hook resets its console itself (ls_leave_watch)
        self.leave_back = False         # it was silent LS_LEAVE_GONE_S after that, and its next packet is not in yet
        self.leave_again = False        # ... and that packet came: the hold counted again from it, once a leave
        self.lead_t = None              # when its last packet with a LEAD came
        self.load_end = 0.0             # ... and when its first packet after one came
        self.load_t = None              # when our Saturn last showed it was loading: a go-back or an old-run keepalive
        self.rate_t, self.rate_tries = None, 0
        self.holds = HeldBundles()      # how many bundles its hook has in hand
        self.fps_mark = (clock(), 0)
        self.fps = 0.0
        self.measured = 60.0            # the game's step rate (ls_step_rate of fps, once two seconds agree)
        self.rate_seen, self.rate_slow = None, False    # the last second's; a wait or a pause in this one
        self.said = None                # the most its game can step at now, as its hook says with LS_TURN
        self.use_said = False           # ... which the host's feed counts by while the active player is on
        self.over = 0                   # seconds in a row that read faster than its word (LS_SAID_OVER: wrong, for good)
        self.rated = False              # two seconds have agreed: the rate held is measured, not the 60 it begins at
        self.run_t = None               # when its last new run came
        self.nak_bad = 0                # its rx error count at the last go-back
        self.turns = False              # its hook says who competes (LS_CAP_TURN)
        self.turn = None                # (run, a bit per player competing then), its latest
        self.ended = None               # the run its game last ended its own turn at, inside a LOCAL
        self.exact = collections.OrderedDict()  # run -> the pad its hook played there, if it played the run alone
        self.maybe = None               # (run, pad) of its newest run: its pad there, not yet known to be played
        self.hook_left = False          # its hook's LEAD has said its player leaves: its own pad is idle to it since
        self.loc = None                 # (row place, first run, limit): the runs it may play alone, as the host says
        self.loc_sent, self.loc_t = None, 0.0   # the limit it was last sent, and when
        self.places = False             # its hook takes the seat its console plays (LS_CAP_PLACE)
        self.place = seat if seat < seats else None     # that seat (None: it watches), kept by the session
        self.left = 0                   # a bit per seat whose player left: a watcher's L and R pass them (lsnet LS_VIEW)
        self.place_sent, self.place_t = None, 0.0

    @property
    def cap(self):
        """The most the hook says its game can step at, or None: not said, switched off, or proved wrong."""
        return self.said if self.use_said and self.over < LS_SAID_OVER else None

    @property
    def rate(self):
        """The step rate: as measured, and no more than the hook says (a game may run under its nominal rate). Its word
        waits for a measured rate or an ask: before either the delay is a count of runs, no time to convert."""
        return min(self.measured, self.cap or 60.0) if self.rated or self.trips.ask is not None else self.measured

    @rate.setter
    def rate(self, v):
        self.measured = v

    def _unwrap(self, fr8):
        base = self.run + 1
        r = (base & ~0xFF) | fr8
        if r < base - 128:
            r += 256
        elif r > base + 127:
            r -= 256
        return r

    def feed(self, data):
        """[(frame, pad)]: the pads this data made known, each for the frame it is played in."""
        self.up_bytes += len(data)
        now = self.clock()
        if not self.parser.buf and self.stuck.take(data):
            return []                   # a freeze report: not a sign of life (the silence log's timer runs on)
        if self.keepalive:
            self.max_quiet = max(self.max_quiet, now - self.last_rx)
        self.leave_back = self.leave_back or self.leave_gone(now)
        self.last_rx, self.down_rx = now, self.down_bytes
        out = []
        for up in self.parser.feed(data):
            fr8, pad, info, lead = up
            self.packets += 1
            self.stalled = bool(info & LS_STALL)
            if info & LS_CAP_TURN and not info & LS_VALID:
                self.turns = True
            if info & LS_CAP_PLACE and not info & LS_VALID:
                self.places = True
            if info & LS_CAP_PARTS and not info & LS_VALID:
                self.parts = True
            if info & LS_CAP_READ2 and not info & LS_VALID and not self.fifo.read2:
                self.fifo.read2 = True
                log.info("lockstep: our Saturn's hook reads its FIFO twice a field: the window is %.1f ms",
                         self.fifo.win_s() * 1000)
            if info & LS_CAP_PROBE and not info & LS_VALID:
                self.probe = True
            if self.parser.v2 and not self.v2:
                self.v2, self.queue = True, self.queue_v2
            if not self.v2:
                self.fifo.earn()
            r = fr8 if self.run < 0 else self._unwrap(fr8)
            if info & LS_CAP_ENDED and not info & LS_VALID and up.hist is None and self.loc is not None and \
                    r >= self.loc[1]:
                self.ended = r
                if self.maybe is not None and self.maybe[0] >= r:
                    self.maybe = None
            if up.hist is not None:
                # a run it played alone, or its last runs again from a wait: bundles up to r are no use to it
                for k, x in enumerate((pad,) + up.hist):
                    if self.loc is not None and r - k >= self.loc[1]:
                        self.exact.setdefault(r - k, x)
                self.sent = max(self.sent, r + 1)
                if r < self.run:
                    continue
            if r > self.run >= 0 and not info & LS_STALL:
                gap = now - self.step_t if self.step_t is not None else 0.0
                # before its first LEAD too: a load there made a bundle sent before it a round trip of 2.5 s
                k = LS_UPK if self.v2 and not self.every else 1
                if gap > (2.0 * k / max(self.fps, LS_LOAD_FPS) if self.fps else k / 60.0 + LS_LOAD_S):
                    self.gap_t = now
                if self.v3 and lead is not None:
                    self._lead_sample(r, lead, now)
            if r >= self.run:
                if self.loading:
                    self.load_end = now
                self.step_t, self.fifo.since_step, self.loading = now, 0, False
            if lead is not None:
                self._lead(max(r, self.run), lead, now, r >= self.run)
            # a run's first packet may be the run its game ends the turn at, said only by the wait after it: its pad
            # counts as played once the console is past the run, or says its wait there is over
            if self.maybe is not None and (r > self.maybe[0] or r == self.maybe[0] and up.hist is None and
                                           not info & (LS_VALID | LS_STALL | LS_CAP_ENDED)):
                self.exact.setdefault(*self.maybe)
                self.maybe = None
            if r > self.run:
                self.maybe = (r, 0 if self.hook_left else pad)
            while len(self.exact) > LS_KEEP:
                self.exact.popitem(last=False)
            if self.leaving:
                pad = 0
            if r < self.run:
                self.keepalive = True
                self.load_t = now               # an old run: the hook keeps the line alive through a load
            self.rate_slow = self.rate_slow or bool(info & LS_STALL)
            if info & LS_STALL and r >= self.run and self.waiting is None:
                self.waiting, self.wait_t = r, now
            if r <= self.run:
                if r == self.run and info & LS_VALID and self.probe and r % 8 == 6:
                    self._probe_age(r, info & 0x3F)     # a probe hook's step after a wait in its pad read
                if r == self.waiting and not info & LS_STALL:     # an A6 hook says its wait ended
                    self._waited(now)
                # a slow line holds bundles longer than LS_NAK_S: go back on a lost one, not a late one
                if (info & LS_STALL and r == self.run and self.sent > r and
                        (now - self.sent_at.get(r, 0.0) >= self.trips.nak_after() or self.aux["rx_bad"] > self.nak_bad)):
                    self.naks += 1
                    self.resent += self.sent - r
                    self.sent = r
                    self.load_t = now           # a go-back: the bundles in flight measure nothing
                    self.nak_bad = self.aux["rx_bad"]
                continue
            if self.waiting is not None and r > self.waiting:
                self._waited(now)
            if self.run >= 0 and r > self.run + 1:
                self.gaps += r - self.run - 1
                out += [(q + self.delay, self.pad) for q in range(self.run + 1, r)]
                for q in range(self.run + 1, r):
                    self._pad_in(q + self.delay, now)
            self.run, self.pad = r, pad
            self.rate_slow = self.rate_slow or (self.run_t is not None and
                                                now - self.run_t > 1.0 / LS_LOAD_FPS + LS_LOAD_S)
            self.run_t = now
            if now - self.fps_mark[0] >= 1.0:
                self.fps = (r - self.fps_mark[1]) / (now - self.fps_mark[0])
                self.fps_mark = (now, r)
                self._rate_in()
            out.append((r + self.delay, pad))
            self._pad_in(r + self.delay, now)
            self.lead_sum += max(0, self.sent - r)
            self.lead_n += 1
            self.unsent += self.sent <= r
            if info & LS_VALID:
                kind, v = r % 4, info & 0x3F
                if kind == 0:
                    self.hashes.append((r, v))
                    del self.hashes[:-LS_CHECKS_KEEP]
                    if self.hash_log:
                        self.hash_log.write("%d %02x\n" % (r, v))
                elif self.probe and r % 8 == 6:
                    self._probe_age(r, v)
                elif self.turns and kind == 2:
                    self.turn = (r, v)
                    self.said = 30.0 if v & LS_TURN_HALF else 60.0
                else:
                    k = LS_AUX[2 if self.turns and r % 8 == 7 else kind]
                    if k in self.aux_raw:
                        self.aux[k] += (v - self.aux_raw[k]) & 0x3F
                    self.aux_raw[k] = v
        return out

    def _rate_in(self):
        """A second's runs/s is in. The step rate follows it once two seconds in a row agree, and never down on a
        second our Saturn waited or paused in (a wait and a load read slow)."""
        if self.over < LS_SAID_OVER:
            self.over = self.over + 1 if self.said and self.fps > self.said * (1 + LS_RATE_SNAP) else 0
        c = ls_step_rate(self.fps)
        if self.rate_slow and c > self.measured:
            c = ls_rate_up(self.fps)        # a faster second that held a wait read low: the next of 60, 30, 20 up
        ok, self.rate_slow = c > self.measured or not self.rate_slow, False
        seen = self.rate_seen
        # two seconds agree when near each other, or when both read faster than the rate held (the first of a faster
        # screen's seconds is part the slower one's)
        agree = seen is not None and (ls_rate_near(c, seen) or
                                      min(c, seen) > self.measured and not ls_rate_near(seen, self.measured))
        self.rated = self.rated or bool(ok and agree)
        if ok and agree and not ls_rate_near(c, self.measured):
            self.measured = c
        self.rate_seen = c if ok else None

    def _lead_sample(self, r, lead, now):
        """A4: the hook held bundle r + lo - 1 at run r's step and sent this packet right after, so its arrival less
        that bundle's send bounds the line's round trip from above (lo: LEAD, the fewest held since its last packet)."""
        lo = lead & LS_LEAD_NONE
        f = r + lo - 1
        sent = self.sent_at.get(f)
        if not 1 <= lo < LS_LEAD_NONE or sent is None or self.loading or f in self.resent_fr or \
                (self.load_t is not None and sent <= self.load_t) or (self.gap_t is not None and sent <= self.gap_t):
            return
        if f <= self.lead_f:            # no newer bundle came: that one only grew older in the hook's queue
            return
        self.lead_f = f
        if now > sent:
            self.lead_samples.append((now, now - sent))

    def _probe_age(self, r, v):
        """v: runs since the probe's value changed, at run r (63: too old to place)."""
        if v < 63 and r - v != self.probe_last:
            self.probe_last = r - v
            self.probe_runs.append(r - v)

    def _pad_in(self, pf, now):
        self.pad_t.setdefault(pf, now)
        self.pad_t.pop(pf - LS_KEEP, None)

    def add(self, frame, row, pframe=None, lead=None):
        """Bundle `frame`, which plays pad frame `pframe`; our pad for it waited `lead` s at the host for the last one
        in (None: not known; its first copy says)."""
        if self.have <= frame < self.have + LS_KEEP:    # a frame past this comes again: the host re-sends from `have`
            self.bundles[frame] = bytes(row)
            self.low = min(self.low, frame)     # our Saturn's run may be past what is still to come
            if self.sent <= frame < self.run + self.queue and self.run >= 0 and not self.loading:
                self.ready_t.setdefault(frame, self.clock())
            if pframe is not None and lead is not None and frame not in self.pframe:
                self.pframe[frame], self.lead[frame] = pframe, lead
                pad = self.pad_t.pop(pframe, None)      # once: a raise's repeats play a pad already back
                if pad is not None and (self.load_t is None or pad > self.load_t):
                    self.trips.loops.append(max(0.0, self.clock() - pad - lead))
        while self.have in self.bundles:
            b = self.bundles[self.have]
            if self.p1_start is None and self.have >= self.delay and b and self.width != LS_TRANSPORT and \
                    int.from_bytes(b[:self.width], "big") not in (LS_SYNC[self.width], LS_ABSENT[self.width]) and \
                    b[0] & LS_START_BIT:
                self.p1_start = self.have
            self.digest.update(b)
            self.have += 1
            if self.have % LS_DIGEST_EVERY == 0:
                self.digests.append((self.have, self.digest.hexdigest()[:16]))
        while self.low < self.sent - LS_KEEP:
            if self.bundles.pop(self.low, None) is not None:
                self.ready_t.pop(self.low, None)
                self.pframe.pop(self.low, None)
                self.lead.pop(self.low, None)
            self.low += 1

    def _lead(self, run, lead, now, current):
        if not self.v3:
            log.info("lockstep: our Saturn's hook takes LS_RATE (A4)")
        self.v3, self.every = True, bool(lead & LS_LEAD_EVERY)
        self.can_reset = bool(lead & LS_LEAD_RESET)
        self.hook_left = self.hook_left or bool(lead & LS_LEAD_LEAVE)
        if lead & LS_LEAD_LEAVE and not self.leaving:
            self.leaving, self.leave_t = True, now
            log.info("lockstep: our player pressed A+B+C+Start at run %d: leaving the game", run)
        if current:                     # a keepalive's old run carries pad 0, not a release
            self.leave_down = bool(lead & LS_LEAD_LEAVE)
        self.leave_hook = self.leave_hook or bool(lead & LS_LEAD_LEAVE)
        self.lead_t = now
        if self.leave_back:             # counted as gone, but it was in a load: its hold counts again from here,
            self.leave_back = False     # once (a wait heard only every LS_LEAVE_GONE_S would never end it)
            if not self.leave_again:
                self.leave_again, self.leave_t = True, now
        if lead & LS_LEAD_NONE == LS_LEAD_NONE:
            return
        self.holds.add(run, lead & LS_LEAD_NONE, self.rate)

    def local(self, seat, x, lim):
        """The host's word: our Saturn may play runs [x, lim) from its own pad, in row place `seat` (lim <= x: none)."""
        if lim <= x:
            self.loc = None
            return
        if self.loc is None or self.loc[1] != x:
            self.loc_sent = None
            for run in [run for run in self.exact if run < x]:
                del self.exact[run]
        elif lim < self.loc[2]:
            return
        self.loc = (seat, x, lim)

    def leave_held(self, now):
        """Its player still holds A+B+C+Start, at most LS_LEAVE_HOLD_S from the press; not once it has gone."""
        return self.leave_may_hold(now) and not self.leave_gone(now)

    def leave_may_hold(self, now):
        """As leave_held, for a console that has gone too: no packet showed the release."""
        return self.leave_down and self.leave_t is not None and now - self.leave_t < LS_LEAVE_HOLD_S

    def leave_gone(self, now):
        """Its hook said A+B+C+Start, then nothing for LS_LEAVE_GONE_S: it reset its console. Not a transport game's
        (WarCraft II), which says it leaves and stays, silent through a load, until our RESET."""
        return self.leave_hook and self.width != LS_TRANSPORT and now - self.last_rx >= LS_LEAVE_GONE_S

    def link(self):
        """What the host adapts the delay to: its hook's queue, its ask, waits measured and the last one's run, and
        LEAD (fewest bundles held over the last LS_LOWER_S of runs, and the first run that covers; held None: unknown)."""
        sp = self.holds.spare(self.rate)
        x = self.trips
        return dict(queue=self.queue, need=x.need, ask=x.ask, waits=x.waits, wait_run=x.wait_run,
                    held=None if sp is None else min(sp[0], 254), held_from=0 if sp is None else sp[1])

    def hook_text(self):
        if not self.v2:
            return "A5"
        if not self.v3:
            return "A6 (queue %d)" % self.queue
        h = sorted(x for _, x in self.holds.held)
        return "A4 (queue %d, %s%s, bundles held over the last %d runs: fewest %s, median %s, most %s)" % (
            self.queue, "every run" if self.every else "every %d runs" % LS_UPK,
            ", checks in parts" if self.parts else "", ls_runs(LS_LOWER_S, self.rate),
            *(("-",) * 3 if not h else (h[0], h[len(h) // 2], h[-1])))

    def _waited(self, now):
        """Our Saturn's wait for a bundle ended (an A5 hook says so only with its next run, so the game's own time is in
        it): the line's round trip, from when we sent the bundle, which paces the line. A wait that spans a load
        measures nothing, and a pad in before a load is no loop."""
        run, self.waiting = self.waiting, None
        sent = self.sent_at.get(run)
        if self.loc is not None and self.loc[1] <= run < self.loc[2]:
            return                      # a run it may play alone: the limit's packet may have ended the wait, no bundle
        if sent is not None and self.load_t is not None and sent <= self.load_t:
            log.info("lockstep: a wait on run %d spans a load (%.0f ms): not a round trip", run, (now - sent) * 1000)
            return
        self.waited.append((now, now - self.wait_t))
        if now - self.wait_t >= EDGE_PICTURE_S:     # a stall alone says little: most are over within the same picture
            self.waited_long[0] += 1
            self.waited_long[1] += now - self.wait_t
        if sent is not None:
            self.trips.wait(run, now - sent, now, self.fps, self.rate, self.every, self.v2 and not self.every)

    def room(self, now):
        """Bytes the Saturn can take now. An A4 hook that has sent nothing past its run's gap is seen loading here."""
        if self.v2:
            self.fifo.forget(now)
            if self.v3 and not self.loading and not self.stalled and self.step_t is not None and \
                    now - self.step_t >= (1 if self.every else LS_UPK) / max(self.fps, LS_LOAD_FPS) + LS_LOAD_S:
                self.loading = True                 # from its last packet on: a wait that spans it is no round trip
                self.load_t = max(self.load_t or 0.0, self.step_t)
        return self.fifo.left(self.v2, self.loading)

    def out(self):
        """Bytes for the Saturn now: never more than its queue - 1 past its run, within a budget earned per packet it
        sent (A5) or the FIFO window (A6, which sends rarely and takes a span for bundles that repeat the last one)."""
        data = b""
        idle = bytes(self.seats * self.width)
        now = self.clock()
        # a transport game's seat never gets its own slot back (its hook keeps its own): a 2-seat bundle is one FIFO window
        own = self.seat * self.width if self.width == LS_TRANSPORT and self.seat < self.seats else None
        row = (lambda b: b[:own] + idle[:self.width] + b[own + self.width:]) if own is not None else (lambda b: b)
        if self.run < 0:
            return data
        if self.tail:
            n = max(0, min(len(self.tail), self.room(now)))
            data, self.tail = self.tail[:n], self.tail[n:]
            self.fifo.spend(self.v2, now, n)
            if self.tail:
                self.down_bytes += n
                return data
            if now - self.sent_at.get(self.cut[0], now) > LS_LOAD_S:    # a load kept it: it is on its way only now
                for fr in range(*self.cut):
                    self.sent_at[fr] = now
        if not self.v2 and (self.probe_t is None or now - self.probe_t >= LS_PROBE_S):
            self.probe_t = now
            data += ls_pad_reset(ls_span(self.sent, 0))
        want = self.trips.want_every()
        every = LS_RATE_S if self.v3 or self.rate_tries < LS_RATE_TRIES else LS_RATE_SLOW_S
        if self.v2 and (self.v3 and self.every != want or not self.v3) and \
                (self.rate_t is None or now - self.rate_t >= every) and self.room(now) >= 5:
            self.rate_t = now
            self.rate_tries += not self.v3
            pkt = ls_pad_reset(ls_rate(self.sent, 1 if want else LS_UPK))
            self.fifo.spend(self.v2, now, len(pkt))
            data += pkt
        # a limit its run is past is never sent: the hook takes `to` as the frame nearest its run with that low byte
        if self.loc is not None and self.v2 and self.loc[2] > self.run and self.room(now) >= 6 and \
                (self.loc[2] != self.loc_sent or now - self.loc_t >= 2 * LS_RESEND_S):
            seat, x, lim = self.loc
            pkt = ls_pad_reset(ls_local(lim, lim - x, seat))
            self.fifo.spend(self.v2, now, len(pkt))
            data += pkt
            self.loc_sent, self.loc_t = lim, now
        if self.places and self.v2 and self.room(now) >= 6 and \
                ((self.place, self.left) != self.place_sent or now - self.place_t >= LS_PLACE_S):
            pkt = ls_pad_reset(ls_local(self.left, 0, 0xFF if self.place is None else self.place))
            self.fifo.spend(self.v2, now, len(pkt))
            data += pkt
            self.place_sent, self.place_t = (self.place, self.left), now
        end = self.run + self.queue          # first frame past the window
        while self.sent < self.have and self.sent < end:
            prev = row(self.bundles.get(self.sent - 1, idle)) if self.sent else idle
            n = 1
            if self.v2 and row(self.bundles[self.sent]) == prev:
                # sent before, each goes alone: a hook takes no packet that begins before the bundle it needs, and it may
                # have moved on since it asked
                while (self.sent not in self.sent_at and n < 255 and self.sent + n < min(self.have, end) and
                       row(self.bundles[self.sent + n]) == prev):
                    n += 1
                pkt = ls_span(self.sent, n)
            else:
                pkt = ls_down(self.sent, prev, row(self.bundles[self.sent]), self.width)
            pkt = ls_pad_reset(pkt)
            room = self.room(now)
            # a packet is cut at the window, its rest first in the next, so the window stays full (#38); a transport
            # game's bundle, one window by design, is cut only if it is larger
            if len(pkt) > room and not (self.v2 and room > 0 and (len(pkt) > LS_FIFO or self.width != LS_TRANSPORT)):
                break
            if len(pkt) > room:
                pkt, self.tail, self.cut = pkt[:room], pkt[room:], (self.sent, self.sent + n)
            data += pkt
            self.fifo.spend(self.v2, now, len(pkt))
            for fr in range(self.sent, self.sent + n):
                if fr in self.sent_at:
                    self.resent_fr.add(fr)
                ready = self.ready_t.pop(fr, None)
                if ready is not None and fr not in self.resent_fr and not self.loading and \
                        (self.load_t is None or ready > max(self.load_t, self.load_end)):
                    self.fifo_samples.append((now, now - ready))
                self.sent_at[fr] = now
                self.sent_at.pop(fr - self.queue, None)
                self.resent_fr.discard(fr - self.queue)
            self.sent += n
            if self.tail:
                break
        self.down_bytes += len(data)
        return data


EDGE_RUN_FPS_MIN = 10.0     # a stall-dipped rate must not blow up a path's count in runs


def edge_run_s(fps):
    """A run's length (s) for turning a path into runs: the measured rate (floored at EDGE_RUN_FPS_MIN, never above a
    field's), a field's while the rate is unknown."""
    if not fps or fps <= 0:
        return EDGE_FIELD_S
    return 1.0 / min(max(fps, EDGE_RUN_FPS_MIN), 1.0 / EDGE_FIELD_S)


class EdgeDelay:
    """--sync edge's path budget for one seat (#20 B1 point 1; aether-sim edge_model path_budget). The EDGE_Q quantile
    of the seat's whole path over the last EDGE_WINDOW_S: up packet + line round trip + half the helper-to-helper
    round trip + FIFO wait + the read's phase, the legs summed as histograms (the tail of the sum, not the sum of the
    tails). Pure: no clock or socket of its own."""

    def __init__(self, reads=1, width=1, q=EDGE_Q, field_s=EDGE_FIELD_S, window=EDGE_WINDOW_S, bps=DTE_BPS):
        self.reads, self.q, self.field_s, self.window = reads, q, field_s, window
        self.up_s = {1: 6, 4: 9}.get(width, 7) * 10.0 / bps     # an A4 packet on our own Saturn's serial line (8N1)
        self.legs = {"wait": collections.deque(), "lead": collections.deque(), "internet": collections.deque(),
                     "fifo": collections.deque()}
        self.bins = {leg: collections.deque() for leg in self.legs}     # each sample's histogram bin, in step with legs
        self.floor, self.full = None, False     # a thin window asks no less than this (s); True: a full window's budget

    def _add(self, leg, t, x):
        d, bins = self.legs[leg], self.bins[leg]
        d.append((t, x))
        bins.append(int(round(x * (0.5 if leg == "internet" else 1.0) / EDGE_BIN_S)))
        while d and d[0][0] < t - 2 * self.window:
            d.popleft()
            bins.popleft()

    def wait(self, t, rtt):
        self._add("wait", t, rtt)

    def lead(self, t, rtt):
        """A step's LEAD bound on the line's round trip: the read's phase is already in it."""
        self._add("lead", t, rtt)

    def internet(self, t, rtt):
        self._add("internet", t, rtt)

    def fifo(self, t, wait):
        self._add("fifo", t, wait)

    def _kept(self, leg, now):
        """[(sample, its bin)] of the leg's window, without the one that is left out of the path."""
        t0 = now - self.window
        got = [(x, k) for (t, x), k in zip(self.legs[leg], self.bins[leg]) if t0 <= t <= now]
        if len(got) > 2:
            xs = [x for x, _ in got]
            top = max(xs)
            i = xs.index(top)
            second = max(xs[:i] + xs[i + 1:])
            if top > 1.5 * second + EDGE_ODD_S:     # one far above all the rest is an accident, two are the line
                del got[i]
        return got

    def _hist(self, leg, now):
        """{bin: its share} of the leg's samples in the window."""
        bins = [k for _, k in self._kept(leg, now)]
        n = float(len(bins))
        return {k: v / n for k, v in collections.Counter(bins).items()} if n else {0: 1.0}

    @staticmethod
    def _conv(a, b):
        out = collections.defaultdict(float)
        for i, p in a.items():
            for j, r in b.items():
                out[i + j] += p * r
        return out

    def count(self, now, leg):
        t0 = now - self.window
        return sum(1 for t, _ in self.legs[leg] if t0 <= t <= now)

    def budget(self, now, delay=None, run_s=None):
        """This seat's path budget (s) over [now - EDGE_WINDOW_S, now]; None (unknown) with fewer than
        EDGE_MIN_SAMPLES round trips of the line in it. With fewer than EDGE_LOWER_SAMPLES it asks no less than the last full
        window did; before one, than it ever asked, from delay (the seat's at first) at run_s on."""
        nw, nl = self.count(now, "wait"), self.count(now, "lead")
        if nw + nl < EDGE_MIN_SAMPLES:
            return None
        n = max(1, int(round(self.field_s / self.reads / EDGE_BIN_S)))
        waits = self._hist("wait", now) if nw else {}
        leads = self._hist("lead", now) if nl else {}
        first = min(itertools.chain(waits, leads))
        line = [0.0] * (max([k + n for k in waits] + [k + 1 for k in leads]) - first)
        for k, p in waits.items():              # a wait's round trip, then the read's phase: even over n bins
            p *= nw / float(nw + nl) / n
            for i in range(k - first, k - first + n):
                line[i] += p
        for k, p in leads.items():
            line[k - first] += p * nl / (nw + nl)
        b = self._quantile(line, first, self._conv(self._hist("internet", now), self._hist("fifo", now)))
        if nw + nl >= EDGE_LOWER_SAMPLES:
            self.floor, self.full = b, True
        elif delay is not None and delay != EDGE_DROP:
            # a time, never the delay's runs at the speed of the moment: a load's slow second made 12 runs 389 ms
            if self.floor is None:
                self.floor = (delay - 0.5) * (run_s or self.field_s) - EDGE_BIN_S
            b = max(b, self.floor)
            if not self.full:
                self.floor = b
        return b

    LEGS = {"wait": "a wait's modem round trip", "lead": "modem round trip", "internet": "helper to helper",
            "fifo": "FIFO wait"}

    def longest(self, now):
        """The path's longest leg for the log: its EDGE_Q quantile in the window, and how many of its samples reach
        that, without the odd one _kept leaves out; "" with none."""
        best = None
        for leg in self.legs:
            x = sorted(v * (0.5 if leg == "internet" else 1.0) for v, _ in self._kept(leg, now))
            if x:
                q = x[max(0, int(math.ceil(self.q * len(x))) - 1)]
                if best is None or q > best[0]:
                    best = q, leg, sum(1 for v in x if v >= q), len(x)
        return "" if best is None else "longest leg: %s %.0f ms (%d of %d samples)" % (
            self.LEGS[best[1]], best[0] * 1000, best[2], best[3])

    def _quantile(self, line, first, rest):
        """The q quantile (s) of the line's leg (its shares by bin, from bin `first` on) plus the rest's ({bin: share}),
        by bisection: the sum's own histogram, the most of the work, is never built."""
        under = list(itertools.accumulate(line))
        rest, top = list(rest.items()), len(line) - 1
        lo, hi = min(rest)[0], top + max(rest)[0]
        while lo < hi:
            mid = (lo + hi) // 2
            if sum([p * under[min(mid - k, top)] for k, p in rest if k <= mid]) >= self.q - 1e-12:
                hi = mid
            else:
                lo = mid + 1
        return (first + lo) * EDGE_BIN_S + self.up_s

    @staticmethod
    def fields(budget, field_s=EDGE_FIELD_S):
        """The delay a budget asks for: the path plus half a field, in whole fields (LS_DELAY_MIN to EDGE_DELAY_MAX)."""
        return min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, int(math.ceil((budget + 0.5 * field_s) / field_s - 1e-9))))

    @staticmethod
    def next_delay(d, want, run, last_raise):
        if want > d:
            return want
        if want < d and run - last_raise >= EDGE_LOWER_QUIET:
            return d - 1
        return d


class EdgeSeats:
    """The lockstep host's per-seat delays under --sync edge (R11 13:32Z, 15:32Z): every EDGE_WINDOW_S each seat's
    delay goes to what its own budget asks, capped at the median seat's ask + EDGE_SEAT_CAP; a raise at once, a lowering
    one field at a time and only EDGE_LOWER_QUIET runs after that seat's last raise. Pure."""

    def __init__(self, seats, now=0.0, cap=EDGE_SEAT_CAP, field_s=EDGE_FIELD_S, v2=None):
        self.cap, self.field_s, self.v2 = cap, field_s, v2      # v2: Per player's EDGE_V2, else None
        self.next_t = now + (EDGE_FIRST_S if v2 else EDGE_WINDOW_S)
        self.last_raise = [-EDGE_LOWER_QUIET] * seats
        self.below = [None] * seats         # v2: since when each seat's ask has sat 2 or more under its delay
        self.rate = self.last_rate = None   # v2: the step rate of the last conversion, and of the last evaluation
        self.top_s = None                   # ... and a run's length at the fastest one since that conversion
        self.held = [None] * seats  # type: list  # v2: each seat's (delay, the time it stands for)
        self.lent = {}                      # v2: seat -> its delay before a raise for one faster second
        self.lend_t, self.lend_rest = 0.0, EDGE_LEND_REST_S[0]      # ... no such raise before this; the next rest

    def capped(self, budgets, delays, run_s=None):
        """v2: each seat's ask (None: unknown or not playing), at most edge_cap. Its own path's alone: a seat held under
        what its path needs makes every console wait for its pads."""
        return [None if b is None or delays[s] in (None, EDGE_DROP) else
                min(EdgeDelay.fields(b, run_s or self.field_s), self.v2["edge_cap"]) for s, b in enumerate(budgets)]

    def _convert(self, budgets, delays, run_s):
        """v2: [(seat, new delay)] when the step rate changed by EDGE_RATE_STEP: each seat's delay stays the time it was.
        For less, its path is counted at the fastest rate since."""
        rate = 60.0 if run_s <= self.field_s else 1.0 / run_s       # nominal: 12 runs at 60 are 6 at 30
        was, before, self.last_rate = self.rate or rate, self.last_rate or rate, rate
        for s, d in enumerate(delays):
            if d in (None, EDGE_DROP):
                self.held[s] = None
            elif self.held[s] is None or self.held[s][0] != d:
                self.held[s] = d, d / before
        if max(rate, was) < EDGE_RATE_STEP * min(rate, was):
            self.rate, self.top_s = was, min(self.top_s or run_s, run_s)
            return []
        out, self.rate, self.top_s, self.lend_rest = [], rate, run_s, EDGE_LEND_REST_S[0]
        for s, ask in enumerate(self.capped(budgets, delays, run_s)):
            if self.held[s] is None:
                continue
            d, secs = self.held[s]
            if ask is None and rate > was:      # a start delay counted at a load's slow second is no path (6 at 20: 18)
                self.held[s] = d, d / rate
                continue
            to = ls_hold_runs(secs, rate, was, ask, self.v2["edge_cap"])
            self.held[s] = to, secs if to == int(math.ceil(secs * rate - 1e-9)) else to / rate
            self.below[s] = None
            if to != d:
                out.append((s, to))
        return out

    def _v2_next(self, now, s, d, w):
        """Raise at once; lower one field once the ask has sat 2 or more under for edge_hold s."""
        if w > d:
            self.below[s] = None
            return w
        if w > d - 2:
            self.below[s] = None
            return d
        if self.below[s] is None:
            self.below[s] = now
            return d
        if now - self.below[s] >= self.v2["edge_hold"]:
            self.below[s] = now
            return d - 1
        return d

    def _lend(self, now, budgets, delays, run_s, up_s):
        """v2: [(seat, new delay)] for a second that read faster than the step rate (up_s: a run's length there, else
        None): raised at once, and put back at the first second that did not, had the rate not followed."""
        if not self.lent and (not up_s or now < self.lend_t):
            return []
        out, rest = [], self.lend_rest
        for s, w in enumerate(self.capped(budgets, delays, up_s or run_s)):
            d = delays[s]
            if w is not None and up_s and w > d:
                self.lent.setdefault(s, d)
                out.append((s, w))
            elif not up_s and s in self.lent:
                was, self.below[s] = self.lent.pop(s), None
                if d not in (None, EDGE_DROP) and d != max(was, w or 0):
                    self.lend_t, self.lend_rest = now + rest, min(2 * rest, EDGE_LEND_REST_S[1])
                    out.append((s, max(was, w or 0)))
        return out

    def evaluate(self, now, run, budgets, delays, run_s=None, loading=False, up_s=None):
        """[(seat, new delay)] once every EDGE_WINDOW_S (v2: EDGE_V2_STEP_S). budgets: each seat's (s; None unknown:
        kept), delays: each seat's now (None or EDGE_DROP: not a playing seat). up_s: a run's length at a faster rate
        that only the last second read (v2; raises only)."""
        if self.v2:
            out = self._convert(budgets, delays, run_s or self.field_s)
            if out or loading:
                return out
            if up_s and self.top_s < EDGE_RATE_STEP * up_s:
                up_s = None                     # no faster screen than it has run at already
            out = self._lend(now, budgets, delays, run_s or self.field_s, up_s)
            if out:
                return out
        if now < self.next_t:
            return []
        if self.v2:
            self.next_t = now + EDGE_V2_STEP_S
            out = []
            for s, w in enumerate(self.capped(budgets, delays, self.top_s)):   # so a wobbling speed moves nothing
                to = d = delays[s]
                if w is not None and s not in self.lent:
                    to = self._v2_next(now, s, d, w)
                if to != d:
                    out.append((s, to))
            return out
        self.next_t = now + EDGE_WINDOW_S
        want = [None if b is None else EdgeDelay.fields(b, self.field_s) for b in budgets]
        known = sorted(w for s, w in enumerate(want) if w is not None and delays[s] not in (None, EDGE_DROP))
        if not known:
            return []
        top = known[len(known) // 2] + self.cap
        out = []
        for s, w in enumerate(want):
            if w is None or delays[s] in (None, EDGE_DROP):
                continue
            to = EdgeDelay.next_delay(delays[s], min(w, top), run, self.last_raise[s])
            if to > delays[s]:
                self.last_raise[s] = run
            if to != delays[s]:
                out.append((s, to))
        return out


def _edge_pads(pads, width):
    return b"".join((p & ((1 << 8 * width) - 1)).to_bytes(width, "big") for p in pads)


def edge_pack(m, width):
    """D_LS_EDGE's body (#20 B1 point 2): the sender's seat, its decided pads from frame `first`, what it holds of every
    seat (-1 none), the lockstep host's horizon, the sender's path budget (ms), its schedule count and entries
    (frame, seat, delay) from index `s0`, and relayed pads of dropped seats (seat, first, pads)."""
    pads = m["pads"][:255]
    out = struct.pack(">BIB", m["seat"], m["first"], len(pads)) + _edge_pads(pads, width)
    out += b"".join(struct.pack(">i", h) for h in m["have"])
    b = m["budget"]
    out += struct.pack(">IHHHB", m["horizon"], EDGE_NO_BUDGET if b is None else min(EDGE_NO_BUDGET - 1, int(b)),
                       m["nsched"], m["s0"], len(m["sched"]))
    out += b"".join(struct.pack(">IBB", f, s, d) for f, s, d in m["sched"])
    out += struct.pack(">B", len(m["relay"]))
    for s, first, rp in m["relay"]:
        out += struct.pack(">BIB", s, first, len(rp)) + _edge_pads(rp, width)
    return out


def edge_unpack(data, seats, width):
    def pads_at(o, n):
        return [int.from_bytes(data[o + i * width:o + (i + 1) * width], "big") for i in range(n)]
    seat, first, n = struct.unpack_from(">BIB", data, 0)
    o = 6
    pads = pads_at(o, n)
    o += n * width
    have = list(struct.unpack_from(">%di" % seats, data, o))
    o += 4 * seats
    horizon, budget, nsched, s0, k = struct.unpack_from(">IHHHB", data, o)
    o += 11
    sched = [tuple(struct.unpack_from(">IBB", data, o + 6 * i)) for i in range(k)]
    o += 6 * k
    relay, r = [], data[o]
    o += 1
    for _ in range(r):
        s, rf, rn = struct.unpack_from(">BIB", data, o)
        relay.append((s, rf, pads_at(o + 6, rn)))
        o += 6 + rn * width
    if o > len(data):
        raise ValueError("D_LS_EDGE: short")
    m = dict(seat=seat, first=first, pads=pads, have=have, horizon=horizon,
             budget=None if budget == EDGE_NO_BUDGET else budget, nsched=nsched, s0=s0, sched=sched, relay=relay)
    if o < len(data):
        m["tail"] = data[o:]            # EDGE_CHECKS (a helper before it reads no further than here)
    return m


class EdgeSession:
    """--sync edge's per-helper core (#20 B1 points 2-4), no socket or clock of its own. Each helper decides its own
    seat's pad for frame f from its console's run sample(f) and sends it to every other helper (D_LS_EDGE); a frame is
    released once every seat's pad for it is in and it is under the lockstep host's horizon (its run + EDGE_AHEAD).
    The host alone adds schedule entries (frame, seat, delay): a change lands at or past its horizon; EDGE_DROP plays
    the seat as an idle pad from the frame; a later delay entry for it is its join. A port entry (EDGE_PORT | port,
    source) changes whose pad the port plays from its frame: a seat decides its own pads whatever port plays them.
    Sources seats..nsrc-1 are the watching consoles: dropped from frame 0 until a port takes one."""

    def __init__(self, seat, seats, delay, host=False, host_seat=0, width=1, now=0.0, nsrc=None, stick=False):
        self.seat, self.seats, self.is_host, self.host_seat, self.width = seat, seats, host, host_seat, width
        self.nsrc = min(EDGE_PORT - 1, max(seats, nsrc or 0))   # sources that may decide pads: D_LS_EDGE's `have` count
        self.base = delay
        self.sched = [(0, s, delay) for s in range(seats)]
        self._tl, self._tl_n = None, -1
        self._most = None                           # per seat and entry of _tl: the latest run played before it
        self.pads = [{} for _ in range(self.nsrc)]  # source -> frame -> decided pad
        self.have = [-1] * self.nsrc                # the highest frame held of each source with every one before it
        self.peer_have = {}                         # helper seat -> its have list
        self.peer_nsched = {}                       # helper seat -> schedule entries it holds
        self.heard = {}                             # helper seat -> when its last D_LS_EDGE came
        self.budgets = {}                           # player seat -> its last budget (s)
        self.budget = None                          # ours (s), sent to the host
        self.t0 = now
        self.mine = {}                              # our console's pad per run
        self.own_next = 0                           # the next run our console sends
        self.last_own = 0
        self.last_run = -1                          # the run it was sampled at
        self.floor = 0                              # our seat's delay at least, whatever the schedule says (EdgeOwn)
        self.behind = None                          # the frame a lowering not yet caught up with landed at
        self.stick = stick                          # a pad's lower half is a 3D pad's stick: a change of delay is eased
        self.eased = -EDGE_EASE                     # the last frame that played a run twice or left one out
        self.decided = -1                           # our seat's last decided frame
        self.horizon = EDGE_AHEAD if host else 0
        self.cap = None                             # the lockstep host's stop frame: the horizon goes no further
        self.next_rel = 0
        self.low = 0                                # no pad is held for a frame below this
        self.sent_upto, self.sent_t, self.sent_sched = -1, -1e9, 0
        self.sent_new = 0                           # our pads in the last send that no send before it held
        self.rx_size = {}                           # helper seat -> its last D_LS_EDGE's size (diagnostics)
        self.apart = {}                             # a watcher's helper that lags -> when its own datagram last went
        self.words = set()                          # helper seats heard since the lockstep host last looked (EdgeVia)
        self.cut_t = None                           # since when the host no longer resends entries we lack: it dropped us

    # -- the delay schedule
    def _timeline(self, s):
        """Seat s's [(frame, delay)] in frame order: a drop cuts every entry at or past its frame."""
        if self._tl_n != len(self.sched):
            tl = [[] if s < self.seats else [(0, EDGE_DROP)] for s in range(self.nsrc)]
            pm = [[(0, p)] for p in range(self.seats)]
            for g, x, d in self.sched:
                if x & EDGE_PORT and x & ~EDGE_PORT < self.seats:
                    pm[x & ~EDGE_PORT].append((g, d if d < self.nsrc else None))
                if x >= self.nsrc:
                    continue
                if d == EDGE_DROP:
                    while tl[x] and tl[x][-1][0] >= g:
                        tl[x].pop()
                tl[x].append((g, d))
            self._most = []
            for t in tl:
                most = [-1 << 40] * len(t)
                for i in range(1, len(t)):
                    if t[i - 1][1] != EDGE_DROP:
                        most[i] = max(most[i - 1], t[i][0] - 1 - t[i - 1][1])
                self._most.append(most)
            self._tl, self._pm, self._tl_n = tl, pm, len(self.sched)
        return self._tl[s]

    def ports_at(self, f=None):
        """The source each port plays at frame f (None: an idle pad); f None: by the last entry we hold."""
        self._timeline(0)
        return [[s for g, s in m if f is None or g <= f][-1] for m in self._pm]

    def remap(self, ports, delays=None):
        """The lockstep host: port p plays source ports[p] (None: an idle pad), every changed port from one frame at
        or past its horizon. A watching source that never decided a pad joins at that frame, at delays[source] (else
        the session's). That frame; None when nothing changes or the session is stopping."""
        ports = [s if s is not None and s < self.nsrc else None for s in ports[:self.seats]]
        ports += [None] * (self.seats - len(ports))
        now = self.ports_at()
        if ports == now or self.cap is not None:
            return None
        new = [s for s in ports if s is not None and self.watching(s)]
        frame = max([self.horizon] + [m[-1][0] + 1 for m in self._pm])
        for s in new:
            d = (delays or {}).get(s, self.base)
            self.sched.append((frame, s, min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, d))))
        for p, s in enumerate(ports):
            if s != now[p]:
                self.sched.append((frame, EDGE_PORT | p, EDGE_NO_SRC if s is None else s))
        return frame

    def _at(self, f, s):
        tl = self._timeline(s)
        i = len(tl) - 1
        while i > 0 and tl[i][0] > f:
            i -= 1
        return tl, i

    def delay_at(self, f, s=None):
        """Seat s's delay at frame f (EDGE_DROP: it plays as an idle pad)."""
        tl, i = self._at(f, self.seat if s is None else s)
        return tl[i][1]

    def dropped(self, f, s):
        return self.delay_at(f, s) == EDGE_DROP

    def sample(self, f, s=None):
        """The run whose pad seat s plays at frame f: f - delay, never back within its timeline since its last join (a
        raise repeats the run before it, a lowering skips); None while it is dropped."""
        s = self.seat if s is None else s
        tl, i = self._at(f, s)
        return None if tl[i][1] == EDGE_DROP else max(f - tl[i][1], self._most[s][i])

    def schedule(self, frame, seat, delay):
        """The lockstep host: seat's delay from frame on (moved to its horizon if under it). The frame it lands at."""
        delay = min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, delay))
        frame = max(frame, self.horizon, self._timeline(seat)[-1][0] + 1)
        self.sched.append((frame, seat, delay))
        return frame

    def lower(self, seat, delay):
        """The lockstep host: seat's delay down to this one run at a time, two frames apart, from its horizon on: a
        helper that skips the pads between (version 8 without _catch_up) skips one at a time. The first frame."""
        first = self.schedule(self.horizon, seat, self.last_delay(seat) - 1)
        for i, d in enumerate(range(self.last_delay(seat) - 1, delay - 1, -1)):
            self.schedule(first + 2 * (i + 1), seat, d)
        return first

    def last_delay(self, seat):
        """Seat's delay once every entry we hold has landed."""
        return self._timeline(seat)[-1][1]

    def start(self, seat, delay):
        """The lockstep host, before it decides or sends anything: seat's delay from frame 0. False: too late."""
        if self.decided >= 0 or self.sent_upto >= 0 or self.sent_t > -1e9 or len(self._timeline(seat)) != 1:
            return False
        delay = min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, delay))
        if delay != self.delay_at(0, seat):
            self.sched.append((0, seat, delay))
        return True

    def drop(self, seat):
        """The lockstep host: seat plays as an idle pad from the first frame no helper we hear from holds of it."""
        x = max([self.have[seat]] + [h[seat] for h in self.peer_have.values()]) + 1
        self.sched.append((x, seat, EDGE_DROP))
        self._fill()
        return x

    def last_words(self):
        """Our seat leaves: its last decided frame and its pads from the first one another helper lacks. (last, first,
        pads)"""
        mine = self.pads[self.seat]
        first = min([h[self.seat] for h in self.peer_have.values()] or [-1]) + 1
        first = max(first, self.decided - min(255, EDGE_BODY // self.width) + 1)
        while first <= self.decided and first not in mine:
            first += 1                  # played idle by everyone, or forgotten: everyone has it
        return self.decided, first, [mine.get(f) for f in range(first, self.decided + 1)]

    def leave(self, seat, last, first, pads):
        """The lockstep host: seat's last words. It plays as an idle pad right after its last frame, which no helper can
        hold a pad past. That frame, or None: nothing changed (a watcher, already dropped, or words that do not fit)."""
        if not 0 <= seat < self.nsrc or self.gone(seat) or self.watching(seat):
            return None
        held = max([self.have[seat]] + [h[seat] for h in self.peer_have.values()])
        if not max(held, -1) <= last < self.horizon or first > self.have[seat] + 1 or \
                (first + len(pads) - 1 != last if pads else self.have[seat] != last):
            return None
        for i, p in enumerate(pads):
            self._put(seat, first + i, p)
        self._fill()
        self.sched.append((last + 1, seat, EDGE_DROP))
        self._fill()
        return last + 1

    def join(self, seat, delay, now):
        """The lockstep host: a dropped seat's helper is back (heard now); it decides its pads from our horizon."""
        self.heard[seat] = now
        return self.schedule(self.horizon, seat, delay)

    def watching(self, s):
        """A watching console's source no port has taken yet: its helper is there, it decides no pad."""
        return self.seats <= s < self.nsrc and self._timeline(s) == [(0, EDGE_DROP)]

    def dropped_at(self, s):
        """The frame seat s plays as an idle pad from, or None."""
        return self._timeline(s)[-1][0] if self.gone(s) else None

    def cut_off(self, now):
        """A seat: the host dropped us while we were silent, and has not resent the entries we lack for LS_LOST_S."""
        s, at = self.seat, self.peer_have.get(self.host_seat)
        return self.cut_t is not None and now - self.cut_t >= LS_LOST_S and s < self.nsrc and at[s] >= 0 and \
            not self.watching(s)

    def gone(self, s):
        return s < self.nsrc and self.dropped(max(self.horizon, self.next_rel), s) and not self.watching(s)

    def not_run(self):
        """(the seats no pad of whose console's first run has come yet, all the seats still in): the game waits there."""
        seats = [s for s in range(self.seats) if not self.gone(s)]
        return [s for s in seats if (self.sample(max(self.have[s], 0), s) or 0) < 0], seats

    # -- our console
    def own(self, run, pad):
        self.own_next = max(self.own_next, run + 1)
        if self.is_host:                # whether or not a port plays the host's console
            self.horizon = max(self.horizon, self.own_next + EDGE_AHEAD)
            if self.cap is not None:
                self.horizon = min(self.horizon, self.cap)
            self._fill()
        if self.seat >= self.nsrc:      # a watcher that is no source: its pad is never played
            return
        self.mine[run] = pad
        if len(self.mine) > 4 * EDGE_DELAY_MAX:     # a watching source's: a join samples no run this far back
            for k in [k for k in self.mine if k < run - 2 * EDGE_DELAY_MAX]:
                del self.mine[k]
        self._decide()

    def hold(self, frame):
        """The lockstep host stops every console at frame: no helper releases a frame at or past it."""
        self.cap = frame if self.cap is None else min(self.cap, frame)
        self.horizon = min(self.horizon, self.cap)

    def _decide(self):
        """Our seat's pad for every frame under the horizon whose sample our console has sent."""
        while self.seat < self.nsrc and self.decided + 1 < self.horizon:
            f = self.decided + 1
            r = self.sample(f)
            if r is None:               # dropped: every helper plays it idle
                self.decided, self.last_run = f, -1
                continue
            r = min(r, f - self.floor)  # a run already played: its pad again
            if self.stick and 0 <= self.last_run >= r:
                r = self._hold_back(f)
            if r >= self.own_next:
                break
            r = self._catch_up(f, r)
            if r >= 0:
                self.last_run = r
                self.last_own = self.mine.get(r, self.last_own)     # a run its console skipped: the pad before
                for k in [k for k in self.mine if k < r]:
                    del self.mine[k]
            self._put(self.seat, f, self.last_own if r >= 0 else 0)
            self.decided = f
        self._fill()

    def _hold_back(self, f):
        """After a raise, the run for frame f with a stick: one played twice every EDGE_EASE frames, so it never stands."""
        if f - self.eased < EDGE_EASE:
            return self.last_run + 1
        self.eased = f
        return self.last_run

    def _catch_up(self, f, r):
        """The run our pad for frame f is sampled at, r by the schedule. After a lowering it runs a little behind: only
        a pad equal to the one before is skipped, so no short press is lost. Every other helper plays what we send."""
        q = self.last_run + 1
        if r <= q or self.last_run < 0:
            self.behind = None
            return r
        self.behind = f if self.behind is None else self.behind
        late = f - self.behind >= EDGE_CATCH_RUNS and self.width != LS_TRANSPORT
        if late and not self.stick:
            return r
        pad = self.mine.get(q, self.last_own)
        if self.stick and f - self.eased >= EDGE_EASE and (late or pad >> 16 == self.last_own >> 16):
            self.eased = f              # the same buttons: the stick alone moves two runs on
            return q + 1
        return q + 1 if pad == self.last_own else q     # one a frame: a hold stays a hold

    def _put(self, s, f, pad):
        if self.have[s] < f < max(self.horizon, self.next_rel) + EDGE_FAR:
            self.pads[s].setdefault(f, pad)

    def _fill(self):
        """Advance what we hold of each seat: its pads, and a dropped seat's frames under the horizon."""
        lim = max(self.horizon, self.next_rel)
        for s in range(self.nsrc):
            while True:
                f = self.have[s] + 1
                if f in self.pads[s] or (f < lim and self.dropped(f, s)):
                    self.have[s] = f
                else:
                    break

    def _live(self, now):
        return [s for s in self.peer_have if s != self.seat and not self.gone(s) and
                now - self.heard.get(s, -1e9) < LS_LOST_S]

    def _waits_for_none(self, s):
        """Helper s decides no pad: nobody waits for it, and what it lacks must not hold up those who do."""
        return s >= self.nsrc or self.watching(s)

    def too_far(self, s):
        """A watcher's helper that has not kept up with the game, though it is heard."""
        return s in self.peer_have and self._waits_for_none(s) and \
            self.next_rel - min(self.peer_have[s]) > EDGE_WATCH_FAR

    def _together(self, live):
        """Those one datagram is for: who decides pads, and the watchers that lack little more than they do."""
        if self.seat >= self.nsrc or len(live) < 2:
            return live
        of = [s for s in live if not self._waits_for_none(s)]
        has = [self.peer_have[s][self.seat] for s in of or live]
        low = min(has) if of else max(has)
        sched = min([self.peer_nsched.get(s, 0) for s in of] or [0])
        return [s for s in live if s in of or self.peer_have[s][self.seat] >= low - EDGE_NEAR and
                (not self.is_host or self.peer_nsched.get(s, 0) >= sched - EDGE_NEAR)]

    def laggards(self, now):
        """[(helper seat, body)]: what each watcher that is not in the common datagram lacks, every LS_RESEND_S."""
        out, live = [], self._live(now)
        near = self._together(live)
        for s in live if len(near) < len(live) else ():
            if s not in near and not self.too_far(s) and now - self.apart.get(s, -1e9) >= LS_RESEND_S:
                self.apart[s], new = now, self.sent_new
                out.append((s, edge_pack(self._message([s]), self.width)))
                self.sent_new = new
        return out

    # -- the internet leg
    def send(self, now):
        """D_LS_EDGE's body for every other helper but those laggards() serves, or None: our pads from the lowest frame
        one of them lacks."""
        live = self._together(self._live(now))
        fresh = self.decided > self.sent_upto or len(self.sched) != self.sent_sched
        if not fresh and now - self.sent_t < LS_RESEND_S:
            return None
        m = self._message(live)
        self.sent_upto, self.sent_t, self.sent_sched = self.decided, now, len(self.sched)
        return edge_pack(m, self.width)

    def send_via(self, now, passed):
        """The lockstep host: a body for one helper alone, with the pads of living seats that it does not get itself."""
        return edge_pack(self._message(self._together(self._live(now)), passed), self.width)

    def _message(self, live, passed=()):
        """What goes to them: as much as EDGE_BODY holds, the oldest pads first; the rest once those have come."""
        first = 0
        if live and self.seat < self.nsrc:
            first = min(self.peer_have[s][self.seat] for s in live) + 1
        elif self.seat < self.nsrc:     # nobody heard: from the oldest pad we hold, or none to helpers that wait for none
            gone = [s for s in self.peer_have if self.gone(s)]
            first = self.decided + 1 if gone and all(s in gone or s == self.seat or self.watching(s) for s in self.peer_have) \
                else min(self.pads[self.seat], default=self.decided + 1)
        first = max(0, min(first, self.decided + 1))
        s0 = 0
        if self.is_host:
            s0 = min([self.peer_nsched.get(s, 0) for s in live] or [len(self.sched)])
        sched = self.sched[s0:s0 + 64] if self.is_host else []
        room = EDGE_BODY - 18 - 4 * self.nsrc - 6 * len(sched)
        most = min(255, room // self.width)
        pads, self.sent_new = [], 0
        if self.seat < self.nsrc:       # a watcher sends what it holds, so every seat resends what it lacks
            while first <= self.decided and first not in self.pads[self.seat]:
                first += 1              # our dropped frames: every helper plays them idle
            f = first
            while f <= self.decided and f in self.pads[self.seat] and len(pads) < most:
                pads.append(self.pads[self.seat][f])
                self.sent_new += f > self.sent_upto
                f += 1
        relay = []
        for s in range(self.nsrc):      # a dropped seat's last pads, to whoever lacks them
            if s == self.seat or not self.gone(s):
                continue
            x = self._timeline(s)[-1][0]
            need = [self.peer_have[p][s] for p in live if self.peer_have[p][s] < x - 1]
            if need:
                rf = min(need) + 1
                rp = []
                while rf + len(rp) < x and rf + len(rp) in self.pads[s] and len(rp) < 255:
                    rp.append(self.pads[s][rf + len(rp)])
                if rp:
                    relay.append((s, rf, rp))
        room -= len(pads) * self.width
        fits = []
        for s, rf, rp in (relay + list(passed))[:255]:
            n = min(len(rp), (room - 6) // self.width)
            if n > 0:
                fits.append((s, rf, rp[:n]))
                room -= 6 + n * self.width
        return dict(seat=self.seat, first=first, pads=pads, have=self.have, horizon=self.horizon,
                    budget=None if self.budget is None else self.budget * 1000, nsched=len(self.sched),
                    s0=s0, sched=sched, relay=fits)

    def receive(self, data, now):
        """A D_LS_EDGE of the helper seated at its `seat` byte: PerPlayer.on_pads has checked who sent it. Its tail."""
        m = edge_unpack(data, self.nsrc, self.width)
        s = m["seat"]
        self.heard[s] = now
        self.words.add(s)
        self.rx_size[s] = len(data)
        old = self.peer_have.get(s, [-1] * self.nsrc)
        self.peer_have[s] = [max(a, b) for a, b in zip(old, m["have"])]
        self.peer_nsched[s] = max(self.peer_nsched.get(s, 0), m["nsched"])
        if s < self.nsrc:
            self.budgets[s] = None if m["budget"] is None else m["budget"] / 1000.0
        if s == self.host_seat:
            self.cut_t = None if m["s0"] <= len(self.sched) else now if self.cut_t is None else self.cut_t
        if s == self.host_seat and not self.is_host and m["s0"] <= len(self.sched):
            for i, e in enumerate(m["sched"]):
                if m["s0"] + i >= len(self.sched) and len(self.sched) < EDGE_SCHED_MAX:
                    self.sched.append(tuple(e))
            # the horizon only with every entry the host had: none of them can land under it
            if len(self.sched) >= m["nsched"] and m["horizon"] > self.horizon:
                self.horizon = m["horizon"]
        # after the schedule and horizon; of another seat only a dropped one's pads, under its drop frame, are relayed,
        # and by the lockstep host a living one's
        for i, p in enumerate(m["pads"] if s < self.nsrc and s != self.seat else ()):
            self._put(s, m["first"] + i, p)
        for rs, rf, rp in m["relay"]:
            if rs < self.nsrc and rs != self.seat:
                tl = self._timeline(rs)
                x = max([g for g, d in tl if d == EDGE_DROP] or [0])
                for i, p in enumerate(rp if s == self.host_seat and tl[-1][1] != EDGE_DROP else rp[:max(0, x - rf)]):
                    self._put(rs, rf + i, p)
        self._decide()
        return m.get("tail", b"")

    def waiting(self):
        """(the next frame to release, the seats whose pad for it is not in), or (it, None) at the horizon or stop frame."""
        f = self.next_rel
        lim = self.horizon if self.cap is None else min(self.horizon, self.cap)
        if f >= lim:
            return f, None
        return f, [s for s in range(self.nsrc) if not self.dropped(f, s) and f not in self.pads[s]]

    # -- our Saturn
    def release(self):
        """(frame, bundle) for each frame now complete, in order."""
        out = []
        sync = LS_SYNC[self.width]
        while self.next_rel < self.horizon and (self.cap is None or self.next_rel < self.cap):
            f = self.next_rel
            src = []
            for s in range(self.nsrc):
                if self.dropped(f, s):
                    src.append(None)
                elif f in self.pads[s]:
                    src.append(self.pads[s][f])
                else:
                    break
            if len(src) < self.nsrc:
                break
            ports = self.ports_at(f)
            row = [None if s is None else src[s] for s in ports]
            # a port with no console waits at a sync point with the rest (as LsRelay's dead seats), else it is idle
            idle = sync if any(p == sync for p in row) else 0
            row = [idle if p is None else p for p in row]
            if idle and all(p == sync for p in row) and \
                    any(p not in (None, sync) for s, p in enumerate(src) if s not in ports):
                row[0] = 0              # a console that plays no port is not there yet: the wait goes on (as LsRelay)
            out.append((f, tuple(row)))
            self.next_rel += 1
        # keep what a live peer may still ask for (it says what it holds) and LS_KEEP frames for the rest
        live = [s for s in self._live(self.sent_t) if not self.too_far(s)]
        low = min([self.next_rel] + [min(self.peer_have[p]) + 1 for p in live]) - LS_KEEP
        while self.low < low:
            for p in self.pads:
                p.pop(self.low, None)
            self.low += 1
        return out


LP_KEYS = {"right": 0x80, "left": 0x40, "down": 0x20, "up": 0x10, "start": 0x08, "a": 0x04, "c": 0x02, "b": 0x01}
LP_PRESETS = {      # runs from lockstep's start: seat 1's way into the menu (RUN, or RUN:KEY; START by default), then the presses
    "wh": dict(start="60", first=400, n=200, gap=60, hold=3, keys="down/up", seats="1"),
    # Bomberman: START, GAME MODE, down to BATTLE GAME, A: the presses move BOMBER STADIUM's Which Mode? cursor
    "bomb": dict(start="1300/1500:a/1700:down/1730:a", first=2400, n=200, gap=60, hold=3, keys="down/up", seats="1"),
}


class LagProbe:
    """--lag-probe GAME[,key=value...]: a fixed scenario of presses at set runs (the same on every helper), each put in
    its seat's pad by that seat's helper, and each console's reaction run from its probe hook (LS_CAP_PROBE). Per press,
    R-F in runs on our console: "own" if our seat pressed, else "peer"."""

    def __init__(self, spec, width):
        game, _, rest = spec.partition(",")
        if game not in LP_PRESETS:
            raise ValueError("--lag-probe: one of %s" % ", ".join(sorted(LP_PRESETS)))
        o = dict(LP_PRESETS[game])  # type: dict
        for kv in filter(None, rest.split(",")):
            k, _, v = kv.partition("=")
            if k not in o:
                raise ValueError("--lag-probe: no setting %s (%s)" % (k, ", ".join(sorted(o))))
            o[k] = v if isinstance(o[k], str) else int(v)
        self.game, self.o, self.width = game, o, width
        shift = {2: 8, 4: 24}.get(width, 0)     # the keys are the pad's first byte
        keys = [LP_KEYS[k] << shift for k in o["keys"].split("/")]
        seats = [int(c) - 1 for c in o["seats"]]
        self.starts = [(int(r), LP_KEYS[k or "start"] << shift)
                       for r, _, k in (x.partition(":") for x in o["start"].split("/") if x)]
        self.presses = []               # (F: the run it is pressed at, seat, bits)
        t = o["first"]
        for i in range(o["n"]):
            self.presses.append((t, seats[i % len(seats)], keys[i % len(keys)]))
            t += o["gap"] + (i * 7) % 17    # the press walks through the phases of anything periodic
        self.end_run = t
        self.R = [None] * len(self.presses)
        self.done = [False] * len(self.presses)
        self.mark0 = self.mark1 = None  # (time, run, stalls) at the first press and at the scenario's end
        self.reported = False
        self.extra = []                 # changes past the first in a press's window: runs after its press

    def bits(self, run, seat):
        """What the scenario holds on this seat's pad at this run."""
        v = 0
        for s, b in self.starts if seat == 0 else ():
            if s <= run < s + self.o["hold"]:
                v |= b
        for F, s, b in self.presses:
            if F > run:
                break
            if s == seat and run < F + self.o["hold"]:
                v |= b
        return v

    def _window(self, k):
        return self.presses[k][0], self.presses[k + 1][0] if k + 1 < len(self.presses) else self.end_run

    def update(self, feed, seat, now):
        """Take our console's new probe runs; log each press as it resolves. True once the scenario is done."""
        while feed.probe_runs:
            at = feed.probe_runs.popleft()
            for k in range(len(self.presses)):
                lo, hi = self._window(k)
                if lo < at <= hi:
                    if self.R[k] is not None:
                        self.extra.append(max(at, self.R[k]) - lo)
                    self.R[k] = at if self.R[k] is None else min(at, self.R[k])
                    break
        if self.mark0 is None and feed.run >= self.presses[0][0]:
            self.mark0 = (now, feed.run, feed.aux["stalls"])
        for k, (F, s, _) in enumerate(self.presses):
            if self.done[k]:
                continue
            _, hi = self._window(k)
            if self.R[k] is None and feed.run <= hi + 64:
                break
            self.done[k] = True
            log.info("lag probe: press %d by seat %d at run %d: %s", k, s + 1, F,
                     "no reaction" if self.R[k] is None else "run %d, R-F %d (%s)" % (
                         self.R[k], self.R[k] - F, "own" if s == seat else "peer"))
        if self.mark1 is None and feed.run >= self.end_run:
            self.mark1 = (now, feed.run, feed.aux["stalls"])
        return all(self.done) and self.mark1 is not None

    def summary(self, seat):
        def stats(v):
            v = sorted(v)
            if not v:
                return None
            at = lambda q: v[min(len(v) - 1, max(0, -(-len(v) * q // 100) - 1))]     # noqa: E731
            return dict(n=len(v), median=at(50), p90=at(90), p99=at(99), min=v[0], max=v[-1],
                        hist=dict((str(x), v.count(x)) for x in sorted(set(v))))
        out = dict(game=self.game, settings=self.o, presses=len(self.presses), resolved=sum(self.done),
                   unmoved=sum(1 for k, d in enumerate(self.done) if d and self.R[k] is None),
                   extra=dict((str(x), self.extra.count(x)) for x in sorted(set(self.extra))))
        for who, test in (("own", lambda s: s == seat), ("peer", lambda s: s != seat)):
            out[who] = stats([self.R[k] - F for k, (F, s, _) in enumerate(self.presses)
                              if self.R[k] is not None and test(s)])
        m1 = self.mark1
        if self.mark0 and m1 and m1[0] > self.mark0[0]:
            mins = (m1[0] - self.mark0[0]) / 60.0
            out.update(pauses=m1[2] - self.mark0[2], minutes=round(mins, 3),
                       pauses_per_min=round((m1[2] - self.mark0[2]) / mins, 2),
                       runs_per_s=round((m1[1] - self.mark0[1]) / (mins * 60), 2))
        return out

    def text(self, seat):
        d = self.summary(seat)
        one = lambda x: "none" if not x else "n %d median %d p90 %d p99 %d" % (     # noqa: E731
            x["n"], x["median"], x["p90"], x["p99"])
        return "lag probe %s: R-F runs own %s; peer %s; no reaction %d of %d; pauses/min %s" % (
            d["game"], one(d["own"]), one(d["peer"]), d["unmoved"], d["resolved"], d.get("pauses_per_min", "unknown"))


class RunPace:
    """The step rate our own console may be at already, before two whole seconds have agreed on it. Pure."""

    def __init__(self):
        self.runs = collections.deque(maxlen=EDGE_FAST_RUNS + 1)
        self.since, self.pause_t = 0, None  # runs since the last pause, and when that ended
        self.seen = 0.0, -1e9               # the faster screen last seen, and until when that holds
        self.wrong = False                  # Adaptive: after the last pause no faster screen came

    def ran(self, now):
        if not self.runs or now - self.runs[-1] > EDGE_PAUSE_S:
            self.runs.clear()
            self.since, self.pause_t = 0, now
        self.runs.append(now)
        self.since += 1

    def paused(self, now):
        return self.since <= EDGE_FAST_RUNS or now - self.runs[-1] > EDGE_PAUSE_S

    def fast(self, now, rate, cap):
        """The runs a second its delay must do for: a screen just come up may be the fastest there is."""
        top = cap or 60.0
        if self.paused(now):
            return max(rate, top)
        fps = EDGE_FAST_RUNS / max(self.runs[-1] - self.runs[0], 1e-3)
        if fps > 1.4 * rate:
            self.seen = min(top, ls_rate_up(fps)), now + 1.0    # held: a speed between two screens goes back and forth
        return max(rate, self.seen[0] if now < self.seen[1] else rate)


class EdgeOwn(RunPace):
    """Per player: what a seat's own helper asks of its delay on top of the host's schedule. It alone decides its pads
    and every other helper plays what it sends, so a raise here counts from its next frame (the last pad again), with no
    word to anyone; the schedule's lands EDGE_AHEAD runs later. Pure."""

    def __init__(self, last=None):
        super().__init__()
        self.last = last                    # its path in its last game (s), or None
        self.waits = collections.deque()    # (when, how long) of the last EDGE_BACK_S
        self.now = self.rate = None         # the delay it last asked with the schedule's, and the runs a second then
        self.up_t = -1e9                    # when it last went up
        self.low_t = None                   # when it last came down
        self.back = None                    # (the delay a lowering was taken back to; until)
        self.back_s, self.more_s = EDGE_BACK_HOLD_S[0], EDGE_MORE_HOLD_S[0]
        self.more, self.more_t = 0, -1e9    # runs over its path, and when that last changed

    def waited(self, now, secs):
        """Our console waited; not for another one's load or after our own."""
        if secs >= EDGE_PAUSE_S or self.pause_t is None or now - self.pause_t < 2.0:
            return
        w = self.waits
        w.append((now, secs))
        while w[0][0] < now - EDGE_BACK_S:
            w.popleft()
        if self.low_t is not None and now - self.low_t < EDGE_BACK_S and \
                sum(t >= self.low_t for t, _ in w) >= EDGE_BACK_WAITS:
            self.back = self.now + 1, now + self.back_s
            self.back_s, self.low_t = min(2 * self.back_s, EDGE_BACK_HOLD_S[1]), None
        elif sum(x for t, x in w if t > max(now - 10.0, self.more_t) and x >= EDGE_PICTURE_S) >= EDGE_MORE_WAITED_S \
                and self.more < EDGE_MORE:
            if now - self.more_t < 2 * self.more_s and self.more_t > 0 and not self.more:
                self.more_s = min(2 * self.more_s, EDGE_MORE_HOLD_S[1])
            self.more, self.more_t = self.more + 1, now

    def filling(self, now):
        """A raise's frames go out at once: they queue for the FIFO, and nobody waits for them yet."""
        return self.since <= EDGE_FAST_RUNS or now - self.up_t < 1.0

    def delay(self, now, path, known, rate, cap, sched):
        """The runs our seat's delay is at least. path: its budget (s, None: unknown); known: from a full window."""
        if self.back is not None and now >= self.back[1]:
            self.back = None
        if self.more and now - max([self.more_t] + [t for t, x in self.waits if x >= EDGE_PICTURE_S]) >= self.more_s:
            self.more, self.more_t = self.more - 1, now
        if not known:
            path = max(path or 0.0, self.last or EDGE_START_S + EDGE_MARGIN_S)
        fast = self.fast(now, rate, cap)
        if self.rate != fast:           # another screen: what was found on the last one, and the waits before we saw it
            self.back = self.low_t = None
            self.more = 0 if now - self.more_t < 2.0 else self.more
            self.waits.clear()
            self.pause_t = now
        d = 0 if path is None else EdgeDelay.fields(path, edge_run_s(fast)) + self.more
        if self.back is not None:
            d = max(d, self.back[0])
        d = min(d, EDGE_V2["edge_cap"])
        was, self.now = self.now, max(d, sched)
        if was is not None and self.now > was:
            self.up_t = now
        if self.rate != fast:
            self.rate = fast        # the delay came down with the runs a second
        elif was is not None and self.now < was:
            self.low_t = now
        return d


class EdgeVia:
    """The lockstep host in Per player: helper p does not get seat s's pads (their link broke), so we pass them on. A
    broken link shows in p's own words: it lacks for EDGE_CUT_S what we hold. The first time may be a second's trouble:
    passed on for EDGE_VIA_S[0]. Then longer each time, tried again only while both name the other as linked, and s's
    delay covers the way through us until EDGE_VIA_RAISE_S after. Pure."""

    def __init__(self):
        self.next_t = 0.0           # the next look
        self.stuck = []
        self.held = {}              # (p, s) -> (the last frame p said it holds of s, since when)
        self.via = {}               # (p, s) -> passed on until
        self.tries = {}             # (p, s) -> [how long the last time, when it ended]
        self.raised = {}            # (p, s) -> s's delay covers the way until
        self.sent = {}              # (p, s) -> (the last frame passed on, when)
        self.far = {}               # helper seat -> EdgeDelay with its round trips to us
        self.out = {}               # helper seat -> (when, its longest way from us then, s)
        self.rate = {}              # helper seat -> the datagrams with passed pads alone it may cause (LS_BUNDLE_FPS)

    def look(self, e, now, linked=lambda p, s: True, takes=lambda p: True):
        """After what the others said: [(p, s)] newly without a link for longer than a moment. self.stuck: those a
        helper that takes no passed-on pads has waited for LS_LOST_S."""
        out, self.stuck = [], []
        self.next_t = now + EDGE_CUT_S / 5
        live = [s for s in range(e.nsrc) if s != e.seat and e.last_delay(s) != EDGE_DROP]
        for k in [k for k in self.via if k[1] not in live]:
            del self.via[k]
        for p in e.words:
            has = e.peer_have[p]
            for s in live:
                if s == p:
                    continue
                k = p, s
                was = self.held.get(k)
                if was is None or was[0] != has[s] or has[s] >= e.have[s]:
                    self.held[k] = has[s], now
                elif now - was[1] >= EDGE_CUT_S and not takes(p):
                    if now - was[1] >= LS_LOST_S:
                        self.stuck.append(k)
                elif now - was[1] >= EDGE_CUT_S and k not in self.via:
                    secs, ended = self.tries.get(k, (0.0, -1e9))
                    first, least, most = EDGE_VIA_S
                    secs = first if now - ended > 10.0 + secs else min(most, max(least, 2 * secs))
                    self.tries[k] = [secs, 1e18]
                    self.via[k] = now + secs
                    if secs > first:
                        if self.raised.get(k, 0.0) <= now:
                            out.append(k)
                        self.raised[k] = 1e18
        e.words.clear()
        for k in [k for k, until in self.via.items() if now >= until and linked(*k)]:
            del self.via[k]
            self.tries[k][1] = now
            self.held[k] = self.held.get(k, (None,))[0], now
            if k in self.raised:
                self.raised[k] = now + EDGE_VIA_RAISE_S
        return out

    def passed(self, e, p, now, alone=False):
        """The entries (seat, first frame, pads) for helper p: what it lacks of the seats it does not hear. alone: they
        would be a datagram of their own, of which it gets LS_BUNDLE_FPS a second at most."""
        out, sent = [], {}
        for k in [k for k in self.via if k[0] == p] if self.via else ():
            s, a = k[1], e.peer_have[p][k[1]] + 1
            upto, t = self.sent.get(k, (-1, -1e9))
            b = min(e.have[s] + 1, a + EDGE_VIA_PADS)
            if a < b and (b - 1 > upto or now - t >= LS_RESEND_S):
                pads = [e.pads[s].get(f) for f in range(a, b)]
                if None not in pads:
                    out.append((s, a, pads))
                    sent[k] = b - 1, now
        if out and alone and not self.rate.setdefault(p, Bucket(LS_BUNDLE_FPS, LS_BUNDLE_BURST, now)).take(now):
            return []
        self.sent.update(sent)
        return out

    def way(self, t, p, rtt):
        self.far.setdefault(p, EdgeDelay()).internet(t, rtt)

    def extra(self, e, s, now):
        """How much longer (s) seat s's pads take to the players they reach through us: from us to the furthest."""
        return max([self._out(p, now) for (p, x), until in self.raised.items()
                    if x == s and now < until and e.last_delay(p) != EDGE_DROP] or [0.0])

    def _out(self, p, now):
        t, x = self.out.get(p, (-1e9, 0.0))
        if now - t >= 1.0 and p in self.far:
            x = max([v / 2 for v, _ in self.far[p]._kept("internet", now)] or [x])
            self.out[p] = now, x
        return x


class Leaving:
    """How a lockstep game ends: a player leaves with A+B+C+Start, a seat is lost or never plays, the room stops
    everybody at one frame; and our own Saturn sent back to its room or its next disc."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.leaver = None              # our Saturn, gone by its own reset as its session ended (leaver_tick)
        self.reset()

    def reset(self):
        self.stop = None                # every console leaves at this frame: dict(frame, game, t, done callback)
        self.left = False               # our player's A+B+C+Start was acted on
        self.end_after = None           # (why, tell): the game ended; we end once our player's A+B+C+Start is up
        self.far_t = {}                 # host: a source out of the game -> when it was last sent back to the room
        self.empty_t = None             # host: since when nobody plays (empty_check)
        self.over_news = None           # and what the room is told if it ends so

    def seat_leaves(self, src, body):
        """Host: a seat's LS_END. With its last words (_last_words) it is dropped at once; else its silence does it."""
        tail, w = body[5:], self.ls.width
        if self.ls.edge is None or body[4:5] != b"\0" or len(tail) < 9 or len(tail) != 9 + tail[8] * w:
            return
        last, first, n = struct.unpack(">iIB", tail[:9])
        x = self.ls.edge.leave(src, last, first,
                               [int.from_bytes(tail[9 + i * w:9 + (i + 1) * w], "big") for i in range(n)])
        if x is not None:
            log.info("lockstep %08X: --sync edge: %s left; an idle pad from frame %d", self.ls.sid,
                     self.ls.per_player.name(src), x)

    def leave_for(self, stop):
        """The session ends for a switch, or back to the room (game LOBBY_PICK): a hook that can reset its console does
        so when this helper does not load the next disc (or the lobby disc) itself (a launcher)."""
        f, now = self.ls.feed, self.L.clock()
        if not (self.ls.active and f is not None):
            return
        if stop["game"] == LOBBY_PICK:
            self.L.presence.set_returning(True)
        if f.leave_gone(now) or stop.get("gone"):
            log.info("lockstep %08X: our Saturn silent %.1f s since its player's leave at run %d: its hook reset it; "
                     "no RESET is sent unless it is heard again", self.ls.sid, now - f.last_rx, f.run)
            self.leaver = dict(feed=f, stop=stop, sid=self.ls.sid, t=now, load=True)
            return
        self._send_away(f, stop, self.ls.sid)

    def watch_far(self, s, now, why):
        """Host: a watcher that cannot keep up with the game (its link works in one direction only, or loses too much)
        is told to go back to the room; again each second it is still heard."""
        if s not in self.ls.relay.dead:
            self.ls.relay.dead.add(s)
            log.info("lockstep %08X: %s %s: it goes back to the room", self.ls.sid, self.ls._src_name(s), why)
            name = self.ls._src_name(s)
            self.L.rooms.game_news("%s stopped watching: its link does not keep up with the game" % name,
                                   "%s stopped watching: bad link" % name)
        self.send_home(s, now)

    def send_home(self, s, now):
        """Host: a console no longer in the game, but still heard, goes back to the room."""
        q = self.ls._peer_of(s)
        if q is not None and q.sess and now - self.far_t.get(s, -1e9) >= 1.0:
            self.far_t[s] = now
            self.L._send(D_LS_END, struct.pack(">IB", self.ls.sid, 0), q)

    def _send_away(self, f, stop, sid, reset=True):
        """leave_for's last step. reset False: only a launcher's load. Returns whether it was done."""
        back = stop["game"] == LOBBY_PICK
        if self.L.leave_to_room() if back else not self.L.hook_reset(stop["game"]):
            log.info("lockstep %08X: our Saturn leaves at run %d (stop frame %s); the launcher loads the %s", sid,
                     f.run, stop["frame"], "disc it goes back with" if back else "next disc")
        elif not reset:
            return False
        elif f.can_reset:
            log.info("lockstep %08X: our Saturn's hook resets the console at run %d (stop frame %s)", sid, f.run,
                     stop["frame"])
            for _ in range(3):
                self.ls.deliver(ls_reset())
        else:
            self.L.reset_needed = True          # nothing here can reset it: its player must
            log.info("lockstep %08X: our Saturn leaves at run %d (stop frame %s); its hook cannot reset it", sid,
                     f.run, stop["frame"])
        return True

    def leaver_in(self, data):
        """Our Saturn's bytes after a session that counted it as gone: its game's packets say it is still there."""
        if self.leaver is not None:
            self.leaver["feed"].feed(data)
            self.leaver_tick(self.L.clock())

    def leaver_may_hold(self):
        """A console counted as gone whose combo may still be held, were it only loading."""
        return self.leaver is not None and self.leaver["feed"].leave_may_hold(self.L.clock())

    def leaver_tick(self, now):
        """A console counted as gone is sent away only once its combo cannot be held any more: a launcher loads its
        disc then; a RESET goes only to one heard again, and still talking."""
        w = self.leaver
        if w is None or self.leaver_may_hold():
            return
        f = w["feed"]
        alive = f.lead_t > w["t"] and now - f.last_rx < LS_LEAVE_GONE_S
        load, w["load"] = w["load"], False
        if (alive or load) and self._send_away(f, w["stop"], w["sid"], reset=alive):
            self.leaver = None

    def back_to_room(self):
        """The game ends with no stop frame: our console goes back to the room when the session ends."""
        if self.ls.sid is not None and self.stop is None:
            self.stop = dict(frame=None, game=LOBBY_PICK, t=self.L.clock(), own=True)

    def on_release(self, why=None, tell=True):
        """Our player's leave, and an end of the game (why), act once A+B+C+Start is up: a console reset with it held
        boots to the BIOS CD player."""
        if why:
            self.end_after = (why, tell)
        f = self.ls.feed
        if f is not None and f.leave_held(self.L.clock()):
            return
        if self.end_after:
            self.ls.end(*self.end_after)
        elif f is not None and f.leaving and not self.left:
            self.our_player_left()

    def our_player_left(self):
        """Our player pressed A+B+C+Start (the hook's LEAD): the host (the room's host whenever it plays) ends the game
        for everyone at one frame, back to the room; anyone else leaves alone and its port plays on as an idle pad."""
        # the host's stop waits for our run: say so
        gone = not self.ls.host and self.ls.feed.leave_gone(self.L.clock())
        if self.left or not self.ls.active or self.stop is not None and not gone:
            return
        self.left = True
        if self.ls.host and self.ls.relay is not None:
            log.info("lockstep %08X: our player, the host, ends the game for everyone", self.ls.sid)
            self.stop_all(LOBBY_PICK, None)
            return
        log.info("lockstep %08X: our player leaves; the others play on with an idle pad in our port", self.ls.sid)
        if self.stop is None:
            self.stop = dict(frame=None, game=LOBBY_PICK, t=self.L.clock(), own=True)
        self.ls.end("our player left the game")

    def stop_all(self, game, done, over=None):
        """Host: bundle nothing past the next frame, so every console stops at the same run; once each has reached it
        (or LS_STOP_S), the session ends for a switch and done() runs. Returns that frame, or None (not the host).
        over: dict(why, news) when the game is over and not switched."""
        if not (self.ls.host and self.ls.relay is not None and self.ls.sid is not None):
            return None
        self.ls.bundles.flush()
        if self.ls.sid is None:            # our Saturn's line was dead: the game is over for every console
            if done:
                done()
            return None
        now = self.L.clock()
        if self.stop is not None:
            self.stop.update(game=game, done=done)
            for k in ("why", "news"):
                self.stop.pop(k, None)
            return self.stop["frame"]
        if self.ls.edge is not None:       # edge: no host bundles; every console stops at the host's horizon
            self.ls.edge.hold(self.ls.edge.horizon)
            frame = self.ls.edge.horizon
        else:
            f = self.ls.relay.loc_close()  # past what a console playing alone may already have played
            self.ls.relay.hold = f if self.ls.relay.hold is None else min(self.ls.relay.hold, f)
            frame = self.ls.relay.hold
        self.stop = dict(frame=frame, game=game, t=now, done=done, sent=0.0, **over or {})
        frame = self.stop["frame"]
        log.info("lockstep %08X: every console stops at frame %d (next game %08X)", self.ls.sid, frame, game)
        self.stop_tick(now)
        return frame

    def stopped(self):
        """Sources in the session that have not reached the stop frame (those never heard from are not waited on)."""
        st, r, e = self.stop, self.ls.relay, self.ls.edge
        heard = {self.ls.recv[h] for h in self.ls.acked if h in self.ls.recv}
        out = []
        for s in range(len(self.ls.srcs)):
            if s in r.dead or (e is not None and e.gone(s)) or (s != self.ls.src and s not in heard) or \
                    (s == self.ls.src and (not self.ls.active or self.ls.feed.leave_gone(self.L.clock()))):
                continue
            run = self.ls.feed.run if s == self.ls.src else self.ls.bundles.runs.get(s, -1)
            if 0 <= run < st["frame"] or (run < 0 and s != self.ls.src and s not in self.ls.bundles.runs):
                out.append(s)
        return out

    def stop_tick(self, now):
        st, e = self.stop, self.ls.edge
        if e is not None:               # who sends no pad any more would keep the others from the stop frame
            for s in e.not_run()[0] + [self.ls.src] * self.ls.feed.leave_gone(now):
                if s < e.nsrc and not e.gone(s) and not e.watching(s):
                    log.info("lockstep %08X: seat %d (%s) sends no more pads: idle to the stop from frame %d",
                             self.ls.sid,
                             s + 1, self.ls._src_name(s), e.drop(s))
        if now - st["sent"] >= LS_START_S:
            st["sent"] = now
            body = struct.pack(">III", self.ls.sid, st["frame"], st["game"])
            for hid in self.ls.recv:
                p = self.L.peers.get(hid)
                if p and p.sess:
                    self.L._send(D_LS_STOP, body, p)
        late = self.stopped()
        if late and now - st["t"] < LS_STOP_S or self.ls.feed is not None and self.ls.feed.leave_held(now):
            return
        if late:
            log.info("lockstep %08X: %s did not reach frame %d in %.0f s; the switch goes on", self.ls.sid,
                     ", ".join(self.ls._src_name(s) for s in late), st["frame"], LS_STOP_S)
        else:
            log.info("lockstep %08X: every console is at frame %d after %.2f s", self.ls.sid, st["frame"],
                     now - st["t"])
        self.ls.end(st.get("why", "the host switches the game"))

    def seat_left(self, src, why, news=("%s left - playing on as an idle pad", "%s left: an idle pad now")):
        """Host: a console left the game; the rest play on with an idle pad in its port, if it plays one."""
        name = self.ls._src_name(src)
        port = self.ls.relay.ports.index(src) if src in self.ls.relay.ports else None
        if port is None:
            log.info("lockstep %08X: %s, watching: %s at frame %d", self.ls.sid, name, why, self.ls.relay.frame_now())
            return
        log.info("lockstep %08X: seat %d (%s): %s at frame %d; %s", self.ls.sid, port + 1, name, why,
                 self.ls.relay.frame_now(), "it plays on as an idle pad" if self.ls._players() else "nobody plays now")
        self.seat_news(name, news)

    def no_show(self, src):
        self.seat_left(src, "no pad for its first run and no sign of its console in %.0f s" % self.ls.relay.no_show,
                       ("%s didn't load - playing on without them", "%s didn't load: playing on"))

    def still_booting(self, before, now):
        for src in sorted(self.ls.relay.spared - before):
            log.info("lockstep %08X: %s has no first run %.0f s in, but its console showed life %.0f s ago: still "
                     "booting, waited for", self.ls.sid, self.ls._src_name(src), now - self.ls.relay.t_start,
                     now - self.ls.relay.alive[src])

    def edge_no_show(self, now):
        """The host in Per player: LsRelay.check_no_show for the consoles whose game has sent no run."""
        e, r = self.ls.edge, self.ls.relay
        gone, seats = e.not_run()
        self.ls.per_player.ran = not gone
        spared = set(r.spared)
        for s in r.check_no_show(self.ls.src, gone, seats):
            e.drop(s)
            self.no_show(s)
        self.still_booting(spared, now)

    def seat_news(self, name, news):
        if self.ls._players():
            self.L.rooms.game_news(news[0] % name, news[1] % name)
            return
        what = news[0].partition(" - ")[0] % name
        self.over_news = what + " - the game is over"
        self.L.rooms.game_news(what + " - nobody is playing", what + ": nobody plays")

    def empty_check(self, now):
        """Host: a game nobody plays any more ends for every console, after the time a watcher has to take a port."""
        r = self.ls.relay
        if self.stop is not None or r.replay is not None or self.ls._players():
            self.empty_t = self.over_news = None
            return
        self.empty_t = now if self.empty_t is None else self.empty_t
        ports = r.ports if self.ls.edge is None else self.ls.edge.ports_at()
        # a port unplugged at the start can be given to nobody
        a_console_waits = any(s is not None for s in ports)
        wait = 0.0 if len(r.absent) >= self.ls.seats else LS_EMPTY_S if a_console_waits else LS_HANDOVER_S
        if now - self.empty_t < wait:
            return
        log.info("lockstep %08X: nobody has played for %.0f s: the game is over for everyone", self.ls.sid,
                 now - self.empty_t)
        news = self.over_news if self.over_news and len(self.over_news) <= NEWS_MAX else \
            "Nobody is playing - the game is over"
        self.stop_all(LOBBY_PICK, None, dict(why="nobody plays any more", news=news))

    def cut_home(self, now, what):
        """A seat or a watcher the host has given up on, while we still hear it: its game is no longer the others'. Our
        Saturn goes back to the room, and its player is told why."""
        log.info("lockstep %08X: %s: our Saturn leaves the game", self.ls.sid, what)
        self.L.news.tell("Your link to the other players broke: you are back in the room",
                           "Your link broke: back in the room")
        self.stop = dict(frame=None, game=LOBBY_PICK, t=now, own=True)
        self.ls.end("the host gave us up")

    def host_quiet_end(self, now):
        f = self.ls.feed
        log.info("lockstep %08X: our Saturn silent %.1f s at run %d (reset?); the game ends for every seat",
                 self.ls.sid, now - f.last_rx, f.run)      # the host's console is gone: the seats go back to the room
        self.stop = dict(frame=None, game=LOBBY_PICK, t=now, done=None, sent=0.0, gone=f.leave_hook)
        self.ls.end("our Saturn went quiet", over=False)   # gone: it pressed A+B+C+Start, so no RESET (leave_for)
        self._quiet_away()

    def seat_quiet_end(self, now):
        f = self.ls.feed
        log.info("lockstep %08X: our Saturn silent %.1f s at run %d (reset?); we leave the game", self.ls.sid,
                 now - f.last_rx, f.run)
        if f.leave_hook:                # it pressed A+B+C+Start: watched as a console that has gone (leave_for)
            self.stop = dict(self.stop or dict(frame=None, game=LOBBY_PICK, t=now, own=True), gone=True)
        self.ls.end("our Saturn went quiet", over=False)
        self._quiet_away()

    def _quiet_away(self):
        self.L.set_local(where=W_AWAY, partner=NO_HID)
        if self.leaver is None:         # a leaver's line: a hang-up resets a waiting hook, so the Server ends it by
            self.L.line.drop("our Saturn was reset: its line is free for its next call")    # itself, its hold over


class HostDelay:
    """The input delay of a lockstep game, as its host sets it: Adaptive, Fixed, At breaks, or a game's own. What the
    consoles ask for, how long they wait, and when it may come down."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.host_pace = None           # Adaptive's host: how fast our own console runs right now (RunPace)
        self.lent = None                # and (the faster rate it lends the delay for, each console's waits then)
        self.links_of = {}              # source -> its hook's queue, its ask, waits, LEAD (host; LsFeed.link)
        self.asked = {}                 # source -> its waits count when its ask was last taken (host)
        self.lowered = None             # (frame, frames) of the last lowering not yet put back (host)
        self.lower_after, self.backoff = 0.0, LS_LOWER_BACKOFF_S[0]
        self.stall_hist = {}            # source -> deque of (frame, its hook's stalls) over the last window (host)
        self.paced = None               # the sources the last lowering judged by (host; logged when it changes)
        self.need_hist = {}             # source -> deque of (frame, its ask) over the last window (host)
        self.delay_time = None          # (step rate, the delay in runs at it, the time it stands for) (host)
        self.trial = 0.0                # until then a raise or a new step rate's delay is on trial (host)
        self.last_hist = {}             # source -> deque of (frame, frames its pad was the last in) (host)
        self.dmode = DM_ADAPTIVE        # the delay mode acted on (host)
        self.fixed = None               # fixed: the delay it froze at (host)
        self.game_fixed = None          # the game's own delay, which no mode moves (host; ROOM_FIXED_DELAY)
        self.live = None                # host: the method set while playing, dict(mode, n) (method())
        self.switches = []              # each one: dict(t, frame, mode, n, delay, when)
        self.game_capped = False        # checked against every played console's hook queue

    def mode(self):
        return self.chosen()[0]

    def chosen(self):
        """(the input delay mode now, Fixed's frames or 0): the room's, else the start's or the session file's. Per player
        is Adaptive here: its own seats follow that, and a game the host bundles plays it."""
        if self.live:
            return self.live["mode"], self.live["n"]
        if self.ls.rcfg:
            r = self.L.rooms.room()
            if r is not None and r.start and r.start["sid"] == self.ls.rcfg["sid"]:
                m, n = r.dmode, r.fix
            else:
                m, n = self.ls.rcfg.get("dmode", DM_ADAPTIVE), self.ls.rcfg.get("fix", 0)
        else:
            m, n = self.ls.cfg.get("dmode", DM_ADAPTIVE) if self.ls.cfg else DM_ADAPTIVE, 0
        return DM_ADAPTIVE if m == DM_EDGE else m, n

    def _stalls_of(self, s):
        """Its hook's stall count (16-bit, as reported), or None: ours from the feed, a seat's from its last D_LS_IN."""
        if s == self.ls.src and self.ls.feed is not None:
            return self.ls.feed.aux["stalls"]
        st = self.ls.session_log.stats.get(s)
        return None if st is None else st["stalls"]

    def _stall_share(self, s, frame, win=None):
        """Share of the last LS_LOWER_S of frames (win) on which this console's hook stalled, or None (not yet
        known)."""
        return self._share(self.stall_hist, s, frame, self._stalls_of(s), win)

    def _last_share(self, s, frame, win=None):
        """Share of the last LS_LOWER_S of frames the host waited on this console's pad (the last one in), or None."""
        last = self.ls.relay.last
        return self._share(self.last_hist, s, frame, last[s] if s < len(last) else None, win)

    def _share(self, hist, s, frame, n, win=None):
        """Share of the last LS_LOWER_S of frames (win) a count (16-bit) rose on, from its history in hist, or None."""
        if n is None:
            return None
        h = hist.setdefault(s, collections.deque())
        win = win or ls_runs(LS_LOWER_S, self.step_rate())
        if not h or h[-1][0] != frame:
            h.append((frame, n))
        while len(h) > 1 and h[1][0] <= frame - win:
            h.popleft()
        f0, n0 = h[0]
        if frame - f0 < win * 0.9:
            return None
        return ((n - n0) & 0xFFFF) / float(frame - f0)

    def step_rate(self):
        """Host: the game's step rate, as our own Saturn's feed measures it (60 while it has none)."""
        return getattr(self.ls.feed, "rate", 60.0)

    def up_rate(self, rate):
        """Host: the step rate, or the faster one the last second alone reads as (a raise does not wait for a
        second)."""
        fps = getattr(self.ls.feed, "fps", 0.0)
        up = max(rate, ls_rate_up(fps)) if fps > rate * (1 + LS_RATE_SNAP) else rate
        # the seconds before the hook's word were a faster screen's
        return min(up, getattr(self.ls.feed, "cap", None) or up)

    def _need(self, link, margin=True, rate=None):
        """A console's ask in runs at the host's step rate (or `rate`), with the margin or bare (a link with no time:
        its own count, in runs at its own rate)."""
        if link.get("ask") is None:
            return link["need"] - (0 if margin else ls_margin(self.ls.feed.fps if self.ls.feed is not None else 0.0))
        return int(math.ceil((link["ask"] + LS_MARGIN_S * margin) * (rate or self.step_rate()) - 1e-9))

    def _hold_time(self, cap, consoles, links):
        """Host: the delay is held as a time. When the step rate changes (a 60/s menu to a 30/s event) it becomes that
        time in runs at the new rate, at one frame on every console; the asks and LEAD move the time between. Onto a
        faster screen it is no more than the consoles' asks there (a raise before the rate was seen counted slow
        runs)."""
        r = self.ls.relay
        rate, have = self.step_rate(), r.delay_now()
        rate0, runs0, secs = self.delay_time or (rate, have, have / rate)
        if self.lent and rate == rate0:
            return                      # the runs lent are no part of the time held
        if have != runs0 and not self.lent:
            secs = have / rate0
        if rate != rate0:
            ask = max(self._need(links[s]) for s in consoles) if all(links[s].get("ask") is not None
                                                                     for s in consoles) else None
            want = ls_hold_runs(secs, rate, rate0, ask, cap)
            if self.lent:
                want, self.lent = max(want, have) if rate >= self.lent[0] else want, None
                self.host_pace.wrong = False
            log.info("lockstep %08X: %.0f runs/s -> %.0f: input delay %d -> %d frames at frame %d (%.0f ms)",
                     self.ls.sid,
                     rate0, rate, have, want, r.next, want * 1000.0 / rate)
            if want != have:
                r.add_delay(want - have)
                if want < have:
                    r.changed = r.next
            self.need_hist.clear()
            self.lowered = None
            self.trial = self.L.clock() + LS_LOWER_S
            if self.fixed is not None:
                self.fixed = want
            if want != int(math.ceil(secs * rate - 1e-9)):
                secs = want / rate
            have = want
        self.delay_time = (rate, have, secs)

    def _lend(self, now, cap, consoles, links):
        """Host: a faster screen may be up (RunPace): the delay is what its time will be there before the rate has
        followed, two seconds on; back if it does not follow. In the bundles, as every change."""
        r = self.ls.relay
        rate, held, secs = self.delay_time
        fast, have = self.host_pace.fast(now, rate, self.ls.feed.cap), r.delay_now()
        known = all(links[s].get("ask") is not None for s in consoles)
        if not self.lent and self.host_pace.wrong and self.host_pace.paused(now):
            return                      # its loads bring no faster screen: only runs that are faster count
        if fast > rate and not self.lent and not r.lower:
            want = ls_hold_runs(secs, fast, rate, max(self._need(links[s], True, fast) for s in consoles) if known
                                else None, cap)
            if want > have:
                self.lent, self.lowered = (fast, {s: links[s]["waits"] for s in consoles}), None
                r.add_delay(want - have)
                log.info("lockstep %08X: maybe %.0f runs/s, not %.0f: input delay %d -> %d frames at frame %d",
                         self.ls.sid,
                         fast, rate, have, want, r.next)
        elif fast <= rate and self.lent:
            want = held                 # a console that waited meanwhile gets its ask, counted at this rate
            if known and any(links[s]["waits"] != self.lent[1].get(s) for s in consoles):
                want = max(held, min(cap, max(self._need(links[s]) for s in consoles)))
            self.lent, r.changed, self.host_pace.wrong = None, r.next, True
            r.add_delay(min(want, have) - have)
            log.info("lockstep %08X: still %.0f runs/s: input delay %d -> %d frames from frame %d", self.ls.sid, rate,
                     have,
                     min(want, have), r.next)

    def adapt(self, rate_only=False):
        """Host: the input delay every console needs. Raised to the largest new ask (a console waited: its round trip
        in frames and a margin), within what every console's hook holds; put back after a lowering that a console
        then waited on; lowered when every console's hook held more bundles than it needed for LS_LOWER_S of runs.
        Every change is made in the bundles, so every console makes it at the same frame."""
        r = self.ls.relay
        if r.replay is not None:
            return                      # the recording carries the delay it played with
        if self.game_fixed is not None:
            return self._hold_game_delay()
        now = self.L.clock()
        mode, n = self.chosen()
        if mode != self.dmode:
            log.info("lockstep %08X: input delay mode %s -> %s at frame %d", self.ls.sid, DELAY_MODES[self.dmode],
                     DELAY_MODES[mode], r.next)
            self.dmode, self.lent = mode, None
            if mode != DM_FIXED:
                self.fixed = None
        r.breaks = LS_BREAK_RUNS if mode == DM_BREAKS else 0
        if mode == DM_FIXED and n:
            self.delay_time = self.fixed = None     # the frames the host chose, at any step rate
            return self._hold_chosen(n)
        if mode == DM_FIXED and self.fixed is None and self.ls.t_first is not None and \
                now - self.ls.t_first >= LS_FIX_MAX_S and not rate_only:
            self._fix(now)
        consoles, links = self.console_links()
        if consoles is None:
            return
        cap = min(links[s]["queue"] for s in consoles) - 2
        self._hold_time(cap, consoles, links)
        if rate_only:
            return
        if self.fixed is not None:
            for s in consoles:
                self.asked[s] = links[s]["waits"]   # a wait while frozen asks for nothing, now or later
            return
        if mode == DM_ADAPTIVE and self.host_pace is not None:
            self._lend(now, cap, consoles, links)
        for s in consoles:
            if links[s]["waits"] is not None and links[s]["wait_run"] < self.ls.loc_void:
                self.asked[s] = links[s]["waits"]
        fresh = [s for s in consoles if links[s]["waits"] is None or links[s]["waits"] != self.asked.get(s)]
        for s in fresh:
            self.asked[s] = links[s]["waits"]
        have = r.delay_now()
        # a console faster than the session (stalls past LS_PACE_STALLS beside one that stalls no more than that, which
        # sets the pace) does not move the delay; when no console is that steady (the line is late for all), every
        # one counts. A faster console's stalls are its clock's and its pads come in early; when the host waits on a
        # console's pad (the last one in) on LS_PACE_LAST of the runs it stalls on or more, its stalls are its own
        # line's (a delay under its loop), whatever their share, and its waits, ask and LEAD must move the delay (#20:
        # a 106 ms line stalled past 2% at 7 frames, was counted faster, and the delay stayed at its ask less the
        # margin). Its own stalls are the measure: a fixed share of runs would sit between LS_PACE_STALLS and a line
        # that stalls, and is last in, on 3% of them (#34). One counted faster stays so up to LS_PACE_LAST_KEEP of its
        # stalls, so its loop's tail does not flip it to setting the pace (+ the margin) and back
        rate = self.step_rate()
        lower_runs = ls_runs(LS_LOWER_S, rate)
        share = {s: self._stall_share(s, r.next, lower_runs) for s in consoles}
        last = {s: self._last_share(s, r.next, lower_runs) for s in consoles}
        pace = [s for s in consoles if share[s] is not None and share[s] <= LS_PACE_STALLS]
        was = [s for s in consoles if self.paced is not None and s not in self.paced]
        fast = [s for s in consoles if pace and share[s] is not None and share[s] > LS_PACE_STALLS and
                (last[s] is None or last[s] < (LS_PACE_LAST_KEEP if s in was else LS_PACE_LAST) * share[s])]
        judged = [s for s in consoles if s not in fast]
        if judged != self.paced:
            self.paced = judged
            if fast and pace:
                log.info("lockstep %08X: the pace is set by %s; %s stalled on %s of the last %d runs (faster than the "
                         "session): its waits and LEAD do not move the delay", self.ls.sid,
                         ", ".join(self.ls._src_name(s) for s in pace), ", ".join(self.ls._src_name(s) for s in fast),
                         ", ".join("%.0f%%" % (100 * share[s]) for s in fast), lower_runs)
        # a faster console's waits are mostly the rate's; its round trip still delays its pads, so it asks for that
        # without the margin (its need less LS_DELAY_MARGIN). Every console's whole ask (its loop's LS_LOOP_Q x
        # frames/s + the margin) is its floor, a faster one's too (it may only be ahead of one that lost time): LEAD's
        # fewest held over a quiet window never takes the delay below the loop the console measured, until LS_FLOOR_S
        # after the wait that measured it (a slow spell's ask lapses, and LEAD brings the delay down)
        quick = [s for s in fresh if s not in judged]
        fresh = [s for s in fresh if s in judged]
        floor_runs = ls_runs(LS_FLOOR_S, rate)
        for s in consoles:              # each console's highest ask over the last window: the floor does not
            h = self.need_hist.setdefault(s, collections.deque())     # follow a round trip that wobbles by one
            if links[s]["need"] and r.next - links[s]["wait_run"] < floor_runs and \
                    links[s]["wait_run"] >= self.ls.loc_void:
                a = self._need(links[s], True, rate)
                while h and h[-1][1] <= a:      # only what may still be the highest once this one goes
                    h.pop()
                h.append((r.next, a))
            while h and h[0][0] < r.next - lower_runs:
                h.popleft()
        floor = max([LS_DELAY_MIN] + [self.need_hist[s][0][1] for s in consoles if self.need_hist[s]])
        # a wait that spans a load asks for nothing (LsFeed._waited); no session-rate gate here, it would block a
        # needed raise
        asking = fresh
        # a wait in a second that read faster than the rate held: a faster screen has likely begun, and waits for no
        # second second
        want = 0
        if asking or quick:
            up = self.up_rate(rate)
            want = min(max([self._need(links[s], True, up) for s in asking] +
                           [self._need(links[s], False, up) for s in quick]), cap)
        asks = lambda: ", ".join("%s %d" % (self.ls._src_name(s), self._need(links[s])) for s in consoles)
        if self.lowered and r.next - self.lowered[0] >= lower_runs and not any(
                links[s]["waits"] is not None and links[s]["wait_run"] >= self.lowered[0] for s in fresh):
            self.lowered = None         # a whole window with no wait after it: the lowering held (a later wait asks
            self.backoff = LS_LOWER_BACKOFF_S[0]    # for its own need, not this lowering back)
        if self.lowered and any(links[s]["waits"] is not None and links[s]["wait_run"] >= self.lowered[0]
                                for s in fresh):
            want = max(want, min(have + self.lowered[1], cap))
            self.lower_after, self.backoff = now + self.backoff, min(self.backoff * 2, LS_LOWER_BACKOFF_S[1])
            self.lowered = None
        # a line that loses frames waits past its round trip and margin: a console that waits on its own line (its pad
        # was the last in) while the delay is on trial gets a margin more
        if want <= have and now < self.trial and not r.repeat and any(
                links[s].get("ask") is not None and links[s]["wait_run"] >= r.changed and
                not r.lead_of(links[s]["wait_run"], s) for s in fresh):
            want = min(have + ls_margin(rate), cap)
        if want > have:
            self.trial = now + LS_LOWER_S
            r.add_delay(want - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (asks: %s)", self.ls.sid, have, want,
                     r.next,
                     asks())
            return
        if r.repeat or r.lower or now < self.lower_after or self.lent:
            return
        held = [links[s]["held"] for s in judged]
        if any(h is None for h in held) or any(links[s]["held_from"] < r.changed + LS_QUEUE2 for s in judged):
            return
        k = min(min(held) - 1 - LS_LOWER_SPARE, have - floor)
        if k <= 0 and mode == DM_FIXED and now - self.ls.t_first >= LS_FIX_MIN_S:
            self._fix(now)              # a whole window since the last change left nothing to take
        elif k > 0:
            if self.lowered:            # the last lowering was never put back
                self.backoff = LS_LOWER_BACKOFF_S[0]
            r.add_delay(-k)
            self.lowered = (r.next, k)
            r.changed = r.next
            log.info("lockstep %08X: input delay %d -> %d frames from frame %d (fewest bundles held over %d runs: %s)",
                     self.ls.sid, have, have - k, r.next, lower_runs,
                     ", ".join("%s %s" % (self.ls._src_name(s), links[s]["held"]) for s in judged))

    def _hold_chosen(self, n):
        """Host: Fixed at the frames its player chose: the delay goes to it at the next frame bundled (within the hooks' queue)."""
        r = self.ls.relay
        consoles, links = self.console_links()
        if consoles is not None:
            n = min(n, min(links[s]["queue"] for s in consoles) - 2)
        have = r.delay_now()
        if have != n:
            r.add_delay(n - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (fixed %d, chosen)",
                     self.ls.sid,
                     have, n, r.next, n)

    def method_refused(self, mode, n=None):
        """Why method() would refuse, or None."""
        if not self.ls.host or self.ls.sid is None or self.ls.relay is None:
            return "Not the lockstep host of a game."
        if self.ls.edge is not None:
            return "Per player decides on every helper from the game's start: pick another method for the next game."
        if self.game_fixed is not None:
            return "This game keeps its own delay."
        if mode not in (DM_ADAPTIVE, DM_FIXED) or (mode == DM_FIXED) != (n is not None):
            return "Adaptive, or Fixed with a delay."
        return None

    def method(self, mode, n=None):
        """Host, while a host-bundled game plays: Adaptive or Fixed n from the next frame bundled (every console changes
        at the same frame, through the bundles). None, or why not."""
        err = self.method_refused(mode, n)
        if err:
            return err
        self.live = dict(mode=mode, n=n)
        self.fixed = None
        r = self.ls.relay
        sw = dict(t=round(self.L.clock() - (self.ls.t_first or self.ls.t0), 2), frame=r.next, mode=DELAY_MODES[mode],
                  n=n,
                  delay=r.delay_now(), when=time.strftime("%Y-%m-%d %H:%M:%S"))
        self.switches.append(sw)
        log.info("lockstep %08X: method %s%s from frame %d (%.2f s in, delay %d, at %s)", self.ls.sid,
                 DELAY_MODES[mode],
                 "" if n is None else " %d" % n, r.next, sw["t"], sw["delay"], sw["when"])
        return None

    def method_view(self):
        """Host: the method in play, each seat's delay and the switches, for the page."""
        e = self.ls.edge
        seats = [EDGE_DROP if s is None else e.delay_at(e.horizon, s) for s in e.ports_at()] if e is not None else \
            [self.ls.relay.delay_now()] * self.ls.seats if self.ls.relay is not None else []
        return dict(mode="edge" if e is not None else DELAY_MODES[self.mode()], n=self.chosen()[1] or self.fixed,
                    game_fixed=self.game_fixed, switches=self.switches[-10:],
                    seat_delays=[None if d == EDGE_DROP else d for d in seats])

    def console_links(self):
        """(consoles a port plays, source -> its link), or (None, links) while one of them has not reported."""
        r, f = self.ls.relay, self.ls.feed
        links = dict(self.links_of)
        if f and self.ls.src is not None:
            links[self.ls.src] = f.link()
        # only consoles a port plays: a watcher never delays or affects the players (its asks, waits, LEAD and hook
        # queue move nothing; if it cannot keep up it waits on its own)
        played = set(r._played())
        consoles = [s for s in r.consoles if isinstance(s, int) and s not in r.dead and s in played]
        if not consoles or any(s not in links for s in consoles):
            return None, links
        return consoles, links

    def _hold_game_delay(self):
        """Host: the game's own delay from frame 0, whatever the room's mode. Only a hook queue too short for it lowers
        it, once: when every played console says its queue, or LS_FIX_MIN_S in (an A5 hook never says)."""
        r = self.ls.relay
        consoles, links = self.console_links()
        if not self.game_capped and consoles is not None and (
                all(links[s]["queue"] >= LS_QUEUE2 for s in consoles) or
                self.ls.t_first is not None and self.L.clock() - self.ls.t_first >= LS_FIX_MIN_S):
            self.game_capped = True
            cap = min(links[s]["queue"] for s in consoles) - 2
            if self.game_fixed > cap:
                log.warning("lockstep %08X: the game's input delay %d is past what a hook's queue holds (%s): "
                            "%d from frame %d", self.ls.sid, self.game_fixed, ", ".join(
                                "%s %d" % (self.ls._src_name(s), links[s]["queue"]) for s in consoles), cap, r.next)
                self.game_fixed = cap
        have = r.delay_now()
        if have != self.game_fixed:
            r.add_delay(self.game_fixed - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (the game's own)", self.ls.sid, have,
                     self.game_fixed, r.next)

    def _fix(self, now):
        self.fixed = self.ls.relay.delay_now()
        log.info("lockstep %08X: input delay fixed at %d frames from frame %d (measured %.1f s)", self.ls.sid,
                 self.fixed,
                 self.ls.relay.next, now - self.ls.t_first)


class PerPlayer:
    """The delay choice Per player: every helper sends its pads to every other, and each player's own path decides the
    delay of their own pad."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.drops = {}                 # a peer's name -> [when its last drop was logged, drops not logged since]
        self.wait = None                # [the frame release waits at, since when, when last said]
        self.ran = False                # the host: every console's game has sent a run
        self.next_report = 0.0          # the next edge state line
        self.path_delay = None                # our seat's path budget (EdgeDelay)
        self.seat_delays = None               # the host's per-seat delays (EdgeSeats)
        self.own = None                 # Per player: our seat's own word on its delay (EdgeOwn), and when last asked
        self.own_t = 0.0
        self.via = None                 # the host's pads for helpers with no link to each other (EdgeVia)
        self.budget_t = 0.0
        self.own_delay = None           # a seat: its delay as last logged

    def peers(self):
        """Every other player's helper in this session (--sync edge sends each one our decided pads)."""
        hids = []
        if self.ls.host:
            hids = list(self.ls.recv)
        elif self.ls.rcfg:
            hids = [h for h in self.ls.rcfg["plays"] + list(self.ls.rcfg["watchers"]) if h and h != self.L.hid]
        elif self.ls.cfg:
            for i, nm in enumerate(self.ls.cfg["seats"]):
                p = self.ls.session_file.peer(nm) if i != self.ls.src else None
                if p is not None:
                    hids.append(p.hid)
        return [p for p in (self.L.peers.get(h) for h in hids) if p is not None and p.sess]

    def start(self, delay):
        """Per player: each seat starts at its last session's path (EDGE_PATH_KEEP_S), never under the session's."""
        if not self.ls.host or self.ls.edge is None or not self.ls.edge_v2 or self.ls.host_delay.game_fixed is not None:
            return
        now = self.L.clock()
        last = [self.L.edge_paths.get(self.ls.srcs[s]) if s < len(self.ls.srcs) else None for s in range(self.ls.seats)]
        budgets = [b if b is not None and now - t <= EDGE_PATH_KEEP_S else None for t, b in (x or (0, None)
                                                                                             for x in last)]
        for s, w in enumerate(self.seat_delays.capped(budgets, [delay] * self.ls.seats, self._run_s())):
            if w is not None and w > delay and self.ls.edge.start(s, w):
                log.info("lockstep %08X: Per player: seat %d starts at delay %d (its last path %.0f ms)", self.ls.sid,
                         s + 1, w, budgets[s] * 1000)

    def _run_s(self):
        return edge_run_s(self.ls.feed.rate if self.ls.feed is not None else 0.0)

    def _budgets(self):
        e = self.ls.edge
        out = [e.budget if s == e.seat else e.budgets.get(s) for s in range(e.nsrc)]
        if self.via is not None and self.via.raised:
            now = self.L.clock()
            out = [None if b is None else b + self.via.extra(e, s, now) for s, b in enumerate(out)]
        return out

    def linked(self, p, s):
        """Host: whether the helpers of sources p and s name each other as linked, by their last INFO."""
        a, b = self.ls._peer_of(p), self.ls._peer_of(s)
        return a is None or b is None or a.members is None or b.members is None or \
            b.hid in a.members and a.hid in b.members

    def look(self, now):
        """Host: which helpers do not get another seat's pads."""
        def takes(p):
            q = self.ls._peer_of(p)
            return q is None or bool(q.xflags & X_VIA)
        for p, s in self.via.look(self.ls.edge, now, self.linked, takes):
            log.info("lockstep %08X: Per player: %s's pads do not reach %s: we pass them on (%.0f ms more)",
                     self.ls.sid,
                     self.name(s), self.name(p), 1000 * self.via.extra(self.ls.edge, s, now))
        for p, s in self.via.stuck:
            self._no_link(p, s)

    def _no_link(self, p, s):
        """Host: helper p is too old to take seat s's pads from us, and everyone waits for it. The later seat of the two
        goes back to the room; the others play on with an idle pad there."""
        e, ports = self.ls.edge, self.ls.edge.ports_at()
        if EDGE_DROP in (e.last_delay(p), e.last_delay(s)):     # a watcher waits alone, and the first of two is gone
            return
        out, stay = sorted((p, s), key=lambda x: ports.index(x) if x in ports else len(ports), reverse=True)
        x = e.drop(out)
        self.ls.relay.dead.add(out)
        name, other, old = self.ls._src_name(out), self.ls._src_name(stay), self.ls._src_name(p)
        log.info("lockstep %08X: Per player: no link between %s and %s for %.0f s, and %s takes no pads from us: %s "
                 "goes back to the room, an idle pad from frame %d", self.ls.sid, self.name(out), self.name(stay),
                 LS_LOST_S, self.name(p), name, x)
        short = "%s is out: no link to %s" % (name, other)
        self.L.rooms.game_news("%s is out: no link to %s, and %s's DreamPi or PC is too old to play without one" % (
            name, other, old), short if len(short) <= NEWS_MAX else "%s is an idle pad now" % name)
        q = self.ls._peer_of(out)
        for _ in range(3 if q is not None and q.sess else 0):
            self.L._send(D_LS_END, struct.pack(">IB", self.ls.sid, 0), q)

    def join_delays(self, ports):
        """Host: the delay each watching source in `ports` starts deciding at. Per player: what its own path asks, as a
        seat's (EdgeSeats' cap); its path unknown, or the delay not ours to move: the highest a playing seat has."""
        e = self.ls.edge
        new = [s for s in ports if s is not None and e.watching(s)]
        now = [e.last_delay(s) for s in range(e.nsrc)]
        top = max([d for d in now if d != EDGE_DROP] or [self.ls.delay])
        want = [None] * e.nsrc
        if self.ls.edge_v2 and self.ls.host_delay.game_fixed is None and self.ls.host_delay.mode() == DM_ADAPTIVE:
            want = self.seat_delays.capped(self._budgets(), [top if s in new else d for s, d in enumerate(now)],
                                     self._run_s())
        return {s: top if want[s] is None else want[s] for s in new}

    def measure(self, now):
        """Our seat's legs into its EdgeDelay; the host's per-seat delays every EDGE_WINDOW_S and its drops."""
        e, ed, f = self.ls.edge, self.path_delay, self.ls.feed
        ed.reads = 2 if f.fifo.read2 else 1
        idle = f.loading or (f.step_t is not None and now - f.step_t > 1.0)     # no runs moving: a sample is no path
        run_s = edge_run_s(f.rate)      # Adaptive's step rate: a load's slow second does not move it
        if self.own is not None and self.own.filling(now):
            f.fifo_samples.clear()      # bundles far ahead of their run waited in no one's way
        for q, add in ((f.trips.samples, ed.wait), (f.lead_samples, ed.lead), (f.fifo_samples, ed.fifo)):
            while q:
                x = q.popleft()
                if not idle:
                    add(*x)
        for p in self.peers():
            if p.rtt_samples and not idle and any(e.watching(s) and self._from(p, s) for s in range(e.nsrc)):
                continue                # a watcher waits for our pads alone: its samples are kept until it has a seat
            if p.rtt_samples and any(e.gone(s) and self._from(p, s) for s in range(e.nsrc)):
                p.rtt_samples.clear()   # a dropped seat's helper: nobody waits for our pads there
            at = self.ls.recv.get(p.hid) if self.via is not None and p.rtt_samples else None
            while p.rtt_samples:
                x = p.rtt_samples.popleft()
                if not idle:
                    ed.internet(*x)
                    if at is not None:
                        self.via.way(x[0], at, x[1])
        if now - self.budget_t >= 1.0:
            self.budget_t = now
            thin = self.own is not None and not ed.full    # EdgeOwn has a time for a line not known yet
            have = None if thin else e.delay_at(e.horizon, e.seat)
            e.budget = ed.budget(now, have, run_s) if e.seat < e.nsrc else None
            if self.ls.edge_v2 and e.budget is not None:
                e.budget += EDGE_MARGIN_S       # here alone: the host's schedule and EdgeOwn both go by it
            if self.own is not None and ed.full and e.budget is not None and not idle:
                self.L.edge_own = now, e.budget     # what our next game starts at
        if self.own is not None and now - self.own_t >= 0.05:
            self.floor(now)
        if not self.ls.host:
            return
        if self.ls.host_delay.game_fixed is None and self.ls.host_delay.mode() == DM_ADAPTIVE:
            budgets = self._budgets()
            up = self.ls.host_delay.up_rate(f.rate)
            if self.ls.edge_v2 and e.cap is None and f.fps >= 30:    # a path only while the game runs
                for s, b in enumerate(budgets):
                    if b is not None and s < len(self.ls.srcs) and self.ls.srcs[s]:
                        self.L.edge_paths[self.ls.srcs[s]] = (now, b)
            for s, d in self.seat_delays.evaluate(now, e.own_next, budgets,
                                            [e.last_delay(s) for s in range(e.nsrc)], run_s, idle,
                                            edge_run_s(up) if up > f.rate else None):
                log.info("lockstep %08X: --sync edge: seat %d's delay %d -> %d from frame %d (its path %s, "
                         "%.0f runs/s)%s",
                         self.ls.sid, s + 1, e.last_delay(s), d,
                         e.lower(s, d) if d < e.last_delay(s) else e.schedule(e.horizon, s, d),
                         "unknown" if budgets[s] is None else "%.0f ms" % (budgets[s] * 1000), 1 / run_s,
                         "; " + ed.longest(now) if s == e.seat and ed.longest(now) else "")
        for s in range(e.nsrc):
            heard = e.heard.get(s)
            if s == e.seat or e.gone(s) or e.watching(s) or \
                    now - (e.t0 + LS_NO_SHOW_S if heard is None else heard) < LS_LOST_S:
                continue
            x = e.drop(s)
            name = self.ls._src_name(s)
            log.info("lockstep %08X: --sync edge: seat %d (%s): its helper silent %.0f s; an idle pad from frame %d",
                     self.ls.sid, s + 1, name, LS_LOST_S, x)
            self.ls.leaving.seat_news(name, ("%s left - playing on as an idle pad", "%s left: an idle pad now"))
        if not self.ran:
            self.ls.leaving.edge_no_show(now)

    def floor(self, now):
        """Per player: our seat's delay by its own helper, in play at its next frame (_decide: the next run or
        datagram)."""
        e, f, own = self.ls.edge, self.ls.feed, self.own
        self.own_t = now
        while f.waited:
            own.waited(*f.waited.popleft())
        if e.seat >= e.nsrc or e.own_next <= 0:     # not before its first run: the host sees by its pads that it ran
            return
        sched = e.delay_at(e.decided + 1)
        if sched == EDGE_DROP:
            return
        e.floor = own.delay(now, e.budget, self.path_delay.full, f.rate, f.cap, sched)

    def tick(self, now):
        e = self.ls.edge
        if self.ls.feed is not None and self.path_delay is not None:
            self.measure(now)
        v = self.via
        if v is not None:
            for s in [s for s in e.words if e.too_far(s)]:
                e.words.discard(s)
                self.ls.leaving.watch_far(s, now, "is more than %d frames behind the game" % EDGE_WATCH_FAR)
            if e.words and now >= v.next_t:
                self.look(now)
            v = v if v.via else None
        # an older host takes our first D_LS_EDGE as "it has the save" and sends no more
        wait = self.ls.shared_save.waiting
        for s, own in () if wait else e.laggards(now):
            p = self.ls._peer_of(s)
            if p is not None and p.sess:
                self.L._send(D_LS_EDGE, struct.pack(">I", self.ls.sid) + own + self.ls.state_checks.tail(p, now), p)
        body = None if wait else e.send(now)
        if body is not None or v is not None:
            new = e.sent_new
            for p in self.peers():
                at = self.ls.recv.get(p.hid) if v is not None else None
                got = v.passed(e, at, now, body is None) if at in e.peer_have else ()
                if body is None and not got:
                    continue
                own = e.send_via(now, got) if got else body
                data = struct.pack(">I", self.ls.sid) + own + self.ls.state_checks.tail(p, now)
                # new pads that share a datagram share its loss
                for _ in range(2 if body is not None and new > 1 else 1):
                    self.L._send(D_LS_EDGE, data, p)
        out = self.ls.feed.run < 0 and e.gone(e.seat)      # given up on: its game never joins in the middle
        for f, row in e.release():
            if not out:
                self.ls.feed.add(f, ls_row(list(row), self.ls.width), f)
        if self.ls.host:
            self.ls.relay.at = e.next_rel
        if (not self.ls.host or self.own is not None) and e.seat < e.nsrc and self.path_delay is not None:
            d = e.last_delay(e.seat)    # the host knows our path only as a sum: its leg is named here
            d = d if d == EDGE_DROP else max(d, e.floor)
            if d != self.own_delay and d != EDGE_DROP:
                if self.own_delay is not None:
                    log.info("lockstep %08X: our delay (seat %d) %d -> %d; %s", self.ls.sid, e.seat + 1,
                             self.own_delay, d,
                             self.path_delay.longest(now) or "no path measured")
                self.own_delay = d
        if not self.ls.host and e.ports_at() != self.ls.ports:
            self.ls.ports = e.ports_at()
            log.info("lockstep %08X: the host's ports: %s", self.ls.sid,
                     " ".join("-" if s is None else str(s) for s in self.ls.ports))
        self.ls.pump()
        if self.ls.edge is None:           # its send found our Saturn's line dead: the session is over
            return
        self.watch(now)
        if now >= self.next_report:
            self.next_report = now + LS_REPORT_S
            log.info("lockstep %08X: %s", self.ls.sid, self.text(now))

    def name(self, s):
        return "P%d %s" % (s + 1, self.ls._src_name(s)) if s < self.ls.seats else "W%d %s" % (s - self.ls.seats + 1,
                                                                                              self.ls._src_name(s))

    def text(self, now):
        """--sync edge's state line (periodic and `ctl edge`): ours, what we hold of each seat, each peer's."""
        e = self.ls.edge
        held = " ".join("P%d %d" % (s + 1, e.have[s]) for s in range(e.seats))
        peers = []
        for s in sorted(e.peer_have):
            heard = e.heard.get(s)
            peers.append("%s has %s, heard %s, last %s B" % (
                self.name(s), "/".join(str(x) for x in e.peer_have[s]),
                "%.1f s ago" % (now - heard) if heard is not None else "never", e.rx_size.get(s, "-")))
        drops = ", ".join("%s %d" % (n, d[2]) for n, d in sorted(self.drops.items())) or "none"
        return ("edge state: seat %s, decided %d, released to %d, horizon %d%s; held %s; peers: %s; dropped: %s" % (
            e.seat + 1 if e.seat < e.seats else "none (watching)", e.decided, e.next_rel - 1, e.horizon,
            "" if e.cap is None else ", stop frame %d" % e.cap, held, "; ".join(peers) or "none heard", drops))

    def watch(self, now):
        """A release that waits over EDGE_STALL_S: its frame and the seats it lacks (again each LS_REPORT_S)."""
        f, missing = self.ls.edge.waiting()
        w = self.wait
        if w is None or w[0] != f:
            self.wait = [f, now, None]
            return
        if self.ls.edge.cap is not None and f >= self.ls.edge.cap:
            return                      # the stop frame: no frame past it is meant to come
        if now - w[1] >= EDGE_STALL_S and (w[2] is None or now - w[2] >= LS_REPORT_S):
            w[2] = now
            if missing is None:
                who = "the lockstep host's horizon %d" % self.ls.edge.horizon
            else:
                who = ", ".join("seat %d (%s)" % (s + 1, self.ls._src_name(s)) for s in missing) or "nothing"
            log.info("lockstep %08X: release stalled at frame %d waiting on %s for %.1f s", self.ls.sid, f, who,
                     now - w[1])

    def dropped(self, p, body, err):
        """A D_LS_EDGE of our session that edge_unpack refused: logged (rate-limited per sender), never silent."""
        now, name = self.L.clock(), p.name if p is not None else "?"
        d = self.drops.setdefault(name, [None, 0, 0])      # last logged, not logged since, total
        d[2] += 1
        if d[0] is not None and now - d[0] < EDGE_DROP_LOG_S:
            d[1] += 1
            return
        more = " (%d more dropped since)" % d[1] if d[1] else ""
        d[0], d[1] = now, 0
        log.info("lockstep %08X: dropped a D_LS_EDGE from %s: %s %s (%d B, first %s)%s", self.ls.sid, name,
                 type(err).__name__, err, len(body) - 4, body[4:20].hex(), more)

    def _from(self, p, s):
        """Is s the source this session gave linked helper p? p's id is the link's; s is only what its datagram says.
        The sources (srcs, recv) are fixed at START: a live swap moves ports, never a helper's source."""
        if self.ls.host:
            return self.ls.recv.get(p.hid) == s
        mine = [i for i, h in enumerate(self.ls.srcs)
                if i != self.ls.src and (h == p.hid or (isinstance(h, str) and self.ls.session_file.peer(h) is p))]
        if s < self.ls.seats or s == self.ls.edge.host_seat or self.ls.edge.nsrc > self.ls.seats:
            return s in mine
        # a watcher: its place in our list may not be the host's (the list was still settling at START)
        return not any(i < self.ls.seats for i in mine) and \
            (bool(mine) or (self.ls.rcfg is not None and p.hid in self.ls.rcfg["watchers"]))

    def on_pads(self, p, body):
        if self.ls.edge is None or len(body) < 4 or struct.unpack(">I", body[:4])[0] != self.ls.sid:
            return
        if len(body) > 4 and not self._from(p, body[4]):
            self.dropped(p, body, ValueError("its helper is not seat %d's" % (body[4] + 1)))
            return
        if self.ls.host and not self.ls.shared_save.data:
            self.ls.acked.add(p.hid)    # it took our START; with a save only D_LS_IN says so: that waits for the save
        try:
            tail = self.ls.edge.receive(body[4:], self.L.clock())
        except (struct.error, IndexError, ValueError) as err:
            self.dropped(p, body, err)
            return
        # no tick of ours: Lockstep.tick() runs one for all that this pass read
        self.ls.state_checks.on_checks(p, body[4], tail or b"")


class OwnTurn:
    """The one player whose game says that only they compete plays their own pad at once; the others see it as it
    arrives. Its disc decides that (LS_CAP_TURN)."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.turns = {}                 # host: source -> (run, a bit per player competing then), its hook's latest
        self.raced = -LS_RACE_RUNS      # host: the last run two or more may have competed at, by the reports
        self.told = None                # host: (source, port, x, lim) of the local stretch its console was last told
        self.ended_sent = None          # a seat: our feed's `ended` as the host was last told
        self.need = None                # a seat in a stretch: the first run whose pad the host still lacks
        self.seen = 0                   # the newest D_LS_LOCAL taken (the host's next frame: it only grows)
        self.sent = None                # a seat: the turn report last sent the host

    def want(self):
        """Host: (source, port) of the one player the consoles' games say competes now, or None.
        The report at the latest run counts: a console playing alone is ahead of the rest."""
        r = self.ls.relay
        if not self.L.active_player or not self.turns or self.ls.leaving.stop is not None:
            return None
        trun, mask = max(self.turns.values())
        mask &= ~LS_TURN_HALF
        racing = mask & (LS_TURN_MENU - 1)
        if racing & (racing - 1):
            # two or more compete: their pads are played as ever, and the hook plays none alone for LS_RACE_RUNS after
            # (the next report is up to 3 runs on)
            self.raced = max(self.raced, trun + 3)
            r.loc_from = max(r.loc_from, self.raced + LS_RACE_RUNS)
            return None
        port = mask.bit_length() - 1
        if port < 0 or mask != racing or port >= r.seats:
            return None
        s = r.ports[port]
        # a console whose own game has ended its turn since that report plays nothing alone on the report's word
        return (s, port) if s is not None and s in self.turns and r.loc_ended.get(s, -1) < trun else None

    def own(self):
        """Host, our own console in a stretch: the pads it played alone go to the relay."""
        l, f = self.ls.relay.loc, self.ls.feed
        if l is not None and l["src"] == self.ls.src:
            run = self.ls.relay.next
            while run in f.exact:
                self.ls.relay.lput(self.ls.src, run, f.exact[run])
                run += 1
            if f.ended is not None:
                self.ls.relay.lend(self.ls.src, f.ended)

    def tell(self, resend=False):
        """Host: the stretch's console learns how far it may play (ours at once, a seat's by D_LS_LOCAL), and the
        one before it that it has none."""
        r = self.ls.relay
        for what, src, port, x, frame, why in r.loc_events:
            if what == "begin":
                log.info("lockstep %08X: seat %d (%s) plays its own pad at once from frame %d: the one player "
                         "competing", self.ls.sid, port + 1, self.ls._src_name(src), x)
            else:
                log.info("lockstep %08X: seat %d (%s) played its own pad for frames %d-%d (%s)", self.ls.sid, port + 1,
                         self.ls._src_name(src), x, frame - 1, why or "the turn changed")
                # the others trailed it: their stalls there are no measure of their lines
                self.ls.host_delay.stall_hist.clear()
                self.ls.host_delay.last_hist.clear()
        r.loc_events = []
        l = r.loc
        now = (l["src"], l["port"], l["x"], l["lim"]) if l is not None else None
        if now == self.told and not resend:
            return
        old, self.told = self.told, now
        for st in (old, now) if old is not None and (now is None or old[0] != now[0]) else (now,):
            if st is None:
                continue
            src, port, x, lim = st if st is now else (st[0], 0, 0, 0)
            if src == self.ls.src:
                if self.ls.feed is not None:
                    self.ls.feed.local(port, x, lim)
                    self.own()
                continue
            p = next((self.L.peers.get(h) for h, seat in self.ls.recv.items() if seat == src), None)
            if p is not None and p.sess:
                self.L._send(D_LS_LOCAL, struct.pack(">IBBIII", self.ls.sid, src, port, x, lim, r.next), p)

    def on_local(self, p, body):
        """A seat: the host says which runs our Saturn plays alone, and from which run it lacks the pads."""
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 18 or self.ls.feed is None:
            return
        sid, src, port, x, lim, need = struct.unpack(">IBBIII", body[:18])
        if sid != self.ls.sid or src != self.ls.src or need < self.seen:
            return
        self.seen = need
        self.ls.feed.local(port, x, lim)
        self.need = need if lim > x else None
        if self.need is not None:
            self.send_report()
        self.ls.pump()

    def send_report(self):
        """A seat: who our game says competes and, in a stretch, the pads our Saturn played from the run the host
        lacks."""
        p, f = self.L.peers.get(self.ls.host_hid), self.ls.feed
        if p is None or not p.sess or f is None or self.ls.shared_save.waiting:
            return
        pads, run = [], self.need
        while run is not None and run in f.exact and len(pads) < 64:
            pads.append(f.exact[run])
            run += 1
        self.sent, self.ended_sent = f.turn, f.ended
        t = f.turn or (0xFFFFFFFF, 0)
        self.L._send(D_LS_ACT, struct.pack(">IBIBIBI", self.ls.sid, self.ls.src, t[0], t[1], self.need or 0, len(pads),
                                           0xFFFFFFFF if f.ended is None else f.ended) + ls_row(pads, self.ls.width), p)

    def on_report(self, p, body):
        if not self.ls.host or len(body) < 19 or self.ls.relay is None:
            return
        sid, src, trun, mask, first, n, ended = struct.unpack(">IBIBIBI", body[:19])
        if sid != self.ls.sid or self.ls.recv.get(p.hid) != src or len(body) < 19 + n * self.ls.width:
            return
        if trun != 0xFFFFFFFF and trun >= self.turns.get(src, (-1, 0))[0]:
            self.turns[src] = (trun, mask)
        w = self.ls.width
        for i in range(n):
            self.ls.relay.lput(src, first + i, int.from_bytes(body[19 + i * w:19 + (i + 1) * w], "big"))
        if ended != 0xFFFFFFFF:
            self.ls.relay.lend(src, ended)
        l = self.ls.relay.loc
        if n and (l is None or l["src"] != src) and p.sess:   # it missed the word that its stretch is over
            self.L._send(D_LS_LOCAL, struct.pack(">IBBIII", self.ls.sid, src, 0, 0, 0, self.ls.relay.next), p)
        if self.ls.edge is None:
            self.ls.bundles.emit_later()


class StateChecks:
    """Are the consoles in step: each hook's checks of its game's state, sent to the host, which compares them."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.next = {}                  # host: source -> the next check (run / 4) it lacks of it
        self.due = set()                # host: sources whose checks came and are not acknowledged yet
        self.ack = None                 # a seat: the host's word of it (None: it never said one)
        self.sent = (-1, 0.0)           # a seat: the last run whose check went, and when
        self.off = False                # a seat: the host takes none (an older helper)
        self.told = set()               # host: sources said not to be compared

    def own(self):
        """Host: our own console's checks into the compare."""
        if self.ls.relay is None:
            return
        f = self.ls.feed
        self.ls.relay.parts = self.ls.relay.parts or f.parts     # every console runs the host's disc
        for fr, h in f.hashes:
            self.ls.relay.put_hash(self.ls.src, fr, h)
        f.hashes = []

    def tail(self, p, now):
        """D_LS_EDGE's tail for p. A seat's to the host: EDGE_CHECKS, run / 4 of its first check not acknowledged, a
        count, a byte each (FF: its console sent none at that run). The host's: EDGE_CHECKS, the next it lacks of
        p's."""
        if self.ls.host:
            src = self.ls.recv.get(p.hid)
            if src not in self.due:
                return b""
            self.due.discard(src)
            return struct.pack(">BI", EDGE_CHECKS, self.next[src])
        h = self.ls.feed.hashes if self.ls.feed is not None and p.hid == self.ls.host_hid else []
        if not h or h[-1][0] == self.sent[0] and now - self.sent[1] < EDGE_CHECKS_S:
            return b""
        if self.ack is None and len(h) >= LS_CHECKS_KEEP:
            if not self.off:
                self.off = True
                log.info("lockstep %08X: our Saturn's checks are not compared: the host's helper takes none "
                         "(update it)",
                         self.ls.sid)
            return b""
        self.sent = (h[-1][0], now)
        k, vals = h[0][0] >> 2, bytearray()
        for r, v in h:
            i = (r >> 2) - k
            if i >= 255:
                break
            vals.extend(b"\xff" * (i - len(vals)))
            vals.append(v)
        return struct.pack(">BIB", EDGE_CHECKS, k, len(vals)) + vals

    def on_checks(self, p, src, tail):
        if len(tail) < 5 or tail[0] != EDGE_CHECKS:
            return                      # none, or a later helper's
        k = struct.unpack(">I", tail[1:5])[0]
        if not self.ls.host:
            if p.hid == self.ls.host_hid:
                self.ack = k
                self.ls.feed.hashes = [x for x in self.ls.feed.hashes if x[0] >> 2 >= k]
            return
        n = tail[5] if len(tail) > 5 else 0
        if not n or len(tail) < 6 + n:
            return
        r, have, x = self.ls.relay, self.next.get(src, 0), self.ls.edge.dropped_at(src)
        for i in range(max(k, have), k + n):
            # a dropped seat's console may have played pads from its drop frame on that nobody else did
            if tail[6 + i - k] != 0xFF and 4 * i < r.frame_now() + LS_KEEP and (x is None or 4 * i < x):
                r.put_hash(src, 4 * i, tail[6 + i - k])
        self.next[src] = min(max(have, k + n), 0xFFFFFFFF)
        self.due.add(src)

    def watch(self):
        """Host: each console whose checks are not compared, said once (again when it was since)."""
        r = self.ls.relay
        if r is None or not self.ls.active or r.frame_now() < LS_KEEP:
            return
        no = dict((s, w) for s, w in r.unchecked().items() if w)
        for s in sorted(set(no) - self.told):
            log.info("lockstep %08X: checks not compared: %s (%s)", self.ls.sid, no[s] % self.ls._src_name(s),
                     "seat %d" % (s + 1) if s < self.ls.seats else "watching")
        self.told = set(no)


class LiveSeats:
    """Which console's pad each port plays, changed while the game runs: the host decides, every helper follows at one
    frame."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.in_t = {}                  # host: source -> when its last D_LS_IN came
        self.due = None                 # host: the helpers the room's host wants on the ports, one not ready yet

    def port_wait(self, hid):
        """Host: why this helper's console can be given no port now (every console would stand still until it is there):
        "still starting" or "too far behind", or None."""
        r = self.ls.relay
        s = self.ls.srcs.index(hid) if hid is not None and hid in self.ls.srcs else None
        if s is None or s in r.ports or s in r.dead:
            return None
        if s == self.ls.src:
            run = self.ls.feed.run
        elif self.ls.edge is None:
            run = self.ls.bundles.runs.get(s, -1)
        elif self.ls.state_checks.next.get(s):
            run = 4 * self.ls.state_checks.next[s] - 4        # Per player: a run comes only with its checks,
        elif self.L.clock() - self.in_t.get(s, 1e18) >= 1.0:
            return None                             # or its helper stops saying that it has none yet
        else:
            run = -1
        if run < 0:
            return "still starting"
        return "too far behind" if r.frame_now() - run > LS_BEHIND_S * self.ls.host_delay.step_rate() else None

    def seat_ports(self, hids):
        """Host: the ports play these helpers' pads from the next frame bundled (None, or a helper not in the session:
        an idle pad; a port unplugged at the start stays so). Returns that frame, or None when nothing changes."""
        r = self.ls.relay
        if r is None:
            return None
        if self.ls.edge is not None and self.ls.edge.cap is not None:
            log.info("lockstep %08X: Per player: the ports stay as they are (the game is stopping)", self.ls.sid)
            return None
        self.ls.bundles.flush()
        if self.ls.sid is None:
            return None
        f = r.remap([self.ls.srcs.index(h) if h is not None and h in self.ls.srcs else None for h in hids])
        if f is None:
            return None
        if self.ls.edge is not None:    # edge: the schedule carries the ports, and names the frame every console takes
            delays = self.ls.per_player.join_delays(r.ports)
            f = self.ls.edge.remap(r.ports, delays)
            if f is None:
                return None
            r.map_from = f
            for s, d in sorted(delays.items()):
                log.info("lockstep %08X: Per player: %s, watching until now, decides its pads from frame %d at delay "
                         "%d", self.ls.sid, self.ls._src_name(s), f, d)
        log.info("lockstep %08X: ports from frame %d: %s", self.ls.sid, f, ", ".join(
            "P%d %s" % (p + 1, "-" if s is None else self.ls._src_name(s))
            for p, s in enumerate(r.ports) if p not in r.absent))
        if self.ls.edge is not None:
            self.ls.per_player.tick(self.L.clock())
            return f
        for _ in range(3):
            self.send_map()
        self.ls.bundles.emit()
        return f

    def send_map(self):
        r = self.ls.relay
        body = struct.pack(">IIB", self.ls.sid, r.map_from, r.seats) + bytes(0xFF if s is None else s for s in r.ports)
        for hid in self.ls.recv:
            p = self.L.peers.get(hid)
            if p and p.sess:
                self.L._send(D_LS_MAP, body, p)

    def on_map(self, p, body):
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 9 or self.ls.edge is not None:
            return
        sid, frame, n = struct.unpack(">IIB", body[:9])
        if sid != self.ls.sid or n != self.ls.seats or len(body) < 9 + n:
            return
        ports = [None if s == 0xFF else s for s in body[9:9 + n]]
        if ports != self.ls.ports:
            log.info("lockstep %08X: the host's ports from frame %d: %s", self.ls.sid, frame,
                     " ".join("-" if s is None else str(s) for s in ports))
            self.ls.ports = ports

    def on_seat(self, p, body):
        """The room's host (not in the game, or not its lockstep host) asks us to seat these helpers."""
        if not self.ls.host or len(body) < 5:
            return
        sid, n = struct.unpack(">IB", body[:5])
        r = self.L.rooms.room()
        if sid != self.ls.sid or len(body) < 5 + 8 * n or r is None or r.host != p.hid or not r.start or \
                r.start["sid"] != sid:
            return
        hids, _ = _hids(body, 5, n)
        self.asked([None if h == NO_HID else h for h in hids])

    def asked(self, hids):
        """Host: the ports the room's host asked for, once each console it seats is ready (its own page shows the seats
        already)."""
        wait = [(h, why) for h, why in ((h, self.port_wait(h)) for h in hids) if why]
        if not wait:
            self.due = None
            self.seat_ports(hids)
        elif self.due != hids:
            self.due = hids
            log.info("lockstep %08X: the ports wait: %s", self.ls.sid, ", ".join(
                "%s is %s" % (self.ls._src_name(self.ls.srcs.index(h)), why) for h, why in wait))


class SessionLog:
    """What a lockstep game says of itself: the log's 10 s line, the host's health report to the seats, a console that
    is silent or stuck."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.stats = {}                 # seat -> its Saturn's counters (host)
        self.next_report = 0.0
        self.mark = None
        self.health = None              # the host's last report: dict(t, frame, fps, rows)
        self.unfed_t = None             # a seat: the host's first report since its last bundles
        self.silent = None              # our Saturn's silence being logged: [since, bytes sent it then, next line]
        self.stuck = None               # its last freeze report: (when, run)
        self.next_health, self.health_mark = 0.0, None

    def summary(self):
        f = self.ls.feed
        e = self.ls.edge
        s = "frame %d" % (e.next_rel if e is not None else self.ls.relay.next
                          if self.ls.relay else self.ls.seat_pads.host_next)
        if e is not None:               # Per player: our own seat's delay, as every helper's line says it
            d = e.last_delay(e.seat) if e.seat < e.nsrc else EDGE_DROP
            d = d if d == EDGE_DROP else max(d, e.floor)
            s += ", watching" if d == EDGE_DROP else ", delay %d" % d
        elif self.ls.relay:
            s += ", delay %d" % (self.ls.delay + self.ls.relay.shift)
        elif self.health:
            s += ", delay %d" % self.health["delay"]
        if f:
            s += "; our Saturn: run %d, %d packets, %d B up, %d B down, lead %.1f, %d runs began before their " \
                 "bundle was sent, %d go-backs (%d bundles resent), %d runs filled, %d bad packets, round trip %s, " \
                 "loop %s, hook %s; its counts: stalls %d, drops %d, rx errors %d, waits of 12 ms or more %d (%.2f s)" % (
                     f.run, f.packets, f.up_bytes, f.down_bytes, f.lead_sum / max(1, f.lead_n), f.unsent, f.naks,
                     f.resent, f.gaps, f.parser.bad, "%.0f ms" % (f.trips.rtt * 1000) if f.trips.rtt else "unknown",
                     "%.0f ms" % (f.trips.loop * 1000) if f.trips.loop else "unknown", f.hook_text(),
                     f.aux["stalls"], f.aux["drops"], f.aux["rx_bad"], *f.waited_long)
        if self.ls.relay:
            r = self.ls.relay
            s += "; %s; seats given up %s; late pads %d; last pad in by seat %s; seats %s" % (
                r.desync_text(self.ls._src_name), sorted(x + 1 for x in r.dead) or "none", r.late,
                "/".join(map(str, r.last)),
                " ".join("%s:%s" % (k + 1 if isinstance(k, int) else k,
                                    "/".join(str(v.get(x, "-")) for x in LS_AUX[1:]))
                         for k, v in sorted(self.stats.items(), key=lambda kv: str(kv[0]))))
        if self.ls.probe and f and f.probe:
            s += "; " + self.ls.probe.text(self.ls.seat)
        return s

    def send_health(self, now):
        """Host: each seat's lateness and holds over the last window, and its Saturn's own counts, to every seat."""
        r = self.ls.relay
        self.next_health = now + LS_HEALTH_S
        t0, f0 = self.health_mark or (self.ls.t0, 0)
        fps = (r.next - f0) / max(now - t0, 1e-6)
        self.health_mark = (now, r.next)
        rows = []
        for s, (late, held) in enumerate(r.window()):
            st = self.stats.get(r.ports[s])
            rows.append(dict(late=late, held=held, gone=self.ls.seat_gone(s),
                             stalls=st["stalls"] if st else None, drops=st["drops"] if st else None,
                             rx_bad=st["rx_bad"] if st else None))
        delay = r.delay + r.shift      # in play now: a change waiting for a break is not yet
        self.health = dict(t=now, frame=r.next, fps=fps, rows=rows, delay=delay)
        u = lambda v: LS_UNKNOWN if v is None else min(int(round(v)), LS_UNKNOWN - 1)
        body = struct.pack(">IIHBB", self.ls.sid, r.next, u(fps * 10), min(delay, 255), len(rows)) + b"".join(
            struct.pack(">HHHHHB", u(x["late"]), u(x["held"]), u(x["stalls"]), u(x["drops"]), u(x["rx_bad"]),
                        int(x["gone"])) for x in rows)
        for hid in self.ls.recv:
            p = self.L.peers.get(hid)
            if p and p.sess:
                self.L._send(D_LS_HEALTH, body, p)
        self.ls.live_seats.send_map()

    def on_health(self, p, body):
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 12:
            return
        sid, frame, fps10, delay, n = struct.unpack(">IIHBB", body[:12])
        if sid != self.ls.sid or len(body) < 12 + 11 * n:
            return
        k = lambda v: None if v == LS_UNKNOWN else v
        rows = []
        for i in range(n):
            late, held, stalls, drops, rx_bad, fl = struct.unpack(">HHHHHB", body[12 + 11 * i:23 + 11 * i])
            rows.append(dict(late=k(late), held=k(held), gone=bool(fl & 1), stalls=k(stalls), drops=k(drops),
                             rx_bad=k(rx_bad)))
        now = self.L.clock()
        self.health = dict(t=now, frame=frame, fps=None if fps10 == LS_UNKNOWN else fps10 / 10.0, rows=rows,
                           delay=delay)
    # every console in the game gets bundles 20 times a second: reports without them come to one that was given up on
        self.unfed_t = now if self.unfed_t is None else self.unfed_t
        if frame and self.ls.active and not self.ls.seat_pads.solo and self.ls.leaving.stop is None and \
                self.ls.feed.run >= 0 and now - self.unfed_t >= LS_LOST_S:
            self.ls.leaving.cut_home(now, "the host reports frame %d and sends us no bundles" % frame)

    def window(self, now):
        """Every LS_REPORT_S: frames/s, the Saturn link's bytes and the summary (its stalls), host and seats, edge or
        not (edge's frame: our console's run, its relay is not fed)."""
        if self.ls.active and now >= self.next_report:
            self.next_report = now + LS_REPORT_S
            self.ls.state_checks.watch()
            f, (t, up, down, fr) = self.ls.feed, self.mark
            frame = f.run if self.ls.edge is not None else self.ls.relay.next if self.ls.relay else self.ls.seat_pads.host_next
            dt = max(now - t, 1e-6)
            log.info("lockstep %08X: %.0f frames/s, Saturn link %.0f B/s up %.0f B/s down; %s", self.ls.sid,
                     (frame - fr) / dt, (f.up_bytes - up) / dt, (f.down_bytes - down) / dt, self.summary())
            self.mark = (now, f.up_bytes, f.down_bytes, frame)

    def silence_watch(self, now):
        """Our Saturn silent mid-game (it played a run): one line at LS_SILENT_LOG_S with what it last sent (a step, or
        a wait's STALL and the run it waits for: a hook in a wait sends one every ~0.5 s), the bundles we sent it since
        (still going out: the line down is alive), the line's errors and the other seats; a short line every
        LS_SILENT_EVERY_S; and a line when it sends again. A hang, a wait and a lost line read apart there.
        It only logs: nobody is given up on here. Off with --silence-log off."""
        f = self.ls.feed
        if not self.L.silence_log or not self.ls.active or f is None or f.run < 0:
            return
        quiet = now - f.last_rx
        if self.silent is not None and quiet < LS_SILENT_LOG_S:
            log.info("lockstep %08X: our Saturn (seat %s) is back after %.1f s silent: run %d, %s", self.ls.sid,
                     self.ls._seat_no(), now - self.silent[0] - quiet, f.run, self._last_packet())
            self.silent = None
            return
        if quiet < LS_SILENT_LOG_S:
            return
        if self.silent is None:
            self.silent = [f.last_rx, f.down_bytes, now + LS_SILENT_EVERY_S]
            sent = max(f.sent_at.values()) if f.sent_at else None
            log.info("lockstep %08X: our Saturn (seat %s) silent %.1f s; last packet: run %d, %s; bundles to it: "
                     "next %d, the last sent %s; %d B sent it since its last packet; %d bad packets, %d naks, "
                     "its rx errors %d, keepalive %s; %s", self.ls.sid, self.ls._seat_no(), quiet, f.run, self._last_packet(), f.sent,
                     "%.1f s ago" % (now - sent) if sent is not None else "never", f.down_bytes - f.down_rx,
                     f.parser.bad, f.naks, f.aux["rx_bad"],
                     "yes" if f.keepalive else "no", self._others_text(now))
        elif now >= self.silent[2]:
            self.silent[2] = now + LS_SILENT_EVERY_S
            log.info("lockstep %08X: our Saturn (seat %s) still silent %.0f s at run %d; last packet: %s; %s; %d B "
                     "sent it since", self.ls.sid, self.ls._seat_no(), quiet, f.run, self._last_packet(),
                     self._stuck_text(now), f.down_bytes - self.silent[1])

    def _last_packet(self):
        f = self.ls.feed
        return "a wait's STALL for run %d" % f.waiting if f.stalled and f.waiting is not None else "a step"

    def _others_text(self, now):
        r = self.ls.relay
        if r is not None and isinstance(r.heard, list):
            return "the other seats: " + (", ".join(
                "%s heard %.1f s ago, console %.1f s ago%s" % (self.ls._src_name(s), now - r.heard[s], now - r.alive[s],
                                                               " (given up)" if s in r.dead else "")
                for s in range(r.nsrc) if s != self.ls.src) or "none")
        host = self.L.peers.get(self.ls.host_hid)
        return "the host's helper %s, its frame %d" % (host.state if host else "gone", self.ls.seat_pads.host_next)

    def stuck_said(self, f):
        """Our Saturn's freeze reports, logged; the silence log says that one came."""
        for run, pc, sr, pr, word in f.stuck.seen:
            self.stuck = (self.L.clock(), run)
            log.info("lockstep %08X: our Saturn (seat %s) reports its main loop stuck: run %d, PC %08X, SR %08X, "
                     "PR %08X, word %08X", self.ls.sid, self.ls._seat_no(), run, pc, sr, pr, word)
        f.stuck.seen = []

    def _stuck_text(self, now):
        t = self.stuck
        if t is None or self.silent is None or t[0] < self.silent[0]:
            return "no freeze report"
        return "a freeze report for run %d %.0f s ago" % (t[1], now - t[0])


class SharedSave:
    """The save every console of a game starts from: the host's, sent in pieces to the seats before their game
    starts."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.data = None                # the session's shared save (b"": the host has none); None: no shared save
        self.packed = None              # as save_pack makes it, once our Saturn asks for it so
        self.buf = None                 # a seat: the host's save as it arrives
        self.got, self.crc = set(), 0

    @property
    def waiting(self):
        """A seat still receiving the host's save: no START for our Saturn, no D_LS_IN or D_LS_EDGE (the host keeps
        sending)."""
        return self.buf is not None

    def start_tail(self):
        """The LS_START tail: the shared save's length and CRC (LS_NO_SAVE: none)."""
        if self.data is None:
            return struct.pack(">HI", LS_NO_SAVE, 0)
        return struct.pack(">HI", len(self.data), zlib.crc32(self.data) & 0xFFFFFFFF)

    def expect(self, total, crc):
        """A seat: what the host's START says of the save to come."""
        if total == 0:
            self.data = b""
        elif total != LS_NO_SAVE and total <= SAVE_MAX:
            self.buf, self.crc = bytearray(total), crc
        elif total != LS_NO_SAVE:
            self.buf, self.crc = bytearray(), None      # never whole: no START without it
            log.warning("lockstep %08X: the host's save is %d bytes, over %d: our Saturn does not start", self.ls.sid,
                        total, SAVE_MAX)

    def send(self, p):
        for off in range(0, len(self.data or b""), LS_SAVE_PIECE):
            self.L._send(D_LS_SAVE, struct.pack(">IHH", self.ls.sid, len(self.data), off) +
                         self.data[off:off + LS_SAVE_PIECE], p)

    def on_save(self, p, body):
        if self.buf is None or len(body) < 8 or p.hid != self.ls.host_hid:
            return
        sid, total, off = struct.unpack(">IHH", body[:8])
        piece = body[8:]
        if sid != self.ls.sid or total != len(self.buf) or off + len(piece) > total or off in self.got:
            return
        self.buf[off:off + len(piece)] = piece
        self.got.add(off)
        if sum(min(LS_SAVE_PIECE, total - o) for o in self.got) < total:
            return
        if zlib.crc32(bytes(self.buf)) & 0xFFFFFFFF != self.crc:
            log.info("lockstep %08X: the host's save failed its check; asking again", self.ls.sid)
            self.got = set()
            return
        self.data, self.buf = bytes(self.buf), None
        log.info("lockstep %08X: the host's save is here (%d bytes)", self.ls.sid, len(self.data))
        self.ls.seat_pads.send()


class SessionFile:
    """A test game without a room, from a file (sbhelper_session.json) that names its players: the first one's helper
    starts it once each is on the disc. It can play a recording, record, and hold every console at one frame."""

    def __init__(self, ls, path):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.look_at(path)

    def look_at(self, path):
        """The file to read from now on, as if it had never been read."""
        self.path = path
        self.mtime, self.next_check = None, 0.0     # the file as last read, and when to look again

    def reload(self):
        if not self.path:
            return
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            if self.ls.cfg:
                log.info("lockstep: %s is gone; no session", self.path)
            self.ls.cfg, self.mtime = None, None
            return
        if mtime == self.mtime:
            return
        self.mtime = mtime
        try:
            with open(self.path) as f:
                raw = json.load(f)
            seats = [str(s).strip().upper() for s in raw["seats"]]
            cfg = {"game": int(str(raw["game"]), 16), "seats": seats, "delay": int(raw.get("delay", LS_DELAY)),
                   "pad": int(raw.get("pad", 1)), "dmode": DELAY_MODES.index(raw.get("mode", "adaptive")),
                   "record": raw.get("record"), "replay": raw.get("replay"), "hashes": raw.get("hashes"),
                   "seed": int(str(raw["seed"]), 16) if raw.get("seed") is not None else None,
                   "pin": bool(raw.get("pin")),
                   "edge_sched": [(int(f), int(x) - 1, int(d)) for f, x, d in raw.get("edge_sched", ())]}
            if any(not 0 <= x < len(seats) or not LS_DELAY_MIN <= d <= EDGE_DELAY_MAX for _, x, d in cfg["edge_sched"]):
                raise ValueError("edge_sched: [frame, seat 1-%d, delay %d-%d], ..." % (len(seats), LS_DELAY_MIN,
                                                                                       EDGE_DELAY_MAX))
            if not 1 <= len(seats) <= LS_SEATS_MAX or len(set(seats)) != len(seats) or not 1 <= cfg["delay"] <= 60:
                raise ValueError("1-8 distinct seats and a delay of 1-60 frames")
            if cfg["pad"] not in LS_WIDTHS:
                raise ValueError("pad is the bytes per pad: %s" % " or ".join(map(str, LS_WIDTHS)))
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning("lockstep: %s: %s", self.path, e)
            self.ls.cfg = None
            return
        self.ls.cfg = cfg
        log.info("lockstep: session file %s: game %08X, seats %s, delay %d, %d-byte pads", self.path, cfg["game"],
                 " ".join(seats), cfg["delay"], cfg["pad"])

    def read_hold(self):
        """A file beside the session file, <session>.hold, holding a frame number: the host bundles nothing from it on
        (a bench freezes every console at one game frame for its screenshots); removing the file goes on."""
        hold = None
        try:
            with open(self.path + ".hold") as f:
                hold = int(f.read().split()[0])
        except (OSError, ValueError, IndexError, TypeError):
            pass
        if self.ls.relay and hold != self.ls.relay.hold and self.ls.leaving.stop is None:
            log.info("lockstep %08X: hold %s (now at frame %d)", self.ls.sid, hold, self.ls.relay.next)
            self.ls.relay.hold = hold
            self.ls.bundles.emit()

    def replay_seed(self, sid):
        """A bench session plays again with the recording's game seed, not one from its own session id: a game that
        seeds its RNG with it (Winter Heat's slRandom) is otherwise another game, whatever the bundles (rehearsal 3).
        The session file's "seed", else its replay file's "# seed"; None: the session's own."""
        if self.ls.rcfg or not self.ls.cfg:
            return None
        seed = self.ls.cfg.get("seed")
        if seed is None and self.ls.cfg.get("replay"):
            try:
                seed = ls_rec_seed(self.ls.cfg["replay"])
            except (OSError, ValueError):
                seed = None
        if seed is not None:
            log.info("lockstep %08X: the game seed is the recording's, %08X", sid, seed)
        return seed

    def open_recordings(self, sid, seats, width):
        """A session file's "replay": every seat's bundles from an lsrec file (notes/design.md, *Recorded inputs*), so
        a match plays again identically; "record": this session's bundles to one (both the host's); "hashes": our
        console's state hashes to a file ("%08X" in a name: the session), on every seat (#20: only the host's was)."""
        try:
            if self.ls.relay is not None and self.ls.cfg.get("replay"):
                n, w, rows = ls_rec_load(self.ls.cfg["replay"])
                if (n, w) != (seats, width):
                    raise ValueError("it has %d seats of %d bytes; the session %d of %d" % (n, w, seats, width))
                self.ls.relay.replay = rows
                log.info("lockstep %08X: every seat replays %s (%d bundles)", sid, self.ls.cfg["replay"], len(rows))
            if self.ls.relay is not None and self.ls.cfg.get("record"):
                path = self.ls.cfg["record"].replace("%08X", "%08X" % sid)
                self.ls.relay.record = LsRecorder(path, seats, width, seed=self.ls.game_seed)
                log.info("lockstep %08X: bundles recorded to %s", sid, path)
            if self.ls.cfg.get("hashes"):
                self.ls.feed.hash_log = open(self.ls.cfg["hashes"].replace("%08X", "%08X" % sid), "w", buffering=1)
        except (OSError, ValueError, IndexError) as e:
            log.warning("lockstep %08X: session file's record / replay: %s", sid, e)

    def try_start(self, now):
        cfg = self.ls.cfg
        if self.ls.sid is not None or not cfg or self.ls.my_seat() != 0 or now < self.ls.next_start:
            return
        L = self.L
        if not (L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == cfg["game"]) or L.save_due:
            return
        peers = {}
        plain = []
        for i, name in enumerate(cfg["seats"][1:], 1):
            p = self.peer(name)
            if p is None or p.where != W_SWITCHBOARD or p.game != cfg["game"]:
                return
            peers[i] = p.hid
            if not p.xflags & X_EDGE:
                plain.append(name)
        edge = L.sync == "edge" and not plain
        if L.sync == "edge" and plain:          # say why, once, at the start, as a room start does
            log.info("lockstep: --sync edge off (no --sync edge on %s): the host bundles", ", ".join(plain))
        self.ls._begin(struct.unpack(">I", os.urandom(4))[0] | 1, cfg["game"], len(cfg["seats"]), cfg["delay"], 0,
                       L.hid,
                       cfg["pad"], cfg["seats"], edge=edge)
        self.ls.recv = {h: i for i, h in peers.items()}
        if cfg["pin"]:                  # a bench's delay, never moved (as a room's game with its own)
            self.ls.host_delay.game_fixed = cfg["delay"]
            log.info("lockstep %08X: the session file pins the input delay at %d", self.ls.sid, cfg["delay"])
        self.ls.bundles.emit()

    def peer(self, name):
        for p in self.L.peers.values():
            if p.state == "linked" and p.sess and p.name.upper() == name:
                return p
        return None


class SessionStart:
    """How a room's game starts: its host waits for every console on the disc, picks who decides the pads and tells the
    others."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links

    def configure(self, cfg):
        """A room started a lockstep game: game, plays (helper id or None per seat), watchers, lshost, sid, pad,
        delay, t (when it came)."""
        if self.ls.sid is not None:
            self.ls.end("the room started again")
        self.ls.rcfg = cfg
        log.info("lockstep: room session %08X for %08X: %d seats (%d filled), %d watching, host %s", cfg["sid"],
                 cfg["game"], len(cfg["plays"]), sum(1 for h in cfg["plays"] if h), len(cfg["watchers"]),
                 cfg["lshost"].hex()[:8])

    def _includes_us(self):
        r = self.ls.rcfg
        return r is not None and (self.L.hid in r["plays"] or self.L.hid in r["watchers"])

    def offer(self, game):
        """(game, label) for WELCOME when a session for this disc includes us, else None."""
        if self.ls.rcfg:
            if not self._includes_us() or self.ls.rcfg["game"] != game:
                return None
            return game, "%d PLAYERS" % sum(1 for h in self.ls.rcfg["plays"] if h)
        if self.ls.my_seat() is None or self.ls.cfg["game"] != game:
            return None
        return game, "%d PLAYERS" % len(self.ls.cfg["seats"])

    def srcs_tail(self):
        """The LS_START tail after it: the watching consoles' helpers in source order (an edge session's)."""
        w = self.ls.srcs[self.ls.seats:] if self.ls.edge is not None and self.ls.edge.nsrc > self.ls.seats else []
        return bytes([len(w)]) + b"".join(w) if w else b""

    def on_start(self, p, body):
        if len(body) < 11 or not (self.ls.cfg or self.ls.rcfg):
            return
        sid, game, seats, delay, seat = struct.unpack(">IIBBB", body[:11])
        width = body[11] & 0x7F if len(body) > 11 else 1
        edge = len(body) > 11 and bool(body[11] & 0x80)
        srcs, nsrc = (), None
        if self.ls.rcfg:
            c, mine = self.ls.rcfg, self.ls.my_seat()
            # a watcher takes the source the host gave it: the watchers' order may still be settling here
            ok = seat == mine if mine is not None else \
                self.L.hid in c["watchers"] and len(c["plays"]) <= seat < SEAT_NONE
            if (p.hid != c["lshost"] or sid != c["sid"] or not self._includes_us() or seats != len(c["plays"]) or
                width != c["pad"] or not ok):
                if sid != self.ls.sid:
                    log.info("lockstep: START from %s does not match our room's start; ignored", p.label())
                return
            srcs = c["plays"] + list(c["watchers"])
            # the lockstep host's own list of the watching sources, the one every helper judges senders by
            k = body[18] if edge and len(body) > 18 else 0
            if k and len(body) >= 19 + 8 * k:
                srcs = c["plays"] + _hids(body, 19, k)[0]
                if self.L.hid not in srcs or srcs.index(self.L.hid) != seat:
                    return
                nsrc = len(srcs)
        elif p.name.upper() != self.ls.cfg["seats"][0] or seat != self.ls.my_seat() or \
                seats != len(self.ls.cfg["seats"]) or width != self.ls.cfg["pad"]:
            log.info("lockstep: START from %s does not match our session file; ignored", p.label())
            return
        if sid != self.ls.sid:
            if self.L.local["where"] != W_SWITCHBOARD or self.L.local["game"] != game:
                return              # not ready for it: the host repeats it
            if self.ls.sid is not None:
                self.ls.end("a new session", tell=False)
            hs = srcs.index(p.hid) if srcs and p.hid in srcs else 0
            self.ls._begin(sid, game, seats, delay, seat, p.hid, width, srcs or self.ls.cfg["seats"], edge=edge,
                           host_seat=hs, nsrc=nsrc)
            if len(body) >= 18:
                self.ls.shared_save.expect(*struct.unpack(">HI", body[12:18]))
        if self.ls.edge is None:
            self.ls.seat_pads.send()

    def send(self, now):
        """The host: START goes to every seat again until it has answered, and the shared save with it."""
        if now < self.ls.next_start:
            return
        self.ls.next_start = now + LS_START_S
        body = struct.pack(">IIBB", self.ls.sid, self.ls.game, self.ls.seats, self.ls.delay)
        for hid, seat in self.ls.recv.items():
            p = self.L.peers.get(hid)
            if hid not in self.ls.acked and p and p.sess:
                wb = self.ls.width | (0x80 if self.ls.edge is not None else 0)      # 0x80: --sync edge
                tail = self.ls.shared_save.start_tail() + self.srcs_tail()
                self.L._send(D_LS_START, body + bytes([seat, wb]) + tail, p)
                self.ls.shared_save.send(p)

    def try_start(self, now):
        """The room's lockstep host: start once every console it started is in that game's switchboard, or when the
        room's host says to go without the rest (an empty or missing seat plays as an idle pad)."""
        c, L = self.ls.rcfg, self.L
        if self.ls.sid is not None or c["lshost"] != L.hid or now < self.ls.next_start:
            return
        if now - c["t"] >= START_EXPIRE_S + ROOM_LOST_S:
            log.info("lockstep: room session %08X lapsed before it started", c["sid"])
            self.ls.rcfg = None
            return
        if not (L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == c["game"]) or L.save_due:
            return
        ready, waiting = {}, []
        srcs = c["plays"] + list(c["watchers"])
        for i, h in enumerate(srcs):
            if h is None or h == L.hid:
                continue
            p = L.peers.get(h)
            if p is not None and p.state == "linked" and p.sess and p.where == W_SWITCHBOARD and p.game == c["game"]:
                ready[h] = i
            else:
                waiting.append(h)
        held = L.versions.held(c["game"], [L.hid] + list(ready))
        if L.hid in held:
            return
        for h in held:
            waiting.append(h)
            del ready[h]
        if waiting and not c.get("go"):
            return
        if waiting:
            log.info("lockstep: room session %08X starts without %s (not on the disc)", c["sid"],
                     ", ".join(L.rooms.name_of(h) for h in waiting))
        r = L.rooms.room()
        fixed = game_fixed_delay(r.title if r is not None and r.game == c["game"] else "", c["game"])
        # Per player, or --sync edge when every console's helper runs it: only when every seat is there (an empty
        # seat never decides a pad); else the host bundles, as ever
        per = c.get("dmode") == DM_EDGE
        plain = [] if per else [L.rooms.name_of(h) for h in ready if not L.peers[h].xflags & X_EDGE]
        edge = (per or L.sync == "edge") and not waiting and all(h is not None for h in c["plays"]) and not plain
        if (per or L.sync == "edge") and not edge:    # say why
            why = []
            if waiting:
                why.append("not on the disc: " + ", ".join(L.rooms.name_of(h) for h in waiting))
            empty = [str(i + 1) for i, h in enumerate(c["plays"]) if h is None]
            if empty:
                why.append("empty seat " + ", ".join(empty))
            if plain:
                why.append("no --sync edge on " + ", ".join(plain))
            log.info("lockstep: room session %08X %s off (%s): the host bundles", c["sid"],
                     "Per player" if per else "--sync edge", "; ".join(why))
        self.ls._begin(c["sid"], c["game"], len(c["plays"]), c["delay"], self.ls.my_src(), L.hid, c["pad"], srcs,
                       edge=edge, host_seat=self.ls.my_src(), nsrc=len(srcs) if edge else None)
        self.ls.recv = ready
        if fixed is not None:
            self.ls.host_delay.game_fixed = fixed
            log.info("lockstep %08X: this game plays at input delay %d from its first frame, whatever the room's "
                     "mode", self.ls.sid, fixed)
        self.ls.per_player.start(c["delay"])
        for i, h in enumerate(srcs):
            if h is None or (h != L.hid and h not in ready):
                self.ls.relay.dead.add(i)
                if i < len(c["plays"]):
                    self.ls.relay.absent.add(i)
        self.ls.bundles.emit()


class SaturnBoot:
    """Our own Saturn from the START it is given to its game's first run: its GO, its signs of life, and its disc loaded
    once more when nothing comes."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.pending = None             # START body for our Saturn's next POLL
        self.start_body = None          # as first made: given again after the boot retry (reattach)
        self.go_t = None
        self.retry = None               # when its disc was loaded again (LS_BOOT_RETRY_S)
        self.alive_t = None             # the session's start, its GO or its reload (bytes from it: feed.last_rx)
        self.reload_sent = False        # a Satiator's switchboard was sent its LOAD (once)

    def go(self, game):
        if not self.pending or game != self.ls.game:
            return False
        self.pending, self.ls.active = None, True
        self.go_t = self.alive_t = self.L.clock()
        self.ls.session_log.mark = (self.go_t, 0, 0, 0)
        L = self.L
        if self.ls.rcfg and L.partner.want == game:
            L.partner.used_up()
        log.info("lockstep %08X: our Saturn said GO", self.ls.sid)
        self.L.set_local(where=W_PLAYING, partner=self.ls.host_hid if not self.ls.host else self.L.hid)
        return True

    def alive_at(self):
        """When our Saturn last showed life in this session: the session's start, its GO, a reload, any byte from it."""
        return max(self.alive_t, self.ls.feed.last_rx) if self.ls.feed is not None else self.alive_t

    def not_taken(self, now):
        """Why we stop waiting for our Saturn to take the START, or None. After the boot retry it reloads or is reset and
        calls back: the host's no-show rule. Else its save's transfer (#20) isn't counted, within a bound."""
        if not self.pending:
            return None
        since, limit = (max(self.ls.t0, self.L.save_t), LS_PENDING_S) if self.retry is None else \
            (self.retry, LS_NO_SHOW_S)
        if now - since >= limit:
            return "our Saturn did not take the START in %.0f s" % limit
        if self.retry is None and now - self.ls.t0 >= LS_SAVE_START_S:
            return "our Saturn did not take the START in %.0f s of save transfers" % LS_SAVE_START_S
        return None

    def check(self, now):
        """Our Saturn's game has sent no run and our Saturn no byte for LS_BOOT_RETRY_S since its GO: load its disc
        again, once."""
        if not self.ls.active or self.ls.feed.run >= 0 or self.retry is not None or \
                now - self.alive_at() < LS_BOOT_RETRY_S:
            return
        self.retry = now
        how = self.L.retry_boot(self.ls.game)
        if how == "load_core":          # a Satiator's LOAD waits for its call back, which is life when it comes
            self.alive_t = now
        log.info("lockstep %08X: our Saturn's game sent no run and our Saturn nothing in %.0f s; %s", self.ls.sid,
                 LS_BOOT_RETRY_S, "its disc loads again (%s)" % how if how else "nothing here can load its disc again")

    def saturn_spoke(self):
        """A frame from our Saturn on the helper call (its menu or switchboard calling back) is life."""
        if self.ls.sid is not None and self.alive_t is not None:
            self.alive_t = max(self.alive_t, self.L.clock())

    def reattach(self):
        """Our Saturn is back on the call (HELLO, or its call ended) after the boot retry, its game never having run:
        a seat's session waits for it with START again. False otherwise (the caller ends the session as before)."""
        if self.ls.sid is None or self.ls.host or self.retry is None or self.ls.feed.run >= 0 or \
                self.ls.seat_pads.solo or self.ls.leaving.stop is not None:
            return False
        if self.ls.active:
            log.info("lockstep %08X: our Saturn is back before its game ran: START again on its next POLL", self.ls.sid)
        self.pending, self.ls.active, self.ls.t0 = self.start_body, False, self.L.clock()
        return True

    def reloading(self):
        """The game our Saturn must boot again after the boot retry (a LOAD for a Satiator), else 0."""
        return self.ls.game if self.ls.sid is not None and self.retry is not None and self.pending else 0


class RemotePad:
    """--debug-remote: buttons our test rigs hold on our Saturn's own pad, so every console plays them."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.held = None                # --debug-remote: dict(bits, first, last, what, done) ORed into our pad's runs

    def hold(self, pad, fields, what):
        """--debug-remote in a game: `pad` (smpcpad.h bits) ORed into our Saturn's own pad for its next `fields` runs
        before the pad leaves this helper, so every console plays it; A+B+C+Start is our player's leave, as the hook's
        LEAD bit. The ctl answer."""
        f = self.ls.feed
        if not getattr(self.L, "debug_remote", False):
            return "error: the remote pad in a game needs --debug-remote"
        if f is None or not self.ls.active or self.ls.sid is None or self.ls.leaving.stop is not None or \
                self.ls.leaving.left:
            return "error: no lockstep game running for our Saturn"
        if self.ls.width == LS_TRANSPORT:
            return "error: this game's slot is its own protocol, not a pad"
        if self.ls.seat is None:
            return "error: our Saturn plays no seat (a watcher)"
        bits = pad & 0xFF if self.ls.width == 1 else (pad & 0xFF) << 8 | pad >> 8 & 0xFF     # R L D U St A C B first
        if self.ls.width == 4:
            bits <<= 16                 # the button word, then the stick (none)
        first = f.run + 1
        if fields <= 0:
            self.held = None
            return "ok %s: nothing held" % what
        self.held = dict(bits=bits, first=first, last=first + fields - 1, what=what, done=[])
        log.info("lockstep %08X: ctl %s: our seat %d's pad ORs %0*X on runs %d-%d", self.ls.sid, what, self.ls.seat + 1,
                 2 * self.ls.width, bits, first, first + fields - 1)
        return "ok %s: our seat %d, runs %d-%d" % (what, self.ls.seat + 1, first, first + fields - 1)

    def add_to(self, new):
        c, f, now = self.held, self.ls.feed, self.L.clock()
        leave = LS_LEAVE_PAD[self.ls.width]
        sync = LS_SYNC[self.ls.width]
        out = []
        for fr, pad in new:
            r = fr - f.delay
            if c["first"] <= r <= c["last"] and pad != sync:
                if c["bits"] & leave == leave:
                    if not f.leaving:
                        f.leaving, f.leave_t = True, now
                        log.info("lockstep: our player pressed A+B+C+Start at run %d: leaving the game (ctl)", r)
                    pad = 0
                else:
                    pad |= c["bits"]
                c["done"].append(r)
            out.append((fr, pad))
        if c["bits"] & leave == leave and f.leaving:
            f.leave_down = f.run < c["last"]
        if f.run >= c["last"]:
            d = c["done"]
            log.info("lockstep %08X: ctl %s: done, on runs %s", self.ls.sid, c["what"],
                     "%d-%d (%d)" % (d[0], d[-1], len(d)) if d else "none")
            self.held = None
        return out


class HostBundles:
    """The host's side of the pads: every seat's come in, each frame's bundle goes out to every console."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.due = False                # a packet of this pass may have completed frames (emit_later)
        self.have = {}                  # helper id -> bundles it holds below this frame (host)
        self.runs = {}                  # source -> its Saturn's latest run, from its LS_IN (host)
        self.pace = None                # host: the frames it may bundle now (LS_BUNDLE_FPS)

    def emit_later(self):
        """What this packet completed goes out once all that waited has been read: tick(), later in the pass, or before
        anything that changes what the next frame is."""
        self.ls.relay.complete()
        self.due = True

    def flush(self):
        if self.due:
            self.due = False
            self.emit()
            self.ls.pump()

    def emit(self):
        r = self.ls.relay
        self.ls.feed.use_said = self.L.active_player and self.ls.edge is None
        r.loc_cool_n = int(LS_LOCAL_COOL_S * self.ls.host_delay.step_rate())
        r.loc_want = self.ls.own_turn.want() if self.ls.own_turn.turns else None
        r.loc_w = ls_local_window(self.ls.host_delay.step_rate())
        if r.loc is not None:
            self.ls.loc_void = max(self.ls.loc_void,
                                   r.loc["lim"] + int(LS_LOCAL_SETTLE_S * self.ls.host_delay.step_rate()))
        shift = r.shift
        now = self.L.clock()
        if self.pace is None:
            self.pace = Bucket(LS_BUNDLE_FPS, LS_BUNDLE_BURST, now)
        frames = r.emit(self.pace.fill(now))
        self.pace.left -= len(frames)
        self.ls.own_turn.tell()
        if r.breaks and r.shift != shift:
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (at a break)", self.ls.sid,
                     r.delay + shift,
                     r.delay + r.shift, r.changed)
        if not frames:
            return
        if self.ls.t_first is None:
            self.ls.t_first = self.L.clock()
        for fr in frames:
            self.ls.feed.add(fr, self.ls.relay.bundles[fr], self.ls.relay.pframes.get(fr),
                             self.ls.relay.lead_of(fr, self.ls.src))
        first = frames[0] - LS_REDUNDANT + 1    # all of this pass's, after what its first alone would repeat
        for hid in self.ls.recv:
            low = max(self.have.get(hid, 0), first)
            for f in range(low, self.ls.relay.next, self._most()) or (self.ls.relay.next,):
                self.send(hid, f)
        self.ls.pump()

    def _most(self):
        """The rows a D_LS_BUNDLE holds: 32, or what fits EDGE_BODY with each one's lead."""
        return min(32, (EDGE_BODY - 14) // (self.ls.relay.seats * self.ls.relay.width + 2))

    def send(self, hid, first):
        """Bundles from first on (as many as _most), or the newest one as a keepalive."""
        p = self.L.peers.get(hid)
        r = self.ls.relay
        src = self.ls.recv.get(hid)
        first = min(max(first, next(iter(r.bundles), 0)), r.next - 1)
        if p is None or not p.sess or first < 0 or src in r.dead:
            return
        end = min(r.next, first + self._most())
        rows = [r.bundles[f] for f in range(first, end)]
        leads = [r.lead_of(f, src) for f in range(first, first + len(rows))]
        # after the rows: the next pad frame, which runs behind the bundles once the host has added delay; then the
        # seat's lead on each row, ms (FFFF: not known). A reader takes the last of fewer than 32 rows for our newest
        pnext = r.pnext if len(rows) == 32 else max(0, r.pnext - (r.next - end))
        self.L._send(D_LS_BUNDLE, struct.pack(">IIBB", self.ls.sid, first, len(rows), r.seats) + b"".join(rows) +
                     struct.pack(">I", pnext) + b"".join(struct.pack(">H", 0xFFFF if x is None else min(
                         int(x * 1000), 0xFFFE)) for x in leads), p)

    def on_pads(self, p, body):
        if not self.ls.host or len(body) < 18:
            return
        sid, seat, have, first, n = struct.unpack(">IBIIB", body[:14])
        if sid != self.ls.sid or self.ls.recv.get(p.hid) != seat:
            return
        self.ls.acked.add(p.hid)
        self.have[p.hid] = max(self.have.get(p.hid, 0), have)
        self.ls.live_seats.in_t[seat] = self.L.clock()
        edge = self.ls.edge is not None    # edge: no relay; a seat's D_LS_IN brings its run (the stop) and its counts
        if not edge:
            # every console's pads come in: a watcher's are played once a port takes it
            self.ls.relay.heard_from(seat)
        w = self.ls.width
        if len(body) < 14 + n * w + 7:
            return
        if not edge:
            self.ls.relay.put_in(seat, first, n, body[14:14 + n * w])
        off = 14 + n * w
        stalls, drops, rx_bad, nh = struct.unpack(">HHHB", body[off:off + 7])
        self.ls.session_log.stats[seat] = {"stalls": stalls, "drops": drops, "rx_bad": rx_bad}
        off += 7
        for i in range(nh):
            if off + 5 > len(body):
                break
            fr, h = struct.unpack(">IB", body[off:off + 5])
            if not edge:
                self.ls.relay.put_hash(seat, fr, h)
            off += 5
        if off + 2 <= len(body):        # after the hashes: its hook's queue (A6: 32) and the delay it asks for
            fl, need = body[off], body[off + 1]
            link = dict(queue=LS_QUEUE2 if fl & 1 else LS_QUEUE, need=need, waits=None, wait_run=0, held=None,
                        held_from=0)
            if fl & 2 and off + 12 <= len(body):    # then its waits, the last one's run and its hook's LEAD
                waits, wait_run, held, held_from = struct.unpack(">BIBI", body[off + 2:off + 12])
                link.update(waits=waits, wait_run=wait_run, held=None if held == 0xFF else held, held_from=held_from)
            if fl & 4 and off + 16 <= len(body):    # then its Saturn's latest run
                run = struct.unpack(">I", body[off + 12:off + 16])[0]
                self.runs[seat] = -1 if run == 0xFFFFFFFF else run
                if not edge and run != 0xFFFFFFFF and seat in self.ls.relay.dead:
                    # given up on, and back: it would wait for good. Its hook runs
                    self.ls.leaving.send_home(seat, self.L.clock())
            if fl & 8 and off + 18 <= len(body):    # then how long ago its Saturn last showed life, 0.1 s
                quiet = struct.unpack(">H", body[off + 16:off + 18])[0]
                self.ls.relay.seen_alive(seat, self.L.clock() - quiet / 10.0)
            if fl & 16 and off + 20 <= len(body):   # then its ask as a time, ms (FFFF: it has not waited)
                ask = struct.unpack(">H", body[off + 18:off + 20])[0]
                link["ask"] = None if ask == 0xFFFF else ask / 1000.0
            self.ls.host_delay.links_of[seat] = link
        if not edge:
            self.emit_later()


class SeatPads:
    """A seat's side of the pads: ours go to the host, its bundles come back; without the host our Saturn plays on
    alone."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.solo = False               # the host is gone: our Saturn is fed its own pad alone
        self.solo_heard = False         # and the host's bundles came after: logged once
        self.host_pnext = None          # the host's next pad frame, when it says (a seat)
        self.inputs = collections.OrderedDict()     # frame -> our pad, until the host's bundles cover it
        self.host_next = 0
        self.late_sent = {}             # a seat: pad frame the host is past -> times its button went up all the same

    def send(self):
        p = self.L.peers.get(self.ls.host_hid)
        if p is None or not p.sess or self.ls.shared_save.waiting:
            return
        done = self.host_next if self.host_pnext is None else self.host_pnext
        # a console that trails another's local stretch has its pad frames passed by: a START in one that never went
        # up in time still goes up (twice: no bundle acknowledges it), for LsRelay.put to keep
        start = 0 if self.ls.width == LS_TRANSPORT else LS_START_BIT << 8 * (self.ls.width - 1)
        sync = LS_SYNC.get(self.ls.width)
        keep = next((fr for fr, pad in itertools.takewhile(lambda x: x[0] < done, self.inputs.items())
                     if pad & start and pad != sync and self.late_sent.get(fr, 0) < 2), done)
        if self.ls.feed.turns:
            keep = min(keep, done - 1)  # a stretch may have passed that one by: is a button in the next one held?
        for fr in list(itertools.takewhile(lambda fr: fr < keep, self.inputs)):
            del self.inputs[fr]
            self.late_sent.pop(fr, None)
        frames = list(itertools.islice(self.inputs.items(), 64))
        for fr, pad in frames:
            if pad & start and pad != sync:
                self.late_sent[fr] = self.late_sent.get(fr, 0) + 1 if fr < done else 2
        first = frames[0][0] if frames else self.host_next
        f = self.ls.feed
        hashes = f.hashes[-4:] if self.ls.edge is None else []     # edge: they go with D_LS_EDGE (state_checks.tail)
        if self.ls.edge is None:
            f.hashes = hashes
        body = struct.pack(">IBIIB", self.ls.sid, self.ls.src, f.have, first,
                           len(frames)) + ls_row([x[1] for x in frames], self.ls.width)
        body += struct.pack(">HHHB", f.aux["stalls"] & 0xFFFF, f.aux["drops"] & 0xFFFF, f.aux["rx_bad"] & 0xFFFF,
                            len(hashes)) + b"".join(struct.pack(">IB", fr, h) for fr, h in hashes)
        lk = f.link()
        # else a stop would take its last word for "never ran"
        ran = self.ls.edge is None or self.ls.leaving.stop is not None
        body += bytes([int(f.v2) | (30 if ran else 26), min(f.trips.need, 255)]) + struct.pack(
            ">BIBIIHH", lk["waits"] & 0xFF, lk["wait_run"], 0xFF if lk["held"] is None else lk["held"], lk["held_from"],
            f.run & 0xFFFFFFFF, min(int((self.L.clock() - self.ls.boot.alive_at()) * 10), 0xFFFE),
            0xFFFF if f.trips.ask is None else min(int(round(f.trips.ask * 1000)), 0xFFFE))
        self.L._send(D_LS_IN, body, p)
        self.ls.next_send = self.L.clock() + LS_RESEND_S

    def on_bundle(self, p, body):
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 10:
            return
        if self.solo:                   # our Saturn plays its own rows now: a host back must not mix its rows in
            if not self.solo_heard:
                self.solo_heard = True
                log.info("lockstep %08X: the host's bundles came back after we went solo; ignored", self.ls.sid)
            return
        sid, first, n, seats = struct.unpack(">IIBB", body[:10])
        row = seats * self.ls.width
        if sid != self.ls.sid or seats != self.ls.seats or len(body) < 10 + n * row:
            return
        # the trailer is the pad frame after the host's newest bundle; with fewer than 32 rows that is our last row, so
        # each row plays that less the rows after it (a row before a change made within this packet is out by the
        # change: each frame keeps its first copy's, and that is mostly the one sent as it was bundled)
        pnext = struct.unpack(">I", body[10 + n * row:14 + n * row])[0] if len(body) >= 14 + n * row else None
        shift = first + n - pnext if pnext is not None and n < 32 else None
        off = 14 + n * row             # then our lead on each row (an older host: none)
        leads = struct.unpack(">%dH" % n, body[off:off + 2 * n]) if len(body) >= off + 2 * n else (0xFFFF,) * n
        for i in range(n):
            self.ls.feed.add(first + i, body[10 + i * row:10 + (i + 1) * row],
                             None if shift is None else first + i - shift,
                             None if leads[i] == 0xFFFF else leads[i] / 1000.0)
        self.host_next = max(self.host_next, first + n)
        self.ls.session_log.unfed_t = None
        if pnext is not None:
            self.host_pnext = max(self.host_pnext or 0, pnext)
        self.ls.pump()

    def fill_alone(self):
        f = self.ls.feed
        if self.ls.seat is None:
            while f.have <= f.run + self.ls.delay:
                f.add(f.have, bytes(self.ls.seats * self.ls.width))
            return
        while True:
            fr = f.have
            if fr >= self.ls.delay and fr not in self.inputs:
                break
            pads = [0] * self.ls.seats
            pads[self.ls.seat] = self.inputs.get(fr, 0) if fr >= self.ls.delay else 0
            f.add(fr, ls_row(pads, self.ls.width))
            self.inputs.pop(fr, None)

    def go_solo(self, why):
        log.info("lockstep %08X: %s; our Saturn plays on with its own pad alone", self.ls.sid, why)
        self.solo = True
        self.fill_alone()
        self.ls.pump()


class Lockstep:
    """A game that all consoles play in step, frame for frame: one helper is its host, gathers every seat's pads and
    sends each frame's to all (or, Per player, every helper sends its own to every other). A room starts it, or a test's
    session file. This class holds the session itself and gives each part its turn (tick)."""

    def __init__(self, links, path=None):
        self.L = links  # type: Links
        self.cfg = None  # type: dict  # a session file's, as SessionFile read it
        self.rcfg = None  # type: dict  # a room's start: it replaces the session file while it stands
        self.last_tick = None           # when tick last ran (LS_HELD_UP_S)
        self.deliver = lambda data: False
        self.leaving = Leaving(self)
        self.host_delay = HostDelay(self)
        self.per_player = PerPlayer(self)
        self.own_turn = OwnTurn(self)
        self.state_checks = StateChecks(self)
        self.live_seats = LiveSeats(self)
        self.session_log = SessionLog(self)
        self.shared_save = SharedSave(self)
        self.session_file = SessionFile(self, path)
        self.session_start = SessionStart(self)
        self.boot = SaturnBoot(self)
        self.remote_pad = RemotePad(self)
        self.bundles = HostBundles(self)
        self.seat_pads = SeatPads(self)
        self.per_session = (self.shared_save, self.boot, self.remote_pad, self.bundles, self.seat_pads, self.leaving,
                            self.host_delay, self.per_player, self.own_turn, self.state_checks, self.live_seats,
                            self.session_log)
        self._reset()
        self.session_file.reload()

    def _reset(self):
        for part in self.per_session:
            part.reset()
        self.sid = None
        self.edge = None  # type: EdgeSession  # --sync edge: this session's (None: the host bundles, as ever)
        self.host = False
        self.src = None                 # our Saturn's source: its pad goes in whichever port plays it
        self.srcs = []                  # source -> helper id (a room's start) or name (a session file)
        self.ports = []                 # port -> source now, as the host last said (None: an idle pad)
        self.seats = self.delay = 0
        self.width = 1
        self.game = 0
        self.relay = None  # type: LsRelay  # the host's
        self.feed = None  # type: LsFeed
        self.active = False             # our Saturn said GO: its bytes are game frames
        self.host_hid = None
        self.recv = {}                  # helper id -> its seat, or None for a watcher (host)
        self.acked = set()
        self.edge_v2 = False            # a Per player session: EDGE_V2 on every helper
        self.t_first = None             # when bundle 0 went out (host)
        self.next_send = self.next_start = 0.0
        self.t0 = 0.0
        self.room = False               # a room's start: a console on its disc goes back to the room if it never plays
        self.probe = None               # --lag-probe's LagProbe for the session
        self.loc_void = 0               # host: a wait at a run under this one was a stretch's, and asks for nothing
        self.in_rate = {}               # helper id -> the datagrams of pads and turns it may send now (LS_IN_S)

    def my_seat(self):
        if self.rcfg:
            return self.rcfg["plays"].index(self.L.hid) if self.L.hid in self.rcfg["plays"] else None
        name = self.L.local["name"].upper()
        return self.cfg["seats"].index(name) if self.cfg and name in self.cfg["seats"] else None

    def my_src(self):
        if self.rcfg:
            srcs = self.rcfg["plays"] + list(self.rcfg["watchers"])
            return srcs.index(self.L.hid) if self.L.hid in srcs else None
        return self.my_seat()

    @property
    def seat(self):
        """Our Saturn's port now, or None while it plays none."""
        ports = self.relay.ports if self.relay else self.ports
        return ports.index(self.src) if self.src is not None and self.src in ports else None

    def port_of(self, hid):
        ports = self.relay.ports if self.relay else self.ports
        s = self.srcs.index(hid) if hid is not None and hid in self.srcs else None
        return ports.index(s) if s is not None and s in ports else None

    def _src_name(self, s):
        h = self.srcs[s] if s is not None and s < len(self.srcs) else None
        if isinstance(h, bytes):
            return self.L.rooms.name_of(h)
        return h or ("P%d" % (s + 1) if s is not None and s < self.seats else "a watcher")

    def _begin(self, sid, game, seats, delay, src, host_hid, width=1, srcs=(), edge=False, host_seat=0, nsrc=None):
        self._reset()
        self.leaving.leaver = None
        self.sid, self.game, self.seats, self.delay, self.src, self.width = sid, game, seats, delay, src, width
        self.srcs, self.ports = list(srcs), list(range(seats))
        self.host = host_hid == self.L.hid
        self.host_hid = host_hid
        self.room = self.rcfg is not None and self.rcfg["sid"] == sid
        if self.host and self.L.my_save is not None and self.L.my_save_game == game:
            self.shared_save.data, self.shared_save.packed = self.L.my_save, self.L.my_packed
        self.feed = LsFeed(src, seats, delay, self.L.clock, width)
        self.feed.use_said = self.host and self.L.active_player and not edge
        if self.L.lag_probe:
            self.probe = LagProbe(self.L.lag_probe, width)
        self.relay = LsRelay(seats, delay, self.L.clock, width, len(self.srcs)) if self.host else None
        self.host_delay.host_pace = RunPace() if self.host and not edge else None
        if edge:
            now = self.L.clock()
            self.edge_v2 = self.room and self.rcfg.get("dmode") == DM_EDGE
            v2 = EDGE_V2 if self.edge_v2 else None
            self.edge = EdgeSession(src, seats, delay, host=self.host, host_seat=host_seat, width=width, now=now,
                                    nsrc=nsrc, stick=game_stick(game))
            self.per_player.path_delay = EdgeDelay(width=width, window=v2["edge_window"] if v2 else EDGE_WINDOW_S,
                                             bps=self.L.line.bps)
            if self.edge_v2:
                t, b = getattr(self.L, "edge_own", None) or (-1e9, None)
                self.per_player.own = EdgeOwn(b if now - t <= EDGE_PATH_KEEP_S else None)
            if self.host:
                self.relay.at = 0
                self.per_player.seat_delays = EdgeSeats(self.edge.nsrc, now, v2=v2)
                self.per_player.via = EdgeVia()
                for f, x, d in (self.cfg or {}).get("edge_sched", ()) if not self.rcfg else ():
                    log.info("lockstep %08X: --sync edge: seat %d at delay %d from frame %d (the session file)", sid,
                             x + 1, d, self.edge.schedule(f, x, d))
            log.info("lockstep %08X: --sync edge: every helper decides its own seat's pads; no host bundles", sid)
        self.game_seed = self.session_file.replay_seed(sid) or ls_session_seed(sid)
        if not self.rcfg and self.cfg:
            self.session_file.open_recordings(sid, seats, width)
        nm = ("%d PLAYERS" % seats).encode()
        # after the name: the session seed, the same on every seat (a switchboard that predates it ignores it)
        self.boot.pending = struct.pack(">BIBI", 0, game, LS_MASTER, ls_start_seed(seats, width)) + nm + \
            bytes(12 - len(nm)) + struct.pack(">I", self.game_seed)
        self.boot.start_body = self.boot.pending
        self.t0 = self.boot.alive_t = self.L.clock()
        house = self.L.household.paths()
        log.info("lockstep %08X: %s of %d, delay %d, game %08X, %d-byte pads; %s; START waits for our Saturn's "
                 "POLL%s", sid, "seat %d" % (src + 1) if src < seats else "watching", seats, delay, game, width,
                 "we are the host" if self.host else "host %s" % host_hid.hex()[:8], "; " + house if house else "")

    def end(self, why, tell=True, over=True):
        self.bundles.flush()
        if self.sid is None:            # over already, or by a send of those that found the line dead
            return
        sid, stop = self.sid, self.leaving.stop
        log.info("lockstep %08X ended (%s): %s", self.sid, why, self.session_log.summary())
        if self.probe and self.feed and self.feed.probe and not self.probe.reported:
            log.info("lag probe summary %s", json.dumps(self.probe.summary(self.seat), sort_keys=True))
        if self.relay and self.relay.record:
            self.relay.record.close()
        if self.feed and self.feed.keepalive:
            log.info("lockstep %08X: our Saturn's longest silence %.2f s", self.sid, self.feed.max_quiet)
        if self.room and self.boot.pending and not self.active and over:
            self.L.start_cancelled(self.game, why)      # never GO: no game to leave, its switchboard is told
        elif stop is not None:
            self.leaving.leave_for(stop)
        elif self.active and over:
            self.L.on_game_over(self.game, why)
        if self.rcfg and self.rcfg["sid"] == self.sid:
            self.rcfg = None
        if tell:
            body = struct.pack(">IB", self.sid, 0) if stop is None or stop.get("own") else \
                struct.pack(">IBI", self.sid, LS_END_SWITCH, stop["game"])
            if len(body) == 5:
                body += self._last_words()
            for hid in ([self.host_hid] if not self.host else list(self.recv)):
                p = self.L.peers.get(hid)
                if p and p.sess:
                    for _ in range(3):
                        self.L._send(D_LS_END, body, p)
        self._reset()
        self.L.rooms.our_start.on_session_end(sid, why, stop.get("news") if stop else None)
        if stop is not None and stop.get("done"):       # what waited for the stop, however the game ended
            stop["done"]()

    def _last_words(self):
        """A leaving seat's tail to its LS_END, or b"": its last frame, then the pads some helper lacks (first,
        count)."""
        e = self.edge
        if e is None or self.host or e.seat >= e.nsrc or e.watching(e.seat) or e.gone(e.seat):
            return b""
        last, first, pads = e.last_words()
        return b"" if None in pads else struct.pack(">iIB", last, first, len(pads)) + _edge_pads(pads, self.width)

    def _p1_name(self):
        ports = self.relay.ports if self.relay else self.ports
        s = ports[0] if ports else None
        return self._src_name(s) if s is not None and s < len(self.srcs) and self.srcs[s] else ""

    def title_prompt(self):
        """What our player waits for at a game's title, or None: P1's START (TITLE_START games, before P1 pressed
        it)."""
        f = self.feed
        if self.sid is None or not self.active or f is None or f.p1_start is not None:
            return None
        title = (self.L.view.title_for(self.game) or "").upper()
        if not any(k in title for k in TITLE_START):
            return None
        name = self._p1_name()
        if not name:
            return None
        if self.seat == 0:
            return "Press START on your Saturn to begin"
        return "Waiting for %s to press START" % name

    def _players(self):
        """Host: the sources whose pads a port plays now, still in the game."""
        r, e = self.relay, self.edge
        return r._played() if e is None else [s for s in e.ports_at() if s is not None and s not in r.dead and
                                              not e.gone(s)]

    def seat_gone(self, seat):
        """Whether a seat of our session has been given up on (it plays as an idle pad): the host's own count, else its
        last report."""
        r = self.relay
        if r is None:
            rows = self.session_log.health["rows"] if self.session_log.health else []
            return seat < len(rows) and rows[seat]["gone"]
        s = r.ports[seat] if seat < len(r.ports) else None
        return s is not None and s in r.dead and seat not in r.absent

    # -- our Saturn --

    def from_saturn(self, data):
        f = self.feed
        if not f:
            self.leaving.leaver_in(data)
            return
        new = f.feed(data)
        self.session_log.stuck_said(f)
        if self.remote_pad.held is not None:
            new = self.remote_pad.add_to(new)
        if self.probe:
            new = self._probe(new)
        self.session_log.stats[self.src] = dict(f.aux)
        self.leaving.on_release()
        if self.feed is None:
            return
        if self.edge is not None:
            if new and self.per_player.own is not None:
                for _ in new:
                    self.per_player.own.ran(self.L.clock())
                self.per_player.floor(self.L.clock())
            for frame, pad in new:
                self.edge.own(frame - self.delay, pad)
            self.state_checks.own()
            return                      # tick(), later in this pass of the main loop, sends, releases and pumps
        elif self.host:
            for frame, pad in new:
                self.host_delay.host_pace.ran(self.L.clock())
                self.relay.put(self.src, frame, pad)
            if f.turn is not None:
                self.own_turn.turns[self.src] = f.turn
            self.own_turn.own()
            self.state_checks.own()
            self.bundles.emit_later()
            return                      # bundles.flush pumps
        else:
            for frame, pad in new:
                self.seat_pads.inputs[frame] = pad
            if self.seat_pads.solo:
                self.seat_pads.fill_alone()
            elif new:
                self.seat_pads.send()
            if not self.seat_pads.solo and (self.own_turn.need is not None or f.turn != self.own_turn.sent or
                                            f.ended != self.own_turn.ended_sent):
                self.own_turn.send_report()
        self.pump()

    def _probe(self, new):
        """--lag-probe: the scenario's presses for our seat go in our pads (pad frame = run + delay), as if our Saturn
        had read them; our console's reactions are taken, and the summary logged once the scenario is done."""
        f, p, seat = self.feed, self.probe, self.seat
        sync = LS_SYNC[self.width]
        if seat is not None:
            new = [(fr, pad if pad == sync else pad | p.bits(fr - f.delay, seat)) for fr, pad in new]
        if not f.probe and f.run >= p.presses[0][0] and not p.reported:
            p.reported = True
            log.info("lag probe: our Saturn's hook sends no probe (not a PROBE=1 build): reactions unknown")
        if f.probe and p.update(f, seat, self.L.clock()) and not p.reported:
            p.reported = True
            log.info("%s", p.text(seat))
            log.info("lag probe summary %s", json.dumps(p.summary(seat), sort_keys=True))
        return new

    def pump(self):
        f = self.feed
        if not f:
            return
        for frames, hexd in f.digests:
            log.info("lockstep %08X: bundles 0-%d digest %s", self.sid, frames - 1, hexd)
        f.digests = []
        if self.active:
            f.place = self.seat         # a live swap moves the ports
            f.left = sum(1 << i for i in range(min(self.seats, 8)) if self.seat_gone(i))
            data = f.out()
            if data:
                self.deliver(data)

    # -- host --

    # -- a seat --

    def _peer_of(self, s):
        """The helper of source s, or None."""
        h = self.srcs[s] if s < len(self.srcs) else None
        return self.session_file.peer(h) if isinstance(h, str) else self.L.peers.get(h)

    def on_datagram(self, dtype, p, body):
        if dtype in (D_LS_IN, D_LS_ACT, D_LS_EDGE) and self.sid is not None:
            now = self.L.clock()
            if not self.in_rate.setdefault(p.hid, Bucket(LS_IN_S, LS_IN_S, now)).take(now):
                return
        if dtype == D_LS_START:
            self.session_start.on_start(p, body)
        elif dtype == D_LS_IN:
            self.bundles.on_pads(p, body)
        elif dtype == D_LS_BUNDLE:
            self.seat_pads.on_bundle(p, body)
        elif dtype == D_LS_HEALTH:
            self.session_log.on_health(p, body)
        elif dtype == D_LS_MAP:
            self.live_seats.on_map(p, body)
        elif dtype == D_LS_SEAT:
            self.live_seats.on_seat(p, body)
        elif dtype == D_LS_SAVE:
            self.shared_save.on_save(p, body)
        elif dtype == D_LS_EDGE:
            self.per_player.on_pads(p, body)
        elif dtype == D_LS_LOCAL:
            self.own_turn.on_local(p, body)
        elif dtype == D_LS_ACT:
            self.own_turn.on_report(p, body)
        elif dtype == D_LS_STOP and len(body) >= 12 and not self.host and p.hid == self.host_hid:
            sid, frame, game = struct.unpack(">III", body[:12])
            if sid == self.sid and self.leaving.stop is None:
                self.leaving.stop = dict(frame=frame, game=game, t=self.L.clock())
                if self.edge is not None:   # no frame at or past it is released here either
                    self.edge.hold(frame)
                log.info("lockstep %08X: the host stops every console at frame %d (next game %08X); our Saturn is at "
                         "run %d", sid, frame, game, self.feed.run if self.feed else -1)
                self.seat_pads.send()
        elif dtype == D_LS_END and len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.sid:
            if not self.host and p.hid == self.host_hid and len(body) >= 9 and body[4] == LS_END_SWITCH and \
                    self.leaving.stop is None:
                self.leaving.stop = dict(frame=None, game=struct.unpack(">I", body[5:9])[0], t=self.L.clock())
            if self.host:
                src = self.recv.get(p.hid)
                if src is not None and src not in self.relay.dead:
                    self.bundles.flush()
                    if self.sid is None:
                        return
                    self.relay.dead.add(src)
                    self.leaving.seat_left(src, "left (%s)" % p.label())
                    self.leaving.seat_leaves(src, body)
                    self.bundles.emit()
            elif p.hid == self.host_hid and not self.seat_pads.solo:
                if self.leaving.stop is not None:
                    self.leaving.on_release("the host switches the game", tell=False)
                elif self.rcfg is not None and self.rcfg["sid"] == self.sid:
                    self.leaving.back_to_room()
                    self.leaving.on_release("the host ended the room's game", tell=False)     # back to the room
                else:
                    self.seat_pads.go_solo("the host ended the session")

    # -- timers --

    def tick(self):
        self.bundles.flush()
        now = self.L.clock()
        if self.last_tick is not None and now - self.last_tick >= LS_HELD_UP_S and self.sid is not None:
            log.info("lockstep %08X: this helper was held up %.1f s: no silence is counted over it", self.sid,
                     now - self.last_tick)
            if self.feed is not None:
                self.feed.last_rx = max(self.feed.last_rx, now)
            if self.relay is not None:
                self.relay.heard = [max(t, now) for t in self.relay.heard]
        self.last_tick = now
        if now >= self.session_file.next_check:
            self.session_file.next_check = now + 2.0
            self.session_file.reload()
            self.session_file.read_hold()
        (self.session_start if self.rcfg else self.session_file).try_start(now)
        self.leaving.leaver_tick(now)
        if self.sid is None:
            return
        late = self.boot.not_taken(now)
        if late:
            self.end(late)
            return
        self.leaving.on_release()
        if self.sid is None:
            return
        self.boot.check(now)
        if self.host:
            self.session_start.send(now)
            if self.live_seats.due is not None:
                self.live_seats.asked(self.live_seats.due)
                if self.sid is None:
                    return
        if self.edge is not None:
            return self._per_player_host_turn(now) if self.host else self._per_player_seat_turn(now)
        if self._host_turn(now) if self.host else self._seat_turn(now):
            if self.active and self.feed.v2:
                self.pump()             # an A6 hook's budget refills by time
            self.session_log.window(now)

    def _per_player_host_turn(self, now):
        self.per_player.tick(now)
        if self.sid is None:
            return
        self.session_log.window(now)
        self.leaving.empty_check(now)
        if self.sid is None:
            return
        if self.leaving.stop is not None:
            self.leaving.stop_tick(now)
            if self.sid is None:
                return
        if self._saturn_quiet(now):
            self.leaving.host_quiet_end(now)

    def _per_player_seat_turn(self, now):
        self.per_player.tick(now)
        self.session_log.window(now)
        if self._saturn_quiet(now):
            self.leaving.seat_quiet_end(now)
            return
        if self.sid is None:    # per_player.tick's send found our Saturn's line dead, or what came ended it
            return
        if (self.leaving.stop is not None or self.feed.run < 0) and now >= self.next_send:
            # our Saturn's run, which the host's stop waits on, or its life before its first
            self.seat_pads.send()
        host = self.L.peers.get(self.host_hid)
        if self.active and (host is None or host.state != "linked"):
            # edge has no solo play: our console leaves for the room (its hook resets it), never left waiting
            log.info("lockstep %08X: the host's helper is lost; our Saturn leaves the game", self.sid)
            self.leaving.stop = dict(frame=None, game=LOBBY_PICK, t=now, own=True)
            self.end("the host's helper is lost")
        elif self.active and self.leaving.stop is None and self.feed.run >= 0 and \
                self.edge.gone(self.edge.seat):
            self.leaving.cut_home(now, "the host dropped us from frame %d on, and our Saturn has frames up to "
                                  "%d" % (self.edge.dropped_at(self.edge.seat), self.edge.next_rel - 1))
        elif self.active and self.edge.cut_off(now):
            self.leaving.cut_home(now, "we were silent too long and the others play on without us")

    def _host_turn(self, now):
        """The host's part of tick; False: the game is over."""
        if now >= self.next_send:
            self.next_send = now + LS_RESEND_S
            for hid in self.recv:
                self.bundles.send(hid, self.bundles.have.get(hid, 0))
            self.own_turn.tell(resend=True)
        for src in self.relay.check_lost(self.src):
            self.leaving.seat_left(src, "its helper silent %.0f s" % LS_LOST_S)
        for hid, src in self.recv.items():
            if src not in self.relay.dead and src not in self.relay.ports and hid in self.bundles.have and \
                    self.relay.next - self.bundles.have[hid] > LS_FAR:
                self.leaving.watch_far(src, now,
                                          "lacks bundle %d, which is no longer held" % self.bundles.have[hid])
        spared = set(self.relay.spared)
        for src in self.relay.check_no_show(self.src):
            self.leaving.no_show(src)
        self.leaving.still_booting(spared, now)
        # in a stretch no console's waits or LEAD measure its line; a change of step rate is still made at once,
        # for the frames after it
        self.host_delay.adapt(rate_only=self.relay.loc is not None)
        self.bundles.emit()
        if self.sid is None:
            return False
        if now >= self.session_log.next_health:
            self.session_log.send_health(now)
        self.leaving.empty_check(now)
        if self.sid is None:
            return False
        if self.leaving.stop is not None:
            self.leaving.stop_tick(now)
            if self.sid is None:
                return False
        if self._saturn_quiet(now):
            self.leaving.host_quiet_end(now)
            return False
        return True

    def _seat_turn(self, now):
        """A seat's part of tick; False: the game is over."""
        if not self.seat_pads.solo and self._saturn_quiet(now):
            self.leaving.seat_quiet_end(now)
            return False
        if not self.seat_pads.solo and now >= self.next_send:
            self.seat_pads.send()
            if self.own_turn.need is not None:
                self.own_turn.send_report()
        host = self.L.peers.get(self.host_hid)
        if self.active and not self.seat_pads.solo and (host is None or host.state != "linked"):
            self.seat_pads.go_solo("the host's helper is lost")
        return True

    def _seat_no(self):
        s = self.seat
        return s + 1 if s is not None else "-"

    def _saturn_quiet(self, now):
        """Our Saturn (its hook keeps alive) silent LS_QUIET_S, or LS_QUIET_WAIT_S while it waits for a bundle; what
        came while this process was held up is read first, since it is no silence."""
        f = self.feed
        try:
            self.session_log.silence_watch(now)
        except Exception as e:          # a log line never costs anybody the game
            self.L.silence_log = False
            log.warning("lockstep %08X: the silence log failed and is off until the helper restarts: %r", self.sid, e)
        quiet = lambda: self.active and f.keepalive and \
            now - f.last_rx >= (LS_QUIET_WAIT_S if f.stalled else LS_QUIET_S)
        if quiet():
            self.L.line.drain()
            if self.edge is not None and not quiet():
                self.per_player.tick(self.L.clock())     # tick()'s own is behind us: what was just read must not wait
            self.bundles.flush()
        return quiet()

    def next_due(self):
        if self.sid is None:
            return None
        f, e, now = self.feed, self.edge, self.L.clock()
        due = [LS_RESEND_S]
        if self.active and f and f.v2 and f.sent < f.have:
            due.append(f.fifo.wake_in(now))
        again = [e.sent_t + LS_RESEND_S] if e is not None else []
        if not self.seat_pads.solo and (e is None or (not self.host and (self.leaving.stop is not None or f.run < 0))):
            again.append(self.next_send)
        # what is long overdue is not being sent at all (no link, a save still on its way)
        due += [max(0.001, t - now) for t in again if t - now > -LS_RESEND_S]
        return min(due)


# -- rooms: a host, a game picked in the room, and seats; the host's helper holds the room (notes/design.md) --

def _room_game(title, game=0):
    key = ROOM_GAME_IDS.get(game)
    if key:
        return next(g for g in ROOM_GAMES if g[0] == key)
    t = (title or "").upper()
    return next((g for g in ROOM_GAMES if g[0] in t and g[0] not in ROOM_ID_ONLY), None)


def game_seats(title, game=0):
    """(seats, kind, bytes per pad, lockstep delay) for a game, by its match id, else by its title."""
    g = _room_game(title, game)
    if g is None:
        return 2, K_RELAY, 1, 0
    key, seats, kind, pad, delay = g
    return ROOM_ID_SEATS.get(game, seats), kind, ROOM_ID_PAD.get(game, pad), ROOM_FIXED_DELAY.get(key, delay)


def game_stick(game):
    """Is the lower half of this game's pads a 3D pad's stick (or a wheel and pedals)?"""
    g = _room_game(None, game)
    return g is not None and game_seats(None, game)[2] == 4 and g[0] not in ROOM_NO_STICK


def game_members(title, game=0):
    """The most people, watchers too, in a room with this game (or with none)."""
    g = _room_game(title, game)
    return ROOM_GAME_MEMBERS.get(g[0], ROOM_MEMBERS) if g else ROOM_MEMBERS


def seats_known(title, game):
    """game_seats is this game's, not its default: a newer host may play a game we do not know with more seats."""
    return _room_game(title, game) is not None or game in RELAY_GAME_IDS


def no_game_delay():
    """--no-game-delay (the default): every game's delay is the room's delay mode's, Winter Heat's too."""
    ROOM_FIXED_DELAY.clear()


def game_delay():
    """--game-delay: the games in GAME_FIXED_DELAY keep their own delay whatever the room's mode."""
    ROOM_FIXED_DELAY.update(GAME_FIXED_DELAY)
    log.warning("--game-delay: %s keep a fixed input delay", ", ".join(
        "%s %d" % kv for kv in sorted(GAME_FIXED_DELAY.items())))


def game_fixed_delay(title, game=0):
    """The input delay this game always plays at, or None: the room's delay mode decides."""
    g = _room_game(title, game)
    return ROOM_FIXED_DELAY.get(g[0]) if g else None


class DiscCheck:
    """A room start's seats' disc ids (D_DISC, our Saturn's HELLO): one line per seat once its ids are known, and a
    WARNING when two seats' game files differ. It only logs; HostStart._check_discs acts on a listed game's."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.cur = None

    def begin(self, rid, stamp, game, title, seats):
        """seats: [(label, helper id)] of everyone the start runs the game on."""
        self.end()
        self.cur = dict(head="room %08X start %d %08X %s" % (rid, stamp, game, title), game=game, seats=seats,
                        t=self.L.clock(), said={}, differ=None)
        self.check()

    def _name(self, hid):
        if hid == self.L.hid:
            return self.L.local["name"] or "us"
        p = self.L.peers.get(hid)
        return p.name if p and p.name else hid.hex()[:8]

    def ids(self, hid, game):
        """((files, whole), how) for a seat on game, ids (0, 0) when its disc has none; None: not heard yet."""
        d = self.L.disc if hid == self.L.hid else getattr(self.L.peers.get(hid), "disc", None)
        if d is None or d[0] != game:
            return None
        _, sat, here = d
        if sat[0]:
            how = "its Saturn's" + ("" if not here[0] else ", the disc file agrees" if here == sat else
                                    "; the disc file here is disc %08X build %08X" % here)
            return sat, how
        if here[0]:
            return here, "the disc file's; its Saturn sent none (an older disc)"
        return (0, 0), "its disc predates disc ids"

    def check(self):
        c = self.cur
        if c is None:
            return
        for label, hid in c["seats"]:
            if hid in c["said"]:
                continue
            got = self.ids(hid, c["game"])
            if got is None:
                continue
            c["said"][hid] = got[0]
            words = self.L.versions.words(c["game"], got[0]) if got[0][0] else ""
            log.info("%s: %s %s: %s (%s)", c["head"], label, self._name(hid),
                     ("disc %08X build %08X" % got[0] + (", " + words if words else "")) if got[0][0] else "disc unknown",
                     got[1])
        known = [(label, hid, c["said"][hid]) for label, hid in c["seats"] if c["said"].get(hid, (0,))[0]]
        files, wholes = {v[0] for _, _, v in known}, {v[1] for _, _, v in known}
        key = (frozenset(files), frozenset(wholes))
        if len(wholes) < 2 or key == c["differ"]:
            return
        c["differ"] = key
        rows = ", ".join("%s %s disc %08X build %08X" % (label, self._name(hid), v[0], v[1]) for label, hid, v in known)
        if len(files) > 1:
            log.warning("%s: DISCS DIFFER: %s: not the same game files (hook, library or IP); %s",
                        c["head"], rows, "they do not play" if self.L.versions.rows(c["game"]) else "play goes on")
        else:
            log.info("%s: same game files, switchboard builds differ (another front or version): %s", c["head"], rows)

    def _unheard(self, why):
        c = self.cur
        for label, hid in c["seats"]:
            if hid not in c["said"]:
                p = self.L.peers.get(hid)
                log.info("%s: %s %s: disc not reported %s (%s)", c["head"], label, self._name(hid), why,
                         "its helper predates disc ids" if hid != self.L.hid and (p is None or p.disc is None) else
                         "its Saturn did not say HELLO from this game")

    def tick(self, now):
        if self.cur is not None and now - self.cur["t"] >= DISC_WAIT_S:
            self._unheard("in %.0f s" % DISC_WAIT_S)
            self.cur = None

    def end(self):
        if self.cur is not None and self.cur["said"]:
            self._unheard("before the start ended")
        self.cur = None


def read_stamp(field):
    """(match id, (files, whole)) of a disc's 64-byte stamp (online/tools/roomdisc.py, parse_stamp), or None: anything
    wrong with it, and no part of it is used."""
    if len(field) != 64 or struct.unpack(">4sHH", field[:8]) != (b"AOID", 1, 60) or \
            struct.unpack(">I", field[60:])[0] != zlib.crc32(field[:60]) & 0xFFFFFFFF:
        return None
    ids = struct.unpack(">4I", field[8:24])
    return (ids[0], (ids[1], ids[2])) if all(ids[:3]) else None


def _old_lines(name):
    return "%s's DreamPi or PC is out of date" % name, "Update %s's DreamPi or PC" % name


class RoomVersions:
    """Which version of the room's game each member would play: the pair of checksums its disc sends, known before the
    disc loads from its menu's report, its own disc's HELLO or the disc file here. Only for games in ROOM_PROGRAMS.
    gate says why a member takes no seat (G_*, the room's ping limit too); line and own_line are its words."""

    allow_unknown = False               # --allow-unknown-disc

    def __init__(self, links):
        self.L = links  # type: Links
        self.reports = {}               # match id -> (PK_ status, pair): what our Saturn's menu last said of its card
        self.waits = {}                 # (room, game, helper id) -> [since when, on its menu since, over]: PK_WAIT's end
        self.claim = None               # our own pick when the room's start began: what the disc must turn out to be
        self.claims = {}                # host: helper id -> each player's then
        self.wrong = {}                 # (helper id, game) -> the pair reported for a disc that then sent another
        self.loaded = {}                # ... -> what a disc sent in a start that failed, for a player who reports nothing
        self.allowed = set()            # (room, game, helper id) let by --allow-unknown-disc, logged since the last start
        self.menu_reports = None        # that menu sends reports; False: it does not; None: not seen yet

    @staticmethod
    def rows(game):
        return ROOM_PROGRAMS.get(game, ())

    def row(self, game, pair):
        return next((x for x in self.rows(game) if x[:2] == pair), None)

    def words(self, game, pair):
        """That disc's version as people read it, or "" for a game not on the list."""
        rows, row = self.rows(game), self.row(game, pair)
        if not rows:
            return ""
        newest = next((x[5] for x in rows if x[3] == "newest"), "?")
        return ("Game %s, lobby %s" % row[4:6] if row else "a version not on the list") + (
            "" if row and row[3] == "newest" else ", newest %s" % newest) + (
            " (retired)" if row and row[3] == "retired" else "")

    def member_line(self, r, hid):
        """For the page: a member's version, and what keeps it from a seat; "" when there is nothing to say."""
        why, pair = self.gate(r, hid), self.pick_of(hid, r.game)[1]
        said = [self.words(r.game, pair)] if pair else []
        if why > 0:
            said.append(self.own_line(r, why)[0] if hid == self.L.hid else self.line(r, {hid: why}, r.host == self.L.hid)[0])
        return ". ".join(x for x in said if x)

    def choice(self, game):
        """The game has more than one room program, so two players' discs may differ."""
        return len({x[2] for x in self.rows(game)}) > 1

    # -- our own console --

    def report(self, body):
        """Our menu's disc report, the DISC_REPORT bytes after a ROOM_DO's first 6."""
        status, game = struct.unpack(">BI", body[:5])
        self.menu_reports = True
        got = read_stamp(body[5:DISC_REPORT]) if status == PK_OK else None
        if status > PK_NO_GAME or (status == PK_OK and (got is None or got[0] != game)):
            status = PK_NO_STAMP
        new = (status, got[1] if status == PK_OK else None)
        if not self.rows(game):
            return
        if self.reports.get(game) != new:
            log.info("our Saturn's card, %08X: %s", game, "disc %08X build %08X" % new[1] if new[1] else
                     {PK_NO_STAMP: "a disc with no valid stamp", PK_NO_CARD: "it did not answer",
                      PK_NO_GAME: "no such disc"}[status])
        self.reports[game] = new
        self.send(self.L.clock())

    def disc_said(self, game, sat):
        """Our Saturn's disc sent its own ids. A disc its player put in or picked in the library is not the one the menu
        last reported."""
        if not self.rows(game) or not sat[0]:
            return
        me, cur, rep = (self.L.hid, game), self.L.rooms.our_start.current, self.reports.get(game)
        if cur and cur[2] == game and self.claim and self.claim[1] and self.claim[1] != sat:
            if self.wrong.get(me) != self.claim[1]:
                log.warning("%08X: our Saturn's disc is disc %08X build %08X, reported as disc %08X build %08X: not seated "
                            "until another is reported", game, *(sat + self.claim[1]))
            self.wrong[me] = self.claim[1]
            self.send(self.L.clock())
        elif not cur and rep and rep[1] != sat and me not in self.wrong:
            del self.reports[game]

    def _on_disc(self, game, on, disc):
        """The pair a console on that game's disc sent, None: not on it, or it sent none."""
        return disc[1] if on == game and disc and disc[0] == game and disc[1][0] else None

    def my_pick(self, game):
        """(PK_ status, pair or None) of the disc our Saturn would play game from."""
        L, rep, wrong = self.L, self.reports.get(game), self.wrong.get((self.L.hid, game))
        if wrong:
            now = rep or (PK_OK, L.file_ids(game))
            if now[0] == PK_OK and now[1] in (wrong, (0, 0), None):
                return PK_BAD, None
            del self.wrong[(L.hid, game)]
        elif self.claim and L.rooms.our_start.current and L.rooms.our_start.current[2] == game:
            return self.claim
        if rep:
            return rep
        sat = self._on_disc(game, L.local["game"] if L.presence.here else 0, L.disc)
        if sat:
            return PK_OK, sat
        here = L.file_ids(game)
        if here:
            return (PK_OK, here) if here[0] else (PK_NO_STAMP, None)
        if L.presence.here and L.local["game"] == game and L.disc and L.disc[0] == game:
            return PK_NO_STAMP, None    # it is on that disc, which sent no ids
        if (L.hid, game) in self.loaded:
            return PK_OK, self.loaded[(L.hid, game)]
        return (PK_CANT if self.menu_reports is False else PK_WAIT), None

    # -- between helpers --

    @staticmethod
    def _pack(game, pick):
        return struct.pack(">IBII", game, pick[0], *(pick[1] or (0, 0)))

    def trailer(self, game):
        """What a D_ROOM_REQ to a room with that game adds after its 6 bytes (an older helper reads those alone)."""
        return self._pack(game, self.my_pick(game)) if self.rows(game) else b""

    def on_pick(self, p, body):
        if len(body) < 13:
            return
        game, status, files, whole = struct.unpack(">IBII", body[:13])
        if not self.rows(game):
            return                      # so a peer can make us hold only as many as the list has
        if status > PK_BAD or (status == PK_OK and not (files and whole)):
            status = PK_NO_STAMP
        p.picks[game] = (status, (files, whole) if status == PK_OK else None)

    def pick_of(self, hid, game):
        if hid == self.L.hid:
            return self.my_pick(game)
        p = self.L.peers.get(hid)
        if p is None:
            return PK_NONE, None
        got = p.picks.get(game, (PK_NONE, None))
        wrong = self.wrong.get((hid, game))
        if wrong and got[0] == PK_OK:
            if got[1] == wrong:
                return PK_BAD, None
            del self.wrong[(hid, game)]
        if got[0] in (PK_CANT, PK_WAIT, PK_NONE):       # an older helper on a Lite disc still sends D_DISC
            sat = self._on_disc(game, p.game, p.disc) or self.loaded.get((hid, game))
            if sat:
                return PK_OK, sat
        return got

    # -- who may sit --

    def _here(self, hid):
        """That player's Saturn is on its menu, which can say what is on its card."""
        L = self.L
        if hid == L.hid:
            return L.presence.here and not L.presence.loading and not L.presence.returning and not L.local["game"]
        p = L.peers.get(hid)
        return p is not None and p.lflags & (L_PRESENT | L_LOADING) == L_PRESENT and not p.game

    def _late(self, r, hid):
        """It has had its time to say which disc it has."""
        now = self.L.clock()
        w = self.waits.setdefault((r.rid, r.game, hid), [now, None, False])
        w[1] = (now if w[1] is None else w[1]) if self._here(hid) else None
        w[2] = w[2] or now - w[0] >= PICK_MAX_S or (w[1] is not None and now - w[1] >= PICK_WAIT_S)
        return w[2]

    def no_answer(self, r, hid):
        """It will not say: its helper asked us for something without it."""
        self.waits[(r.rid, r.game, hid)] = [self.L.clock(), None, True]

    def tick(self, r):
        self.waits = {k: w for k, w in self.waits.items() if r is not None and k[:2] == (r.rid, r.game) and
                      k[2] in r.members}

    def _allow(self, r, hid):
        """--allow-unknown-disc lets a disc nobody knows sit; each use is logged once until the next start."""
        key = (r.rid, r.game, hid)
        if self.allow_unknown and key not in self.allowed:
            self.allowed.add(key)
            log.warning("--allow-unknown-disc: room %08X: %s's disc for %s is not known; let by", r.rid,
                        self.L.rooms.name_of(hid, r), r.title or "%08X" % r.game)
        return self.allow_unknown

    def _own_fault(self, r, hid):
        """Why its own disc keeps hid from a seat, whatever the host's is."""
        status, pair = self.pick_of(hid, r.game)
        if status == PK_OK:
            row = self.row(r.game, pair)
            return G_BEHIND if row and row[3] == "retired" else 0
        why = {PK_BAD: G_BAD, PK_NO_STAMP: G_NO_STAMP, PK_NO_CARD: G_NO_CARD, PK_NO_GAME: G_NO_GAME}.get(status)
        if why == G_BAD:
            return why
        if why == G_NO_CARD and not self.choice(r.game):
            return 0                    # one room program is out: it can only be that one
        if why:
            return 0 if self._allow(r, hid) else why
        if not self.choice(r.game):
            return 0                    # only one room program is out: a menu that cannot say sits as it always did
        if self._allow(r, hid):
            return 0
        if status == PK_CANT:
            return G_CANT
        return G_WAIT if not self._late(r, hid) else G_OLD if status == PK_NONE else G_SILENT

    def lacks(self, r, hid):
        """The room's game needs the 4 MB cartridge and that player's Saturn has not said that it is in."""
        g = _room_game(r.title, r.game) if r.game else None
        if g is None or g[0] not in ROOM_NEEDS:
            return False
        p = self.L if hid == self.L.hid else self.L.peers.get(hid)
        return p is None or not p.ram4

    def gate(self, r, hid):
        """Why hid may not take a seat of the room's game (G_*): 0 when it may; G_WAIT: not known yet."""
        if self.lacks(r, hid):
            return G_RAM4
        if self.too_far(r, hid):
            return G_PING
        if not self.rows(r.game):
            return 0
        why = self._own_fault(r, hid)
        if why or hid == r.host:
            return why
        host = self._own_fault(r, r.host)
        if host:
            return {G_WAIT: G_WAIT, G_OLD: G_OLD_HOST, G_SILENT: G_NO_HOST, G_NO_CARD: G_NO_HOST}.get(host, G_HOST_BEHIND)
        a, b = self.pick_of(hid, r.game)[1], self.pick_of(r.host, r.game)[1]
        if a is None or b is None or a == b:
            return 0
        order = [x[:2] for x in self.rows(r.game)]
        if a not in order or b not in order:
            return G_OTHER
        return G_BEHIND if order.index(a) < order.index(b) else G_HOST_BEHIND

    def too_far(self, r, hid):
        """The way between that player and the host in ms, when it is over the room's limit and the player has no seat in the game yet;
        else 0. Only those two know it: for anyone else, and before it is measured, nobody is too far."""
        seat = r.seat_of(hid)
        if not r.ping_max or hid == r.host or self.L.hid not in (hid, r.host) or \
                (seat is not None and seat < self.L.rooms.seating.used(r)):
            return 0
        ms = self.L.view.ping_ms(self.L.peers.get(r.host if hid == self.L.hid else hid))
        return ms if r.ping_max < ms < 0xFFFF else 0

    def host_too_old(self, r):
        """The room's host has a helper that checks nobody, and there is something to check. None: not known yet (one that
        checks says its pick before each D_ROOM; that packet may be lost, or late)."""
        p = self.L.peers.get(r.host)
        if not self.choice(r.game) or p is None or r.game in p.picks:
            return False
        if self.allow_unknown:
            return not self._allow(r, r.host)
        w = p.unpicked
        if w is None or w[0] != r.game or w[1] < OLD_HOST_ROOMS or self.L.clock() - w[2] < OLD_HOST_S:
            return None
        return True

    def heard_room(self, p, r):
        """A D_ROOM from its host, p."""
        if not self.choice(r.game) or r.game in p.picks:
            p.unpicked = None
        elif p.unpicked is None or p.unpicked[0] != r.game:
            p.unpicked = [r.game, 1, self.L.clock()]
        else:
            p.unpicked[1] += 1

    # -- a start: what the discs themselves send --

    def begin(self, st):
        """Host: a start as it goes out, with what each of its players' discs was reported to be."""
        self.claims = {h: self.pick_of(h, st["game"])[1] for h in StartLoading.included(st)} if self.rows(st["game"]) else {}
        self._new_discs(st["game"])
        self.allowed.clear()

    def _new_discs(self, game):
        for p in self.L.peers.values():
            if self.rows(game) and p.game != game:
                p.disc = None

    def starting(self, game):
        """Our console is in a start of game: until its disc is in, what an earlier one sent does not count."""
        self.claim = self.my_pick(game) if self.rows(game) else None
        self._new_discs(game)
        if self.claim and self.L.local["game"] != game:
            self.L.disc = None
        if not self.L.rooms.hosting():
            self.claims = {}

    def forget(self, hid=None):
        """A new look at that player's disc (None: everyone's): it joined, or a game was picked."""
        self.loaded = {k: v for k, v in self.loaded.items() if hid is not None and k[0] != hid}

    def sent(self, hid, game):
        """The pair that console's disc sent in HELLO, or None."""
        d = self.L.disc if hid == self.L.hid else getattr(self.L.peers.get(hid), "disc", None)
        return d[1] if d and d[0] == game and d[1][0] else None

    def held(self, game, hids):
        """Those of hids, our own console too, whose disc is not known to be ours: play does not start with them."""
        if not self.rows(game):
            return []
        ours = self.sent(self.L.hid, game)
        return [h for h in hids if ours is None or self.sent(h, game) != ours or self.claims.get(h) not in (None, ours)]

    # -- what players read: (the whole line for the page, one that fits the Saturn's news) --

    @staticmethod
    def _fit(*lines):
        return lines[0], next((t for t in lines if len(t) <= NEWS_MAX), lines[-1][:NEWS_MAX])

    def own_line(self, r, why):
        """To our player, about itself."""
        host, t = self.L.rooms.name_of(r.host, r), r.title or "the game"
        if why == G_SILENT:
            why = G_NO_CARD if self.menu_reports else G_CANT
        return self._fit(*{
            G_WAIT: ("Your disc is still being checked",),
            G_BEHIND: ("You need to update " + t, "You need to update the game"),
            G_HOST_BEHIND: ("Waiting for %s to update %s" % (host, t), "Waiting for %s to update it" % host),
            G_OTHER: ("%s has another version of %s" % (host, t), "%s has another version" % host),
            G_BAD: ("Your %s disc has changed: make it again in the Card Manager" % t, "Your disc has changed: make it again"),
            G_NO_CARD: ("Your card did not answer",),
            G_NO_GAME: self.L.rooms.who_plays.our_lack(r),
            G_CANT: ("Update your card in the Card Manager",),
            G_NO_HOST: ("No answer from " + host,),
            G_PING: ("Your ping is %d ms, the limit is %d" % (self.too_far(r, self.L.hid), r.ping_max),),
            G_OLD: _old_lines(self.L.rooms.name_of(self.L.hid, r)),
            G_RAM4: ("You need the 4 MB cartridge",) if self.L.local["game"] else CART_ON_MENU,
            G_OLD_HOST: _old_lines(host)}[G_BEHIND if why == G_NO_STAMP else why])

    def line(self, r, gates, to_host):
        """About these members ({helper id: why}): to the host (what to do about it), or to everyone in the room."""
        t, said, host = r.title or "the game", [], self.L.rooms.name_of(r.host, r)
        who = self.L.rooms.who_plays
        for hid, why in gates.items():
            n = self.L.rooms.name_of(hid, r)
            said.append(self._fit(*{
                G_WAIT: ("Checking %s's disc" % n,),
                G_BEHIND: ("%s needs to update %s" % (n, t), "%s needs to update it" % n),
                G_HOST_BEHIND: ("Update %s to play with %s" % (t, n), "Update yours to play with %s" % n) if to_host else
                               ("%s has a newer version of %s" % (n, t), "%s has a newer version" % n),
                G_OTHER: ("%s has another version of %s" % (n, t), "%s has another version" % n),
                G_BAD: ("%s needs to make %s again" % (n, t), "%s needs to make the disc again" % n),
                G_NO_CARD: ("%s's card did not answer" % n,),
                G_NO_GAME: who.lack_line(r, who.other_disc(hid, r.game, t), [n], t),
                G_CANT: ("%s needs to update the card in the Card Manager" % n, "%s needs to update the card" % n),
                G_SILENT: ("No answer from %s" % n,),
                G_PING: ("%s: %d ms, the limit is %d" % (n, self.too_far(r, hid), r.ping_max),),
                G_RAM4: ("%s needs the 4 MB cartridge" % n,),
                G_NO_HOST: self.own_line(r, G_SILENT) if to_host else ("No answer from " + host,),     # not that member's fault
                G_OLD_HOST: _old_lines(host),
                G_OLD: _old_lines(n)}[G_BEHIND if why == G_NO_STAMP else why]))
        said = list(dict.fromkeys(said))                # what is the host's fault is said once
        return self._fit("; ".join(x for x, _ in said), "; ".join(x for _, x in said), "%d players can't play" % len(gates))

    def status_bits(self, r, hid):
        """W_CANT_START and W_UPDATE for a member's ROOM row."""
        rows = self.rows(r.game)
        if not rows:
            return W_CANT_START if self.lacks(r, hid) else 0
        row = self.row(r.game, self.pick_of(hid, r.game)[1])
        return (W_CANT_START if self.gate(r, hid) > 0 else 0) | (W_UPDATE if row and row[3] != "newest" else 0)

    def send(self, now, to=None, again=False):
        """Our pick for our room's game to every helper that may judge by it; again: whether or not it was just sent."""
        r = self.L.rooms.room()
        if r is None or not self.rows(r.game):
            return
        what = (r.game, self.my_pick(r.game))
        for p in ([to] if to else self.L.peers.values()):
            if p.state == "linked" and p.sess and p.ver >= ROOMS_HELPER_VERSION and (
                    again or p.pick_sent is None or p.pick_sent[0] != what or now - p.pick_sent[1] >= DISC_RESEND_S):
                self.L._send(D_PICK, self._pack(*what), p)
                p.pick_sent = (what, now)


class Room:
    """One room as its host last sent it. seats[i] is (helper id, pad on that console) or None."""

    def __init__(self, rid, host, now):
        self.rid, self.host, self.ver = rid, host, 0
        self.private = self.playing = self.closed = False
        self.game, self.title = 0, ""
        self.game_t = -1e9              # host: when it was picked
        self.dmode = DM_ADAPTIVE
        self.fix = 0                    # Fixed: its frames (FIX_FRAMES), 0: measured
        self.early = {}                 # host: settings chosen while there was no game: the first one picked gets them
        self.instead = None             # host: the delay choice this game could not use (GameSettings)
        self.ping_max = 0               # ms: who is further from the host takes no seat; 0: no limit
        self.seats = [None] * ROOM_SEATS_MAX
        self.members = []               # join order: the first one after the host becomes host when it leaves
        self.names, self.mflags, self.pads = {}, {}, {}
        self.invites = []
        self.requests = {}              # helper id -> the seat it asked the host for
        self.start = None  # type: dict  # the last: stamp, sid, game, kind, delay, pad, lshost, plays, watchers, go
        self.stamp = 0
        self.start_t = None
        self.phase = PH_IDLE
        self.deadline = self.expires = None     # the start: when the host is asked about the missing, when it lapses
        self.over_since = None
        self.heard = now
        self.ask_t = self.denied = -1e9     # our room: when we last asked its host for it, and when it said it holds it no more
        self.host_lost = False
        self.passed = {}                # member -> how often we took it for the host and heard no room from it
        self.told_out = None            # when we last told its host, which lists us, that we are not in it
        self.news = (0, "")             # (seq, text): what the host last told the room happened
        self.ended = 0                  # the start stamp the host ended by hand
        self.line = []                  # the wait line, longest waiting first: the next game's free seats go to it
        self.ready = []                 # members who said Ready for the next game; a start clears it
        self.count_end = None           # the clock time the host's Start countdown ends (None: none runs)
        self.count_n = 0                # the players that countdown's start had (Start pressed again answers it)
        self.count_late = False         # the room was told whose list the ended countdown waits for
        self.sat_out = set()            # host: the members not counted (Links.lists.no_games) or not seated for their disc
        self.benched = set()            # host: of those, the ones that watch only because no seat was left to sit out in
        self.gated = {}                 # host: member -> why its disc keeps it from a seat, as the room was last told
        self.away = set()               # host: the members whose Saturn the room was told is reconnecting

    def seat_of(self, hid):
        return next((i for i, s in enumerate(self.seats) if s and s[0] == hid), None)

    def taken(self):
        return sum(1 for s in self.seats if s)

    def detached(self, hid):
        return bool(self.mflags.get(hid, 0) & M_DETACHED)


def _hids(body, off, n):
    return [bytes(body[off + 8 * i:off + 8 * i + 8]) for i in range(n)], off + 8 * n


def _secs(t, now):
    return 0xFFFF if t is None else max(0, min(0xFFFE, int(round(t - now))))


def count_ms(r, now):
    """ms until the room's Start countdown ends: 0 when none runs, else 1..65535 (1 once it is due)."""
    if r.count_end is None:
        return 0
    return max(1, min(0xFFFF, int(math.ceil((r.count_end - now) * 1000))))


def _suffixed(name, sfx):
    return "%s-%s" % (name[:11 - len(sfx)], sfx)


def room_pack(r, now):
    """The trailer after the start (phase, seconds to the host's question and to the lapse, go, news, the delay mode,
    then the wait line): an older helper stops reading before it."""
    fl = (RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing else 0) | (RF_CLOSED if r.closed else 0)
    b = struct.pack(">II", r.rid, r.ver) + r.host + bytes([fl]) + struct.pack(">I", r.game) + _pack_str(r.title, TITLE_MAX)
    b += bytes([len(r.seats)]) + b"".join((s[0] + bytes([s[1]])) if s else NO_HID + b"\0" for s in r.seats)
    b += bytes([len(r.members)]) + b"".join(h + bytes([r.mflags.get(h, 0), r.pads.get(h, 1)]) +
                                             _pack_str(r.names.get(h, ""), 12) for h in r.members)
    b += bytes([len(r.invites)]) + b"".join(r.invites)
    b += bytes([len(r.requests)]) + b"".join(h + bytes([s]) for h, s in r.requests.items())
    st = r.start
    cnt, limits = count_ms(r, now), bytes([r.ping_max // 10, r.fix] if r.fix else [r.ping_max // 10] if r.ping_max else [])
    trailer = bytes([r.phase]) + struct.pack(">HH", _secs(r.deadline, now), _secs(r.expires, now)) + \
        bytes([int(bool(st and st.get("go")))]) + struct.pack(">BI", r.news[0] & 0xFF, r.ended) + \
        _pack_str(r.news[1], NEWS_MAX) + bytes([r.dmode]) + \
        (bytes([len(r.line)]) + b"".join(r.line) if r.line or r.ready or cnt or limits else b"") + \
        (bytes([len(r.ready)]) + b"".join(r.ready) if r.ready or cnt or limits else b"") + \
        (struct.pack(">H", cnt) if cnt or limits else b"") + limits
    if not st:
        return b + struct.pack(">I", 0) + trailer
    plays = [h or NO_HID for h in st["plays"]]
    return b + struct.pack(">IIIBBB", st["stamp"], st["sid"], st["game"], st["kind"], st["delay"], st["pad"]) + \
        st["lshost"] + bytes([len(plays)]) + b"".join(plays) + bytes([len(st["watchers"])]) + b"".join(st["watchers"]) + \
        trailer


def start_watch(ask_t):
    """What the room's host keeps beside a start and never sends (HostStart): it asks from ask_t on."""
    return dict(ask_t=ask_t, save_s=0.0, save_said=False, silent={}, failed=[])


def room_unpack(body, now):
    """A Room from a D_ROOM body, or None if it is cut short."""
    try:
        rid, ver = struct.unpack(">II", body[:8])
        r = Room(rid, bytes(body[8:16]), now)
        r.ver = ver
        fl, r.game = body[16], struct.unpack(">I", body[17:21])[0]
        r.private, r.playing, r.closed = bool(fl & RF_PRIVATE), bool(fl & RF_PLAYING), bool(fl & RF_CLOSED)
        t, off = _lenstr(body, 21, TITLE_MAX)
        if t is None:
            return None
        r.title = _shown(t)
        n, off = body[off], off + 1
        if n > ROOM_SEATS_MAX:
            return None
        r.seats = []
        for _ in range(n):
            h = bytes(body[off:off + 8])
            r.seats.append((h, body[off + 8]) if h != NO_HID else None)
            off += 9
        n, off = body[off], off + 1
        for _ in range(n):
            h = bytes(body[off:off + 8])
            r.members.append(h)
            r.mflags[h], r.pads[h] = body[off + 8], body[off + 9]
            nm, off = _lenstr(body, off + 10, 12)
            if nm is None:
                return None
            r.names[h] = _shown(nm)
        n = body[off]
        r.invites, off = _hids(body, off + 1, n)
        n, off = body[off], off + 1
        for _ in range(n):
            r.requests[bytes(body[off:off + 8])] = body[off + 8]
            off += 9
        if off + 4 > len(body):
            return None
        stamp = struct.unpack(">I", body[off:off + 4])[0]
        r.stamp = stamp
        if stamp:
            _, sid, game, kind, delay, pad = struct.unpack(">IIIBBB", body[off:off + 15])
            lshost = bytes(body[off + 15:off + 23])
            plays, off = _hids(body, off + 24, body[off + 23])
            watchers, off = _hids(body, off + 1, body[off])
            if len(lshost) != 8 or off > len(body) or len(plays) > LS_SEATS_MAX:
                return None
            r.start = dict(stamp=stamp, sid=sid, game=game, kind=kind, delay=delay, pad=pad, lshost=lshost,
                           plays=[h if h != NO_HID else None for h in plays], watchers=watchers, go=False)
        else:
            off += 4
        if off + 6 <= len(body):
            if body[off] > PH_PLAYING:
                return None
            r.phase = body[off]
            dl, ex = struct.unpack(">HH", body[off + 1:off + 5])
            r.deadline, r.expires = (None if dl == 0xFFFF else now + dl), (None if ex == 0xFFFF else now + ex)
            if r.start:                 # the next D_ROOM may make us the host of a start that still loads
                r.start.update(start_watch(now if r.deadline is None else r.deadline), go=bool(body[off + 5] & 1))
            if off + 11 <= len(body):
                seq, r.ended = struct.unpack(">BI", body[off + 6:off + 11])
                t, end = _lenstr(body, off + 11, NEWS_MAX)
                r.news = (seq, _shown(t) if t is not None else "")
                if t is not None and end < len(body) and body[end] < len(DELAY_MODES):
                    r.dmode = body[end]
                if t is not None and end + 1 < len(body):
                    line, off = _hids(body, end + 2, body[end + 1])
                    if off > len(body):
                        return None
                    r.line = line
                    if off < len(body):         # then who is ready; an older helper's body ends before it
                        ready, off = _hids(body, off + 1, body[off])
                        if off > len(body):
                            return None
                        r.ready = ready
                        if off + 2 <= len(body):    # then the Start countdown's ms
                            ms = struct.unpack(">H", body[off:off + 2])[0]
                            r.count_end = now + ms / 1000.0 if ms else None
                            r.ping_max = body[off + 2] * 10 if off + 3 <= len(body) else 0
                            if r.dmode == DM_FIXED and off + 4 <= len(body) and body[off + 3] in FIX_FRAMES:
                                r.fix = body[off + 3]
        else:
            r.phase = PH_PLAYING if r.playing else PH_IDLE
        return r
    except (IndexError, struct.error):
        return None


class PlayerNews:
    """What our own player is told, on the menu's or the room's screen and on the page: one line at a time, for NEWS_S.
    Any part says it with L.news.tell(text, short); a room's host tells the whole room with rooms.say."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.last = (0, "", 0.0, "")    # (seq, text, until, short)
        self.need = None                # (text, seq): the "needs 2 players" line as it last appeared
        self.held = False               # our Saturn is going back to its menu: news waits for the menu's ROOM?

    def tell(self, text, short=None):
        """News for our own player: text on the page, short (if given) on the Saturn's room screen."""
        seq = self.last[0] % 255 + 1
        self.last = (seq, text, float("inf") if self.held else self.L.clock() + NEWS_S, short or text)
        log.info("news: %s", text)

    def now(self, short=False):
        seq, text, until, brief = self.last
        if seq and self.L.clock() < until:
            return seq, brief if short else text
        need = self.L.rooms.needs()
        if need is None:
            self.need = None
            return 0, ""
        if self.need is None or self.need[0] != need or self.need[1] != seq:
            seq = self.last[0] % 255 + 1        # one sequence per appearance, from the same counter as the news
            self.last, self.need = (seq, "", 0.0, ""), (need, seq)
        return seq, need[1 if short else 0]

    def up(self):
        """The line our player reads now, for back_to; None: none."""
        return self.last[1::2] if self.last[0] and self.L.clock() < self.last[2] else None

    def back_to(self, was):
        """was, which another line took the place of, is read again; None: nothing is."""
        if was:
            self.tell(*was)
        else:
            self.last = (self.last[0], "", 0.0, "")

    def hold(self):
        """Our Saturn goes back to its menu: what just happened waits for the menu's first ROOM?, then NEWS_S more."""
        seq, text, until, brief = self.last
        self.held = True
        if seq and self.L.clock() < until:
            self.last = (seq, text, float("inf"), brief)


class WhoPlays:
    """Who in a room can play its game, and the words for who can't: the game isn't on their card, their disc is
    another, their helper too small or too old, or too far away. The rule for a disc and a ping (gate), and its words,
    are in RoomVersions."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.gate_told = None           # (room, game, why) our player was last told keeps it from a seat

    def has_game(self, hid, game):
        """That player's Saturn can load game: it is in its list or, with none, the disc it announced."""
        if hid == self.L.hid:
            return bool(game) and game in self._games(hid)
        p = self.L.peers.get(hid)
        if p is None or self._small(hid, game):
            return False
        if ROOM_ID_PAD.get(game) == 4 and not p.xflags & X_PADW4:
            return False                # an older helper cannot play its pads: as if it had not the disc
        return game in self._games(hid)

    def _games(self, hid):
        """{game: title} that player's Saturn can load."""
        if hid == self.L.hid:
            _, listing, plain = self.L.games_source()
            return dict(listing) if not plain else {self.L.local["game"]: self.L.local["title"]}
        p = self.L.peers.get(hid)
        return self.L.lists.of_peer(p) if p is not None else {}

    def other_disc(self, hid, game, title):
        """A key of DISC_NEEDED when that player has the same title under another id, else 0. ROOM_PROGRAMS has each
        game's disc of today; an id this helper does not know may be a newer one."""
        games, title = self._games(hid), ROOM_GAME_IDS.get(game, (title or "").upper())
        same = [g for g, t in games.items() if ROOM_GAME_IDS.get(g, (t or "").upper()) == title]
        if not title or not same or game in games:
            return 0
        listed = any(ROOM_GAME_IDS.get(g) == title for g in ROOM_PROGRAMS)
        old = [g for g in same + [game] if listed and g in ROOM_GAME_IDS and g not in ROOM_PROGRAMS]
        if set(same) <= set(old):
            return OUT_OLDER
        if any(g in ROOM_PROGRAMS for g in same) and (game in old or game in ROOM_PROGRAMS):
            return OUT_ROOMS_OLDER if game in old else 0
        return OUT_OTHER

    def _small(self, hid, game):
        """That player's helper says it has no memory for game, its room's."""
        p = self.L.peers.get(hid)
        return bool(game) and p is not None and p.small_for == game

    def counted(self, r):
        """The members whose games a pick must be in: everyone known to have any online game, watchers too."""
        return [h for h in r.members if not self.L.lists.no_games(h)]

    @staticmethod
    def _no_game(names, title, verbs=("doesn't have", "don't have")):
        """(who does not have title; the same in the NEWS_MAX a Saturn gets: no name cut)"""
        line = "%s %s " % (", ".join(names), verbs[len(names) != 1])
        return line + title, next((t for t in (line + title, line + "it") if len(t) <= NEWS_MAX),
                                  "%d players %s it" % (len(names), verbs[1]))

    @staticmethod
    def _out_line(names, why):
        """(who is not counted and why; the same in NEWS_MAX)"""
        one, s = len(names) == 1, "" if why == OUT_NONE else "'s"
        said = {OUT_NONE: " has no online games" if one else " have no online games",
                OUT_CARD: " SD card isn't answering" if one else " SD cards aren't answering",
                OUT_UNREAD: " games are not read yet"}[why]
        line = ", ".join(n + s for n in names) + said
        return line, line if len(line) <= NEWS_MAX else "%d players%s%s" % (len(names), s[:1], said)

    def lack_line(self, r, why, names, title):
        """(why these players cannot play title; the same in NEWS_MAX). A disc's room screen keeps what follows " needs "
        and shortens the name."""
        if why in DISC_NEEDED:
            names = [self.rooms.name_of(r.host, r)] if why == OUT_ROOMS_OLDER else names
            need = (" needs " if len(names) == 1 else " need ") + DISC_NEEDED[why]
            return ", ".join(names) + need, (names[0] if len(names) == 1 else "%d players" % len(names)) + need
        if why == OUT_SMALL:
            return self._no_game(names, title, NO_MEMORY)
        return self._out_line(names, why) if why else self._no_game(names, title)

    def our_lack(self, r):
        """What our own player reads without the room's disc, as lack_line."""
        t = r.title or "the game"
        why = self.other_disc(self.L.hid, r.game, t)
        if why == OUT_ROOMS_OLDER:
            return self.lack_line(r, why, [], t)
        return ("You need " + DISC_NEEDED[why],) * 2 if why else ("You don't have " + t, "You don't have this game")

    def who_lacks(self, r, hids, title, game):
        """(why each of hids cannot play game, by name; the same in NEWS_MAX)"""
        by = {}
        for h in hids:
            why = self.L.lists.out_why(h) or (OUT_SMALL if self._small(h, game) else self.other_disc(h, game, title))
            by.setdefault(why, []).append(self.rooms.name_of(h, r))
        said = [self.lack_line(r, why, by[why], title) for why in sorted(by)]
        short = "; ".join(s for _, s in said)
        return "; ".join(l for l, _ in said), short if len(short) <= NEWS_MAX else "%d players can't play" % len(hids)

    def why_me(self):
        """What our own player reads when it is not counted."""
        why = self.L.lists.out_why(self.L.hid)
        return NO_GAMES_HERE if why == OUT_NONE and not self.L.menu_ver else OUT_ME.get(why, "")

    def lacking(self, r, game, title, hids=None):
        """(how many of those who count for a pick, or of hids, cannot load game; the line that names them; it for a
        Saturn)"""
        lack = [h for h in (self.counted(r) if hids is None else hids) if not self.has_game(h, game)]
        sure = [h for h in lack if not self.L.lists.due(h)]
        return (len(lack),) + self.who_lacks(r, sure or lack, title, game)

    def lackers(self, game):
        """The peer idx of each member of our room known to lack game; none for one whose list or card is not read."""
        r = self.rooms.room()
        lack = [h for h in self.counted(r) if not self.has_game(h, game) and not self.L.lists.due(h)] if r else []
        return [x for x in map(self.rooms.screen.idx, lack) if x is not None][:ROOM_MEMBERS]

    def start_lacking(self, r, count):
        """lacking() of those a start of the room's game puts on its pads. count: a countdown comes first, whose end
        looks again at a list still on its way."""
        return self.lacking(r, r.game, r.title or "the game",
                            [s[0] for s in r.seats[:self.rooms.seating.used(r)] if s and self.rooms.can_play(s[0]) and
                             not self.L.lists.no_games(s[0]) and not (count and self.L.lists.due(s[0]))])

    def too_many(self, r, game, title):
        """The host picks game for more people than it takes: told why, and True. Nobody is put out of the room."""
        most = game_members(title, game)
        if len(r.members) <= most:
            return False
        line = "%s rooms hold %d players" % (title, most)
        self.rooms.refusal = "%s, and %d are in this room." % (line, len(r.members))
        self.L.news.tell(line, line if len(line) <= NEWS_MAX else "That game's rooms hold %d players" % most)
        return True

    def apart_line(self, r, apart, host):
        """(for the page, for the Saturn, whose helper is too old to play without that link or None)."""
        names = tuple(self.rooms.name_of(h, r) for h in apart)
        old = next((h for h in apart + (host,) if h in self.L.peers and not self.L.peers[h].xflags & X_VIA), None)
        return "%s and %s are not linked to each other" % names + (
            ", and %s's DreamPi or PC is too old for Per player without that" % self.rooms.name_of(old, r)
            if old else ""), \
            "%s and %s not linked" % names, old

    def apart(self, hids, host):
        """The first two of them whose helpers are not linked to each other and that the lockstep host cannot pass each
        other's pads to (it is one of them, or one of the three is too old), or None."""
        ps = [self.L.peers[h] for h in hids if h in self.L.peers and self.L.peers[h].members is not None]
        via = {p.hid for p in ps if p.xflags & X_VIA} if host not in self.L.peers or \
            self.L.peers[host].xflags & X_VIA else ()
        return next(((a.hid, b.hid) for a, b in itertools.combinations(ps, 2)
                     if b.hid not in a.members and a.hid not in b.members and
                     (host in (a.hid, b.hid) or a.hid not in via or b.hid not in via)), None)

    def note_gate(self, r):
        """Host, between games: who may not sit for its disc is said, to our player with what to do about it, and a
        countdown that loses a player stops: the host decides. True when something was said."""
        if r.playing:
            return False
        me, V = self.L.hid, self.L.versions
        gates = {h: why for h, why in ((h, V.gate(r, h)) for h in r.members) if why > 0}
        new = [h for h, why in gates.items() if r.gated.get(h) != why]
        r.gated = gates
        r.ready = [h for h in r.ready if not V.lacks(r, h)]
        if not new:
            return False
        if me in gates:
            gates = {me: gates[me]}    # nobody can sit: only what keeps the host is said (our own words come from tick)
        else:
            self.L.news.tell(*V.line(r, gates, True))
        if me not in gates or me in new:
            self.rooms.say(r, V.line(r, gates, False)[1], me_too=False)
        if r.count_end is not None and any(self.rooms.seating.in_game(r, h) for h in new):
            r.count_end = None
            log.info("room %08X: the countdown stops: the host decides", r.rid)
        return True

    def cannot_sit(self, r, hid, seat):
        """Host: (member, why) of whom a move to seat would put in a seat of the game that its disc does not allow."""
        used = self.rooms.seating.used(r) if r.game else 0
        there, old = r.seats[seat], r.seat_of(hid)
        for h, to, was in ((hid, seat, old), (there[0] if there else None, old, seat)):
            if h is not None and to is not None and to < used <= (used if was is None else was):
                why = self.L.versions.gate(r, h)
                if why:
                    return h, why
        return None

    def refuse_seat(self, r, who):
        h, why = who
        V = self.L.versions
        if h == self.L.hid:
            self.L.news.tell(*V.own_line(r, why))
        else:
            self.L.news.tell(*V.line(r, {h: why}, True))
            self.rooms.say(r, V.line(r, {h: why}, False)[1], me_too=False)
        self.rooms.changed(r, "no seat for %s: %s" % (self.rooms.name_of(h, r), V.line(r, {h: why}, False)[0]))
        return E_DISC

    def no_seat_for_us(self, r, seat):
        """A guest, before it asks: E_DISC, and our player told why, when its disc keeps it from that seat."""
        why = self.L.versions.gate(r, self.L.hid) if r.game and seat < self.rooms.seating.used(r) else 0
        if why:
            self.L.news.tell(*self.L.versions.own_line(r, why))
        return E_DISC if why else 0

    def say_gates(self, r, hids):
        """Host: why these are not in the start, to our player and the room."""
        V = self.L.versions
        gates = {h: V.gate(r, h) or G_OTHER for h in hids}
        self.rooms.say(r, V.line(r, gates, False)[1], me_too=False)
        self.L.news.tell(*V.line(r, gates, True))

    def unchecked(self, r):
        """{player in a seat of the game: G_WAIT} whose disc is not known yet; it ends (RoomVersions._late)."""
        return {s[0]: G_WAIT for s in r.seats[:self.rooms.seating.used(r)] if s and self.rooms.can_play(s[0]) and
                self.L.versions.gate(r, s[0]) == G_WAIT}

    def tell_gate(self, r):
        """Our player hears what keeps it from a seat; a room whose host's helper checks nobody is left."""
        V = self.L.versions
        if r is None or r.playing:
            return
        if V.host_too_old(r):
            return self.leave_old_host(r)
        why = V.gate(r, self.L.hid)
        key = (r.rid, r.game, why) if why > 0 else None
        if key and key != self.gate_told:
            self.L.news.tell(*V.own_line(r, why))
        self.gate_told = key

    def leave_old_host(self, r):
        line = self.L.versions.own_line(r, G_OLD_HOST)
        self.rooms.leave()
        self.L.news.tell(*line)


class RoomSeating:
    """Who sits where in a room we host: the seats its game uses, the wait line, and who moves up when a game is
    over."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    def room_seats(self, r):
        return ROOM_SEATS_MAX

    def used(self, r):
        return min(len(r.seats), game_seats(r.title, r.game)[0]) if r.game else len(r.seats)

    def places(self, r):
        """(the seats r's game uses, how many are taken), or (0, 0): no game, or a game of another host's not known
        here."""
        if not r.game or (r.host != self.L.hid and not seats_known(r.title, r.game)):
            return 0, 0
        used = self.used(r)
        return used, sum(1 for s in r.seats[:used] if s)

    def fill(self, r):
        """Members waiting for a seat (not watching by choice) take the open ones, in join order: a member with the
        game takes one the game uses, one without it a seat past them."""
        used = self.used(r)
        for h in r.members:
            if r.seat_of(h) is None and not r.detached(h):
                free = [i for i, s in enumerate(r.seats) if s is None]
                if not free:
                    return
                plays = [i for i in free if i < used]
                out = [i for i in free if i >= used]
                owner = not r.game or ((self.rooms.who_plays.has_game(h, r.game) or self.L.lists.due(h)) and
                                       self.L.versions.gate(r, h) == 0)
                r.seats[(plays or out)[0] if owner else (out or plays)[0]] = (h, 0)

    def seat_owners(self, r):
        """Members with the game who sit out, into the game's seats that are open or held by a member without it,
        when there are enough of those for all of them. Returns the moves as (helper id, seat)."""
        if not r.game:
            return []
        used = self.used(r)
        has = lambda h: self.rooms.who_plays.has_game(h, r.game)
        gate = lambda h: self.L.versions.gate(r, h)
        out = [h for h in r.members if has(h) and not r.detached(h) and
               (r.seat_of(h) is None or r.seat_of(h) >= used) and gate(h) == 0]
        free = [i for i in range(used) if r.seats[i] is None or not has(r.seats[i][0]) or gate(r.seats[i][0]) > 0]
        if not out or len(out) > len(free):
            return []
        moves = []
        for h, seat in zip(out, free):
            old, there = r.seat_of(h), r.seats[seat]
            r.seats[seat] = (h, 0)
            if old is not None:
                r.seats[old] = there
            elif there:
                spare = next((i for i in range(used, len(r.seats)) if r.seats[i] is None), None)
                if spare is not None:
                    r.seats[spare] = there
                else:
                    r.mflags[there[0]] = r.mflags.get(there[0], 0) | M_DETACHED
            moves.append((h, seat))
        return moves

    def in_game(self, r, h):
        s = r.seat_of(h)
        return s is not None and s < self.used(r)

    def sit_out(self, r):
        """Host, between games: a member who is not counted, or whose disc is not the room's, leaves the seats the game
        uses, and is seated again once it may be. True when anyone moved."""
        if not r.game or r.playing:
            return False
        used, out = self.used(r), {h for h in r.members if self.L.lists.no_games(h)}
        gates = {h: self.L.versions.gate(r, h) for h in r.members if h not in out}
        gated = {h for h, why in gates.items() if why > 0}
        moved = [s[0] for s in r.seats[:used] if s and s[0] in out | gated]
        for h in moved:
            r.seats[r.seat_of(h)] = None
            spare = next((i for i in range(used, len(r.seats)) if r.seats[i] is None), None)
            if spare is None:
                r.mflags[h] = r.mflags.get(h, 0) | M_DETACHED
                if h in gated:
                    r.benched.add(h)
            else:
                r.seats[spare] = (h, 0)
        others = [h for h in moved if h != self.L.hid and h in out]
        if others:
            self.L.news.tell(*self.rooms.who_plays.who_lacks(r, others, r.title, r.game))
        out |= gated | {h for h, why in gates.items() if why == G_WAIT and not self.in_game(r, h)}
        # its card answers now: once it is read
        out |= {h for h in r.sat_out if h in r.members and self.L.lists.due(h)}
        back, r.sat_out = r.sat_out - out, out
        for h in back & r.benched:
            r.benched.discard(h)
            r.mflags[h] = r.mflags.get(h, 0) & ~M_DETACHED
        return bool(self.seat_owners(r) if moved or back else ()) or bool(moved)

    def move(self, r, hid, seat):
        """Host: put hid in seat (swapping with whoever is there), or make it watch (seat None)."""
        old = r.seat_of(hid)
        r.benched.discard(hid)
        if seat is None:
            if old is not None:
                r.seats[old] = None
            r.mflags[hid] = r.mflags.get(hid, 0) | M_DETACHED
            self.fill(r)
            return
        there = r.seats[seat]
        r.seats[seat] = (hid, 0)
        r.mflags[hid] = r.mflags.get(hid, 0) & ~M_DETACHED
        if old is not None and old != seat:
            r.seats[old] = there
        elif there and there[0] != hid:
            r.mflags[there[0]] = r.mflags.get(there[0], 0) | M_DETACHED

    def resize(self, r, n):
        if n < len(r.seats):
            r.seats = r.seats[:n]
        else:
            r.seats += [None] * (n - len(r.seats))
        self.fill(r)

    def rotate(self, r):
        """Host, a game over with someone waiting: its players go to the back of the line in seat order, then
        the game's free seats, lowest first, go to whoever has waited longest (and has the game)."""
        used = self.used(r)
        for i in range(used):
            s = r.seats[i]
            if s:
                r.seats[i] = None
                r.mflags[s[0]] = r.mflags.get(s[0], 0) | M_DETACHED
                if s[0] not in r.line:
                    r.line.append(s[0])
        for i in range(used):
            h = next((h for h in r.line if h in r.members and (
                not r.game or (self.rooms.who_plays.has_game(h, r.game) and self.L.versions.gate(r, h) == 0))), None)
            if h is None:
                break
            if r.seats[i] is None:
                r.line.remove(h)
                self.move(r, h, i)
        self.fill(r)
        log.info("room %08X: next game %s; waiting: %s", r.rid, ", ".join(
            "P%d %s" % (i + 1, self.rooms.name_of(s[0], r)) for i, s in enumerate(r.seats[:used]) if s),
                 ", ".join(self.rooms.name_of(h, r) for h in r.line) or "nobody")

    def wait(self, r, hid, yes):
        """Host: hid joins (yes) or leaves the wait line; a member in a game seat cannot wait."""
        if yes == (hid in r.line):
            return 0
        if yes:
            if self.in_game(r, hid):
                return E_SEAT
            r.line.append(hid)
        else:
            r.line.remove(hid)
        self.rooms.changed(r, "%s %s" % (self.rooms.name_of(hid, r), "waits to play" if yes else "stops waiting"))
        return 0


class StartLoading:
    """Where each console of a room's start is: on the disc, still loading it, hung up, or on a disc that doesn't say
    which it is."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    @staticmethod
    def included(st):
        return [h for h in st["plays"] if h] + list(st["watchers"])

    def ready(self, h, st, since=None):
        """That console is in the start's game's switchboard (or already in the session). since: when the start was."""
        L = self.L
        if h == L.hid:
            if L.ls is not None and L.ls.sid == st["sid"]:
                return True
            return L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == st["game"]
        p = L.peers.get(h)
        if p is None or p.state != "linked" or p.sess is None or p.game != st["game"]:
            return False
        # playing counts only when it went in after this start: else it is still in the last game
        return p.where == W_SWITCHBOARD or (p.where == W_PLAYING and None not in (p.play_t, since) and
                                            p.play_t >= since)

    def still_loading(self, h):
        """That console's helper says it is loading a disc (its Saturn said LOADING and has not said HELLO)."""
        if h == self.L.hid:
            return bool(self.L.presence.loading)
        p = self.L.peers.get(h)
        return p is not None and p.state == "linked" and bool(p.lflags & L_LOADING)

    def hung_up(self, h):
        """That console cannot be on its way: its helper is not linked, or its Saturn is off the line and loads no
        disc."""
        if self.still_loading(h):
            return False
        if h == self.L.hid:
            return self.L.presence.where() == W_AWAY
        p = self.L.peers.get(h)
        return p is None or p.state != "linked" or p.where == W_AWAY or self.rooms.reconnecting(h)

    def silent(self, h, r):
        """On the disc of a listed game, or in the game, and that disc has not said which it is."""
        V, game = self.L.versions, r.start["game"]
        return bool(V.rows(game)) and self.ready(h, r.start, r.start_t) and V.sent(h, game) is None

    def missing(self, r):
        st = r.start
        return [h for h in self.included(st) if not self.ready(h, st, r.start_t) or
                self.silent(h, r)] if st else []


class HostStart:
    """The start of a room's game, by its host: who plays, the countdown, everybody's disc loading, the question when
    one doesn't, the game running and its end."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    def press(self):
        """Host: every seated console with the game (and, in a lockstep game, every watcher) loads it and goes in.
        It counts down START_COUNT_S first, whoever hosts (every member's STATE seconds and the page show it; a pings
        client's ROOM the ms left); the load starts when it ends (tick), the host's cancel (DEC_CANCEL) clears it.
        Pressed again: it stands."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        if r.count_end is not None:
            return 0, r.count_n                         # pressed again: the countdown stands
        return self.begin(r, START_COUNT_S > 0)

    def begin(self, r, count=False):
        if not r.game:
            return E_NO_GAME, 0
        if r.phase in (PH_LOADING, PH_WAITING):
            return self._pressed_again(r)
        if r.playing:
            return E_PLAYING, 0
        if self.rooms.seating.sit_out(r):
            self.rooms.changed(r)
        used, kind, pad, delay = game_seats(r.title, r.game)
        lack, line, short = self.rooms.who_plays.start_lacking(r, count)
        if lack:
            r.count_end = None
            self.rooms.say(r, short, me_too=False)
            self.L.news.tell(line, short)
            self.rooms.changed(r, "start refused: " + line)
            return E_NOT_IN_GAME, lack
        plays = [s[0] if s and self.rooms.can_play(s[0]) else None for s in r.seats[:used]]
        while kind == K_LOCKSTEP and len(plays) > 1 and plays[-1] is None:
            plays.pop()                 # the pads past the last seated player are not plugged in
        players = [h for h in plays if h]
        # every other member with the game runs it too (seated past the game's ports or watching), so the host can
        # seat it while it plays
        watchers = [h for h in r.members if kind == K_LOCKSTEP and h not in players and self.rooms.can_play(h) and
                    self.rooms.who_plays.has_game(h, r.game) and self.L.versions.gate(r, h) == 0]
        if (kind == K_RELAY and len(players) != 2) or not players or len(set(players) | set(watchers)) < 2:
            return E_NOBODY, 0      # a host alone waits for someone
        me = self.L.hid
        lshost = me if me in players or me in watchers else players[0]
        why = ""                        # why Per player, the game's default, cannot run
        if kind == K_LOCKSTEP and r.dmode == DM_EDGE:
            old = [h for h in players + watchers if h in self.L.peers and self.L.peers[h].ver < PER_PLAYER_VERSION]
            apart = None if old else self.rooms.who_plays.apart(players + watchers, lshost)
            if self.rooms.game_settings.may_fall_back(r):
                why = "%s needs an update" % self.rooms.name_of(old[0], r) if old else \
                    self.rooms.who_plays.apart_line(r, apart, lshost)[0] if apart else ""
                old = apart = None
            if old:
                names = [self.rooms.name_of(h, r) for h in old]
                self.rooms.refusal = "%s DreamPi or PC %s too old for Per player: update %s, or pick another delay " \
                                     "choice" % (
                    " and ".join(n + "'s" for n in names), *(("is", "it") if len(old) == 1 else ("are", "them")))
                self.rooms.say(r, _old_lines(names[0])[1], me_too=False)
                self.L.news.tell(self.rooms.refusal, r.news[1])
                self.rooms.changed(r, "the start is refused: " + self.rooms.refusal)
                return E_OLD_HELPER, 0
            if apart:
                line, short, old = self.rooms.who_plays.apart_line(r, apart, lshost)
                self.rooms.refusal = "%s: %swait a few seconds, or pick another delay choice" % (
                    line, "update it, " if old else "")
                self.rooms.say(r, short, me_too=False)
                self.L.news.tell(self.rooms.refusal, r.news[1])
                self.rooms.changed(r, "the start is refused: " + self.rooms.refusal)
                return E_NOT_LINKED, 0
        if count or self.rooms.who_plays.unchecked(r):
            r.count_end, r.count_n, r.count_late = self.L.clock() + START_COUNT_S, len(players), False
            self.rooms.say(r, "Starting in %.0f s" % START_COUNT_S)     # a disc that shows no idle seconds reads this
            self.rooms.changed(r, "the start counts down %.0f s" % START_COUNT_S)
            return 0, len(players)
        r.count_end = None
        if why:
            self.rooms.game_settings.fall_back(r, why)
        r.stamp += 1
        r.start = dict(stamp=r.stamp, sid=struct.unpack(">I", os.urandom(4))[0] | 1, game=r.game, kind=kind,
                       delay=delay, pad=pad, lshost=lshost,
                       plays=plays, watchers=watchers, go=False, dmode=r.dmode)
        self.L.versions.begin(r.start)
        now = self.L.clock()
        r.start.update(start_watch(now + START_LOAD_S))
        r.phase, r.playing, r.start_t, r.over_since = PH_LOADING, True, now, None
        r.ready = []                    # said for this game: the next one is asked afresh
        r.deadline, r.expires = now + START_LOAD_S, now + START_EXPIRE_S
        left = [h for h in r.members if h not in plays and h not in watchers]
        lack = [h for h in left if not self.rooms.who_plays.has_game(h, r.game)]
        r.gated = {h: why for h, why in ((h, self.L.versions.gate(r, h)) for h in left if h not in lack) if why > 0}
        if lack or r.gated:
            line, short = self.rooms.who_plays.who_lacks(r, lack, r.title or "the game", r.game) if lack else \
                self.L.versions.line(r, r.gated, True)
            self.rooms.say(r, short, me_too=False)
            self.L.news.tell(line, short)
        self.rooms.changed(r, "start %08X %s: %d playing, %d watching%s" % (
            r.game, r.title, len(players), len(watchers),
            "; left out: " + ", ".join(self.rooms.name_of(h, r) for h in left) if left else ""))
        self.rooms.our_start.follow(r)
        return 0, len(players)

    def _pressed_again(self, r):
        """Start while a start stands. Its game's disc asks the host about who is missing; Aether's menu has only Start."""
        n, missing = sum(1 for h in r.start["plays"] if h), self.rooms.start_loading.missing(r)
        if r.phase == PH_WAITING and self.L.local["title"] == AETHER_TITLE:
            if self.L.hid in missing:
                self.cancel(r, "the host starts again")
                return self.press()
            self.decide(DEC_GO)
        elif missing:
            line = "Waiting for %s to load" % ", ".join(self.rooms.name_of(h, r) for h in missing)
            self.L.news.tell(line, line if len(line) <= NEWS_MAX else "Waiting for %d players to load" % len(missing))
        return 0, n

    def host_left(self, r):
        """The countdown is over and our Saturn has said goodbye: nobody would answer for this start."""
        saturn = self.L.presence
        if not saturn.said_bye or saturn.here or saturn.returning:
            return False
        r.count_end = None
        self.rooms.say(r, "The start stopped: %s is away" % self.rooms.name_of(self.L.hid, r))
        self.rooms.changed(r, "the countdown ended: our Saturn has hung up")
        return True

    def decide(self, what):
        """Host, while the start waits for consoles that did not load: start without them, wait, or cancel. Arg: how
        many were missing. Pressed when no start stands: nothing happens."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        if r.count_end is not None and what == DEC_CANCEL:   # the countdown: it stops, nothing loads
            return self.stop_count(r)
        if r.phase not in (PH_LOADING, PH_WAITING) or not r.start:
            return 0, 0
        missing = self.rooms.start_loading.missing(r)
        names = ", ".join(self.rooms.name_of(h, r) for h in missing) or "nobody"
        if what == DEC_GO:
            silent = [h for h in missing if self.rooms.start_loading.silent(h, r)]
            if r.start["lshost"] in silent:
                self.rooms.say(r, self.L.versions.line(r, {r.start["lshost"]: G_SILENT}, False)[1])
                self.cancel(r, "the lockstep host's disc did not say which it is")
                return 0, len(missing)
            if silent:
                self._drop_silent(r, silent)
            r.start["go"] = True
            r.phase = PH_LOADING
            self.rooms.our_start.sync(r.start)
            self.rooms.changed(r, "the host starts without %s" % names)
        elif what == DEC_WAIT:
            r.phase, r.deadline = PH_LOADING, self.L.clock() + START_LOAD_S
            r.start["ask_t"] = r.deadline
            self.rooms.changed(r, "the host waits %.0f s more for %s" % (START_LOAD_S, names))
        elif what == DEC_CANCEL:
            self.say_cancelled(r)
            self.cancel(r, "the host cancelled it")
        else:
            return E_BAD_BODY, 0
        return 0, len(missing)

    def cannot_load(self, r, hid, stamp):
        """Host: that console says it cannot load the start's game. Nobody left to play with: the start is over, else the
        host is asked now."""
        st = r.start
        if r.phase not in (PH_LOADING, PH_WAITING) or not st or st.get("go") or st["stamp"] & 0xFF != stamp or \
                hid in st["failed"] or hid not in self.rooms.start_loading.included(st):
            return
        st["failed"].append(hid)
        name = self.rooms.name_of(hid, r)
        line = "%s can't load %s" % (name, r.title or "the game")
        short = line if len(line) <= NEWS_DISC else "%s can't load the game" % name
        self.rooms.say(r, short, me_too=False)
        self.L.news.tell(line, short)
        left = [h for h in self.rooms.start_loading.included(st) if h not in st["failed"]]
        if st["kind"] != K_LOCKSTEP or len(left) < 2 or st["lshost"] not in left or not set(left) & set(st["plays"]):
            self.cancel(r, line)
        else:
            self.set_phase(r, PH_WAITING, line + "; the host decides")
            self.rooms.changed(r)

    def say_cancelled(self, r):
        self.rooms.say(r, "%s cancelled the start" % self.rooms.name_of(self.L.hid), me_too=False)
        self.L.news.tell("Start cancelled")       # else our own "Starting in" stands until NEWS_S

    def stop_count(self, r):
        r.count_end = None
        self.say_cancelled(r)
        self.rooms.changed(r, "the host cancelled the countdown")
        return 0, 0

    def countdown(self):
        """Seconds our room's start has left (to the load while the host's Start counts down, to the host's question
        while loading, to its lapse while the host decides); while it plays without us, until our side of a relay game
        gives up waiting for it; or None."""
        r = self.rooms.room()
        pt = self.L.relay.patch
        if r is not None and r.phase == PH_PLAYING and pt is not None and pt.held_since is not None:
            return max(0, int(pt.held_since + HELD_S - self.L.clock() + 0.999))
        if r is not None and r.phase == PH_IDLE and r.count_end is not None:
            return max(0, int(r.count_end - self.L.clock() + 0.999))
        if r is None or r.phase not in (PH_LOADING, PH_WAITING):
            return None
        t = r.deadline if r.phase == PH_LOADING and not (r.start and r.start.get("go")) else r.expires
        return None if t is None else max(0, int(t - self.L.clock() + 0.999))

    def step(self, r, now):
        """Host: the start's phase from where its consoles are. True when it changed."""
        st = r.start
        if r.phase in (PH_LOADING, PH_WAITING):
            if st is None:
                return self.set_phase(r, PH_IDLE, "no start")
            if self._runs(r):
                return self.set_phase(r, PH_PLAYING, "playing %s" % r.title)
            if r.expires is not None and now >= r.expires:
                self.rooms.say(r, "The start was cancelled: not everyone loaded")
                self.cancel(r, "not everyone loaded in %.0f s" % START_EXPIRE_S, send=False)
                return True
            if self._check_discs(r):
                self.rooms.changed(r)
                return False
            missing = self.rooms.start_loading.missing(r)
            asks = r.phase == PH_LOADING and not st.get("go") and r.deadline is not None
            mute = []
            if asks:
                silent = [h for h in missing if self.rooms.start_loading.silent(h, r)]
                self._save_time(r, now, silent)
                mute = self._mute(r, now, silent)
                out = [h for h in mute if h in st["watchers"] and h != st["lshost"]]
                if out:
                    self._drop_silent(r, out)
                    self.rooms.changed(r, "watchers whose disc did not say which it is are left out")
                    return False
            if asks and missing and (now >= r.deadline or (now >= st["ask_t"] and (
                    mute or any(map(self.rooms.start_loading.hung_up, missing))))):
                slow = [h for h in missing if self.rooms.start_loading.still_loading(h)]
                if mute:
                    self.rooms.say(r, self.L.versions.line(r, {h: G_SILENT for h in mute}, False)[1])
                elif slow:
                    self.rooms.say(r,
                                   "%s still loading - seat held" % ", ".join(self.rooms.name_of(h, r) for h in slow))
                return self.set_phase(r, PH_WAITING, "not loaded after %.0f s: %s; the host decides" % (
                    now - r.start_t, ", ".join(self.rooms.name_of(h, r) for h in missing)))
        elif r.phase == PH_PLAYING:
            live = self._runs(r) if st and st["kind"] == K_LOCKSTEP else (st is not None and self._still_playing(r))
            if live:
                r.over_since = None
                return False
            if r.over_since is None:
                r.over_since = now
            if now - r.over_since >= ROOM_OVER_S or (st and st["lshost"] == self.L.hid):
                self.set_phase(r, PH_IDLE, "its game is over")
                self.rooms.say(r, "The game is over - back to the room")
                if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
                    self.rooms.our_start.end("the game is over")
                return True
        return False

    def set_phase(self, r, phase, why):
        over = r.phase == PH_PLAYING and phase == PH_IDLE
        r.phase, r.playing = phase, phase != PH_IDLE
        if phase == PH_IDLE:
            r.deadline = r.expires = None
        log.info("room %08X: %s", r.rid, why)
        if over and r.line:
            self.rooms.seating.rotate(r)
        return True

    def cancel(self, r, why, send=True):
        r.phase, r.playing, r.deadline, r.expires = PH_IDLE, False, None, None
        r.count_end = None
        if r.start:
            r.start["go"] = False
        if send:
            self.rooms.changed(r, "start cancelled: " + why)
        else:
            log.info("room %08X: start cancelled: %s", r.rid, why)
        if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
            self.rooms.our_start.end("the start was cancelled: " + why, back=True)

    def _check_discs(self, r):
        """Host, a listed game's discs loading: what each console's disc sent, against its report and the others'. A
        player's that differs ends the start, a watcher's leaves it. True when either happened."""
        st, V, game = r.start, self.L.versions, r.start["game"]
        if not V.rows(game):
            return False
        first = [r.host, st["lshost"]]
        started = sorted(self.rooms.start_loading.included(st), key=lambda h: h not in first)
        sent = [(h, V.sent(h, game)) for h in started if self.rooms.start_loading.ready(h, st, r.start_t)]
        sent = [(h, pair) for h, pair in sent if pair]
        odd = [h for h, pair in sent if pair != sent[0][1] or V.claims.get(h) not in (None, pair)]
        if not odd:
            return False
        for h, pair in sent:
            if V.claims.get(h) not in (None, pair):
                V.wrong[(h, game)] = V.claims[h]
            V.loaded[(h, game)] = pair
        log.warning("room %08X start %d %08X %s: NOT THE SAME DISC: %s", r.rid, st["stamp"], game, r.title, ", ".join(
            "%s disc %08X build %08X%s" % ((self.rooms.name_of(h, r),) + pair + (
                " (reported as disc %08X build %08X)" % V.claims[h] if V.claims.get(h) not in (None, pair) else "",))
            for h, pair in sent))
        ls = self.L.ls
        if set(odd) <= set(st["watchers"]) - {st["lshost"]} or (ls is not None and ls.sid == st["sid"]):
            self._drop(r, odd)
            self.rooms.who_plays.say_gates(r, odd)
        else:
            self.cancel(r, "the discs are not the same", send=False)
            if not self.rooms.who_plays.note_gate(r):
                self.rooms.who_plays.say_gates(r, odd)
        return True

    def _save_time(self, r, now, silent=()):
        """Host: the question waits for the shared save too, once a start, and the room hears why past START_LOAD_S.
        A room's host that is not the lockstep host is in no session: the size never reaches it."""
        st, L = r.start, self.L
        if st["kind"] != K_LOCKSTEP or st["lshost"] != L.hid or L.local["game"] != st["game"]:
            return
        if L.save_total and not st["save_s"]:
            st["save_s"] = 2 * L.save_total / START_SAVE_BPS
            r.deadline += st["save_s"]
            self.rooms.changed(r, "the shared save is %d bytes: the host is asked %.0f s later" % (
                L.save_total, st["save_s"]))
        moving = not silent and (L.save_due or (L.ls is not None and L.ls.sid == st["sid"]))   # a disc's line wins
        if st["ask_t"] <= now < r.deadline and moving and not st["save_said"] and not self.L.news.now()[0]:
            st["save_said"] = True
            self.rooms.say(r, "Sending %s's save" % self.rooms.name_of(L.hid, r))
            self.rooms.changed(r)

    def _mute(self, r, now, silent):
        """Host: those of silent it asks about. They have been on the disc PICK_WAIT_S, or the question is due anyway; a
        save's time is not for them."""
        seen = r.start["silent"] = {h: r.start["silent"].get(h, now) for h in silent}
        return [h for h in silent if now >= r.deadline or (now >= r.start["ask_t"] and now - seen[h] >= PICK_WAIT_S)]

    def _drop(self, r, hids):
        """Host: they leave the start that is loading; their helpers take their consoles back to the room."""
        st = r.start
        st["plays"] = [h if h not in hids else None for h in st["plays"]]
        st["watchers"] = [h for h in st["watchers"] if h not in hids]
        self.rooms.our_start.sync(st)
        if self.L.hid in hids:
            self.rooms.our_start.end("our disc is not the others'", back=True)

    def _drop_silent(self, r, hids):
        gates = {h: G_SILENT for h in hids}
        self._drop(r, hids)
        self.rooms.say(r, self.L.versions.line(r, gates, False)[1])

    def _runs(self, r):
        """The room's game runs: its lockstep host's Saturn is in the session; a relay game: either seat plays it."""
        st, L = r.start, self.L
        if st is None:
            return False
        if st["kind"] != K_LOCKSTEP:
            for h in [x for x in st["plays"] if x]:
                if h == L.hid:
                    if L.relay.patch is not None and L.relay.patch.active and L.relay.patch.game == st["game"]:
                        return True
                    continue
                p = L.peers.get(h)
                if p is not None and p.state == "linked" and p.where == W_PLAYING and p.game == st["game"]:
                    return True
            return False
        h = st["lshost"]
        if h == L.hid:
            return bool(L.ls is not None and L.ls.sid == st["sid"] and L.ls.active)
        p = L.peers.get(h)
        return p is not None and p.state == "linked" and p.where == W_PLAYING and p.game == st["game"]

    def _still_playing(self, r):
        st = r.start
        for h in [x for x in st["plays"] if x] + st["watchers"]:
            if h == self.L.hid:
                where, game = self.L.local["where"], self.L.local["game"]
                loading = self.L.presence.loading
            else:
                p = self.L.peers.get(h)
                if p is None or p.state != "linked":
                    continue
                where, game, loading = p.where, p.game, bool(p.lflags & L_LOADING)
            # a game disc's switchboard that is the lobby panel is back in the lobby, not in the game
            if where == W_PLAYING or loading or (where == W_SWITCHBOARD and game == st["game"] and
                                                 not self.rooms.rooms_client(h)):
                return True
        return False

    def busy(self, r):
        return E_STARTING if r.phase in (PH_LOADING, PH_WAITING) else E_PLAYING if r.phase == PH_PLAYING else 0


class OurStart:
    """Our own console's part in its room's game: it goes in with a start, follows its changes, and comes out at its
    end, by the host's word, or for another game."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.done = {}                  # rid -> the start stamp we acted on
        self.mate = None                # the other seat of a relay game this room started
        self.current = None                 # (rid, stamp, game, sid): the start we are in, until it ends here
        self.switching = None           # (rid, game): we host it and every console is leaving its game for this one
        self.on_start = lambda game: None
        self.on_unstart = lambda game: None

    def follow(self, r):
        st = r.start
        if not st or r.phase not in (PH_LOADING, PH_WAITING) or self.done.get(r.rid) == st["stamp"]:
            return
        me = self.L.hid
        if me in self.rooms.start_loading.included(st) and self.L.hid != r.host:
            old = self.L.versions.host_too_old(r)
            if old:
                return self.rooms.who_plays.leave_old_host(r)
            if old is None:
                return                  # nothing loads yet: its next D_ROOM is looked at again
        self.done[r.rid] = st["stamp"]
        if me in self.rooms.start_loading.included(st) and self.L.versions.lacks(r, me):    # its host does not know the need
            self.L.news.tell(*self.L.versions.own_line(r, G_RAM4))
            self.rooms.messages.ask(r, RQ_CANNOT, st["stamp"] & 0xFF)
            return
        if me not in st["plays"] and me not in st["watchers"]:
            self.L.lists.end_wait(me)
            if me in r.members and self.rooms.who_plays.why_me():
                self.L.news.tell(self.rooms.who_plays.why_me())
            elif me in r.members and not self.rooms.who_plays.has_game(me, st["game"]):
                self.L.news.tell(*self.L.versions._fit(*self.rooms.who_plays.our_lack(r)))
            return
        if self.current:
            self.end("a new start")
        self.L.versions.starting(st["game"])
        self.current = (r.rid, st["stamp"], st["game"], st["sid"])
        L = self.L
        now = L.clock()
        L.partner.want_t = max(L.partner.want_t, L.partner.want_done_t) + 1
        L.partner.want, L.partner.want_until, L.partner.want_launch, L.partner.want_picked = st["game"], now + WANT_S, False, True
        if st["kind"] == K_RELAY:
            self.mate = next((h for h in st["plays"] if h and h != me), None)
        else:
            if L.ls is None:
                L.ls = Lockstep(L)
            L.ls.session_start.configure(dict(st, t=now, dmode=r.dmode, fix=r.fix))
        seat = st["plays"].index(me) if me in st["plays"] else None
        log.info("room %08X starts %08X %s: %s", r.rid, st["game"], r.title,
                 "P%d of %d" % (seat + 1, len(st["plays"])) if seat is not None else "watching")
        L.discs.begin(r.rid, st["stamp"], st["game"], r.title,
                      [("P%d" % (i + 1), h) for i, h in enumerate(st["plays"]) if h] +
                      [("watching", h) for h in st["watchers"]])
        L.partner.update_ready()
        L._info_all()
        self.on_start(st["game"])

    def end(self, why, back=False):
        """Our part in the room's start ends: no pending START, session, pick or load is left to fire later. back: a
        console already on a listed game's disc returns to the room."""
        cur, self.current = self.current, None
        self.L.versions.claim = None
        if not cur:
            return
        rid, stamp, game, sid = cur
        L = self.L
        log.info("room %08X: start %d ends here: %s", rid, stamp, why)
        L.discs.end()
        if L.ls is not None:
            if L.ls.rcfg is not None and L.ls.rcfg["sid"] == sid:
                L.ls.rcfg = None
            if L.ls.sid == sid:
                L.ls.leaving.on_release(why)
        if L.relay.patch is not None and not L.relay.patch.active and L.relay.patch.game == game:
            L.relay.end(why)
        if L.partner.want == game:
            L.partner.used_up()
            L.partner.update_ready()
            L._info_all()
        self.mate = None
        self.on_unstart(game)
        if back and (L.has_menu() or L.versions.rows(game) and not L.rooms_client):     # a Lite disc's own screen is the room
            L.start_cancelled(game, why)

    def cannot_load(self):
        """Our Saturn cannot load the start's game: the room's host hears it."""
        r = self.rooms.room()
        if r is None or not self.current or self.current[0] != r.rid:
            return
        stamp = self.current[1] & 0xFF
        if r.host == self.L.hid:
            self.rooms.host_start.cannot_load(r, r.host, stamp)
        else:
            self.rooms.messages.ask(r, RQ_CANNOT, stamp)

    def came_back(self):
        """Our Saturn went to load the start's game and is on Aether's menu again, which asks its player nothing: a start
        of our room ends."""
        r = self.rooms.room()
        if r is not None and r.host == self.L.hid and r.phase in (PH_LOADING, PH_WAITING) and \
                self.current and self.current[:2] == (r.rid, r.start["stamp"]):
            self.rooms.say(r, "%s's disc did not load" % self.rooms.name_of(r.host, r))
            self.rooms.host_start.cancel(r, "our Saturn came back without the game")

    def sync(self, st):
        """The lockstep session a start set up follows the start's changes (a member left, the host said go)."""
        ls = self.L.ls
        if st and ls is not None and ls.rcfg is not None and ls.rcfg["sid"] == st["sid"]:
            ls.rcfg.update(plays=list(st["plays"]), watchers=list(st["watchers"]), go=bool(st.get("go")))

    def end_here(self, st, why):
        """The room's game ends on this console: its lockstep session or relay, and any start still pending."""
        L = self.L
        if st:
            if L.ls is not None and L.ls.sid is not None and L.ls.sid == st["sid"]:
                L.ls.leaving.back_to_room()             # our console is sent back, never left waiting in the game
                L.ls.leaving.on_release(why)
            elif st["kind"] != K_LOCKSTEP and L.relay.patch is not None and L.relay.patch.game == st["game"]:
                L.relay.end(why)
        if self.current and st and self.current[1] == st["stamp"]:
            self.end(why)

    def on_session_end(self, sid, why, news=None):
        """Our lockstep session ended: in a room we host, that game is over (or its start is). news: nobody played it
        any more, as the room is told."""
        r = self.rooms.room()
        if r is None or r.host != self.L.hid or not r.start or r.start["sid"] != sid:
            return
        if r.phase == PH_PLAYING:
            self.rooms.host_start.set_phase(r, PH_IDLE, "its game is over (%s)" % why)
            if news:
                self.rooms.say(r, news)
            elif not (self.switching and self.switching[0] == r.rid):
                self.rooms.say(r, "%s ended the game - back to the room" % self.rooms.name_of(self.L.hid), me_too=False)
            self.rooms.changed(r)
            if self.current and self.current[0] == r.rid:
                self.end("the game is over")
        elif r.phase in (PH_LOADING, PH_WAITING):
            if news:
                self.rooms.say(r, "The start stopped: nobody to play")
            self.rooms.host_start.cancel(r, why)

    def end_game(self):
        """Host: the room's game ends for everyone (a start that is loading, or counting down, is cancelled); they are
        back in the room."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        self.switching = None
        if r.count_end is not None and r.phase == PH_IDLE:  # an older disc's way to cancel: it has no DECIDE when idle
            return self.rooms.host_start.stop_count(r)
        name = self.rooms.name_of(self.L.hid)
        if r.phase in (PH_LOADING, PH_WAITING):
            self.rooms.host_start.say_cancelled(r)
            self.rooms.host_start.cancel(r, "the host cancelled it")
            return 0, 0
        if r.phase != PH_PLAYING:
            return 0, 0
        st = r.start
        r.ended = st["stamp"] if st else 0
        self.rooms.say(r, "%s ended the game - back to the room" % name, me_too=False)
        self.rooms.host_start.set_phase(r, PH_IDLE, "the host ended the game")
        self.rooms.changed(r)
        self.end_here(st, "the host ended the game")
        for _ in range(2):
            self.rooms.messages.send(r)
        return 0, 0

    def switch(self, game=0):
        """Host: every console in the room leaves its game and starts game (0: the room's game again). A lockstep game
        this helper hosts stops every console at one frame first; a relay game ends for everyone first."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        game = game or r.game
        if not game:
            return E_NO_GAME, 0
        L, st = self.L, r.start
        name = self.rooms.name_of(L.hid)
        title = r.title if game == r.game else (self.rooms.title_of(game) or L.view.title_for(game))
        lack, line, short = (self.rooms.who_plays.start_lacking(r, START_COUNT_S > 0) if game == r.game else
                             self.rooms.who_plays.lacking(r, game, title or "that game"))
        if lack:
            self.L.news.tell(line, short)
            return E_NOT_IN_GAME, lack
        if game != r.game and self.rooms.who_plays.too_many(r, game, title or ""):
            return E_TOO_MANY, 0
        what = "restarts %s" % (title or "the game") if game == r.game else "switches everyone to %s" % (
            title or "%08X" % game)
        if r.phase == PH_PLAYING and st:
            ls = L.ls
            if st["kind"] == K_LOCKSTEP and ls is not None and ls.sid == st["sid"] and ls.host and ls.relay:
                if self.switching and self.switching[0] == r.rid:
                    self.switching = (r.rid, game)
                    ls.leaving.stop_all(game, lambda rid=r.rid: self._switch_go(rid))
                    return 0, 0
                self.switching = (r.rid, game)
                self.rooms.say(r, "%s %s" % (name, what), me_too=False)
                self.rooms.changed(r, "the host %s" % what)
                ls.leaving.stop_all(game, lambda rid=r.rid: self._switch_go(rid))
                return 0, 0
            self.end_game()
            self.rooms.say(r, "%s %s" % (name, what), me_too=False)
        elif r.phase in (PH_LOADING, PH_WAITING):
            self.rooms.say(r, "%s %s" % (name, what), me_too=False)
            self.rooms.host_start.cancel(r, "the host switches the game")
        self.switching = (r.rid, game)
        return self._switch_go(r.rid)

    def _switch_go(self, rid):
        """The switch's start: the room's game, then a start as the host's Start press makes."""
        sw, self.switching = self.switching, None
        r = self.rooms.room()
        if not sw or sw[0] != rid or r is None or r.rid != rid or r.host != self.L.hid:
            return E_NO_ROOM, 0
        if r.phase != PH_IDLE:
            self.rooms.host_start.set_phase(r, PH_IDLE, "the switch's game is over")
        if sw[1] != r.game:
            err, _ = self.rooms.set_game(sw[1])
            if err:
                return err, 0
        err, n = self.rooms.host_start.press()
        if err:
            log.info("room %08X: the switch to %08X did not start (error %d)", rid, sw[1], err)
        return err, n


class LivePorts:
    """A room's seats changed while its game plays: a player gets another's port, every console's game taking it at one
    frame."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    def now(self, r):
        """While the room's lockstep game plays: (its start, the ports it has, the ports with no pad plugged in, the
        members whose consoles run it)."""
        st = r.start
        if r.phase != PH_PLAYING or not st or st["kind"] != K_LOCKSTEP:
            return None
        ls = self.L.ls
        if ls is not None and ls.sid == st["sid"] and ls.relay is not None:
            off = set(ls.relay.absent)
            ingame = {h for i, h in enumerate(ls.srcs) if h and i not in ls.relay.dead}
        else:
            off = {i for i, h in enumerate(st["plays"]) if h is None}
            ingame = set(self.rooms.start_loading.included(st))
        return st, len(st["plays"]), off, ingame

    def _hids(self, r, n, off):
        return [r.seats[p][0] if p < len(r.seats) and r.seats[p] and p not in off else None for p in range(n)]

    def move(self, r, hid, seat, live):
        """Host, while the room's lockstep game plays: the move (or swap, or watch) and the ports it changes, which
        every console's game takes at the same frame."""
        st, n, off, ingame = live
        if seat is not None and seat < n and seat in off:
            return E_PORT_OFF, 0
        saved = (list(r.seats), dict(r.mflags))
        before = self._hids(r, n, off)
        self.rooms.seating.move(r, hid, seat)
        after = self._hids(r, n, off)
        if any(h is not None and h not in ingame and h != before[p] for p, h in enumerate(after)):
            r.seats, r.mflags = saved
            return E_NOT_IN_GAME, 0
        ls = self.L.ls
        if st["lshost"] == self.L.hid and ls is not None and ls.sid == st["sid"] and ls.relay is not None:
            for h in [h for h in after if h is not None and h not in before]:
                why = ls.live_seats.port_wait(h)
                if why:
                    r.seats, r.mflags = saved
                    self.rooms.refusal = "%s's game is %s: no port for it now." % (self.rooms.name_of(h, r), why)
                    self.rooms.say(r, "%s's game is %s" % (self.rooms.name_of(h, r), why))
                    self.rooms.changed(r)
                    return E_NOT_READY, 0
        r.requests.pop(hid, None)
        moves = []
        for h in set(x for x in before + after if x):
            a, b = (after.index(h) if h in after else None), (before.index(h) if h in before else None)
            if a != b:
                moves.append((n if a is None else a,
                              "%s %s" % (self.rooms.name_of(h, r), "out" if a is None else "to P%d" % (a + 1))))
        if moves:
            self._send(st, after)
            self.rooms.say(r, "Now: " + ", ".join(t for _, t in sorted(moves)))
        self.rooms.changed(r,
                           "live: %s %s" % (self.rooms.name_of(hid, r),
                                            "to P%d" % (seat + 1) if seat is not None else "watches"))
        return 0, 0

    def _send(self, st, hids):
        L = self.L
        if st["lshost"] == L.hid:
            if L.ls is not None and L.ls.sid == st["sid"]:
                L.ls.live_seats.seat_ports(hids)
            return
        p = L.peers.get(st["lshost"])
        if p is not None and p.sess:
            body = struct.pack(">IB", st["sid"], len(hids)) + b"".join(h or NO_HID for h in hids)
            for _ in range(3):
                L._send(D_LS_SEAT, body, p)


class RoomMessages:
    """A room between helpers: its host sends it to everybody (D_ROOM), its members ask the host (D_ROOM_REQ), who may
    refuse (D_ROOM_NO). Whose word counts when a host leaves is decided here."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.next_send = 0.0
        self.joining = None             # (rid, until): the room we asked to join or just joined; no other may take us
        self.asked_until = {}                # helper id -> until when its D_ROOM_NO answers a request of ours

    def send(self, r, to=None):
        body = room_pack(r, self.L.clock())
        self.L.versions.send(self.L.clock(), to, again=True)    # first: a guest judges the room's game by it
        for p in ([to] if to else self.L.peers.values()):
            if p.state == "linked" and p.sess and p.ver >= ROOMS_HELPER_VERSION:
                self.L._send(D_ROOM, body, p)
        if to is None:
            self.next_send = self.L.clock() + ROOM_S

    def on_request(self, p, body):
        if len(body) < 6:
            return
        rid, op, a = struct.unpack(">IBB", body[:6])
        r = self.rooms.by_id.get(rid)
        if r is None or r.host != self.L.hid or r.closed:
            if op != RQ_LEAVE:
                self._refuse(p, rid, op, E_NO_ROOM)
            return
        if op == RQ_ASK:
            if self.L.clock() - p.room_told >= LEAVE_AGAIN_S:
                p.room_told = self.L.clock()
                self.send(r, to=p)
            return
        if op in (RQ_JOIN, RQ_LEAVE):
            if p.room_ctr is not None and p.room_ctr[0] == rid and p.rx_ctr < p.room_ctr[1]:
                return                  # sent before the join or leave we already took: what its player did last stands
            p.room_ctr = (rid, p.rx_ctr)
        member = p.hid in r.members
        self.L.versions.on_pick(p, body[6:])
        if op == RQ_JOIN:
            if member:
                return
            if r.private and p.hid not in r.invites:
                return self._refuse(p, rid, op, E_PRIVATE)
            if r.phase in (PH_LOADING, PH_WAITING):
                return self._refuse(p, rid, op, self.rooms.host_start.busy(r))
            if len(r.members) >= game_members(r.title, r.game):
                return self._refuse(p, rid, op, E_FULL)
            invited = p.hid in r.invites
            self.L.versions.forget(p.hid)
            if len(body) == 6 and self.L.versions.rows(r.game):
                self.L.versions.no_answer(r, p.hid)     # an older helper
            # while the game runs: in as a watcher, not into that game; a seat or the line for the next one
            self.rooms.add(r, p.hid, watch=bool(a) or r.phase == PH_PLAYING)
            did = "accepted the invite" if invited else "joined the room"
            self.rooms.say(r, "%s %s" % (self.rooms.name_of(p.hid, r), did))
            self.rooms.changed(r, "%s joined%s" % (p.label(), " (invited)" if invited else ""))
        elif op == RQ_DECLINE:
            if p.hid in r.invites:
                r.invites.remove(p.hid)
                self.L.news.tell("%s declined the invite" % self.rooms.name_of(p.hid, r))
                self.rooms.changed(r, "%s declined the invite" % p.label())
        elif not member:
            if op != RQ_LEAVE:
                self._refuse(p, rid, op, E_NO_ROOM)
        elif op == RQ_LEAVE:
            self.rooms.remove(r, p.hid, "%s left" % p.label())
        elif op in (RQ_WAIT, RQ_UNWAIT):
            err = self.rooms.seating.wait(r, p.hid, op == RQ_WAIT)
            if err:
                self._refuse(p, rid, op, err)
        elif op in (RQ_READY, RQ_UNREADY):
            err = self.rooms.mark_ready(r, p.hid, op == RQ_READY)
            if err:
                self._refuse(p, rid, op, err)
        elif op == RQ_CANNOT:
            self.rooms.host_start.cannot_load(r, p.hid, a)
        elif r.playing and op in (RQ_TAKE, RQ_DETACH):
            self._refuse(p, rid, op, self.rooms.host_start.busy(r))
        elif op == RQ_TAKE:
            if a >= len(r.seats) or (r.seats[a] and r.seats[a][0] != p.hid):
                return self._refuse(p, rid, op, E_SEAT)
            who = self.rooms.who_plays.cannot_sit(r, p.hid, a)
            if who:
                return self._refuse(p, rid, op, self.rooms.who_plays.refuse_seat(r, who))
            self.rooms.seating.move(r, p.hid, a)
            r.requests.pop(p.hid, None)
            self.rooms.changed(r, "%s took P%d" % (p.label(), a + 1))
        elif op == RQ_DETACH:
            self.rooms.seating.move(r, p.hid, None)
            self.rooms.changed(r, "%s watches" % p.label())
        elif op == RQ_REQUEST:
            if a == SEAT_NONE:
                r.requests.pop(p.hid, None)
            elif a < len(r.seats):
                r.requests[p.hid] = a
            else:
                return self._refuse(p, rid, op, E_SEAT)
            self.rooms.changed(r, "%s asks for %s" % (p.label(), "P%d" % (a + 1) if a != SEAT_NONE else "nothing"))

    def on_room(self, p, body):
        now = self.L.clock()
        r = room_unpack(body, now)
        if r is None:
            return
        old = self.rooms.by_id.get(r.rid)
        me = self.L.hid
        if r.host == p.hid:
            self.L.versions.heard_room(p, r)
        if r.host != p.hid and (old is None or old.host != p.hid):
            return                      # only the host sends its room (or hands it on)
        if old is not None and p.hid != old.host and (r.ver <= old.ver or not self._follows(old, p.hid, now)):
            return
        if old is not None and r.host == old.host and r.ver < old.ver:
            old.heard = now             # an older copy that arrived late (a switch sends several at once)
            return
        if r.host != p.hid and not r.closed and not (r.host in r.members and r.host in old.members and
                                                     self.rooms.linked(r.host)):
            return                      # handed on only to a member we could hear it from
        if r.host == me and self.rooms.mine != r.rid:
            return
        if me in r.members and self.rooms.mine != r.rid and not self._asked_in(r.rid, now):
            self._not_in(r, p, old)
        if self.rooms.mine == r.rid and old is not None:
            if r.news[0] != old.news[0] and r.news[1]:
                self.L.news.tell(*self._to_us(r))
            elif r.host != old.host and r.host != me:
                self.L.news.tell("%s is gone - %s is the host now" % (self.rooms.name_of(old.host, old),
                                                                      self.rooms.name_of(r.host, r)))
        cur = self.rooms.our_start.current
        if r.ended and old is not None and old.ended != r.ended and cur and cur[:2] == (r.rid, r.ended):
            # the room may already carry the next start (a switch): end the one we are in
            self.rooms.our_start.end_here(dict(sid=cur[3], game=cur[2], kind=0, stamp=cur[1]),
                                          "the host ended the game")
        if old is not None and old.host == me and p.hid != me:
            log.info("room %08X: %s holds it now", r.rid, p.label())
        if r.closed:
            self.rooms.forget(r.rid)
            if self.rooms.mine == r.rid:
                self.rooms.mine = None
                self.rooms.note = (E_NO_ROOM, now + ROOM_NOTE_S)
                log.info("room %08X closed", r.rid)
            if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
                self.rooms.our_start.end("the room closed")
            return
        r.away = {h for h in r.members if self.rooms.reconnecting(h)}    # a member made host does not say it again
        if old is not None:
            r.start_t = old.start_t if old.stamp == r.stamp else now
        elif r.start:
            r.start_t = now
        if old is None or old.host != r.host:
            self._cap(r.host, r.rid)
        if me in r.members and (old is None or old.game != r.game):
            self.L.file_ids(r.game, fresh=True)
        self.rooms.by_id[r.rid] = r
        if me not in r.invites:
            self.rooms.declined.discard(r.rid)
        if me in r.members:
            if self.rooms.mine not in (None, r.rid):
                self.rooms.leave()
            if self.rooms.mine != r.rid:
                log.info("in room %08X (host %s)", r.rid, p.label())
            self.rooms.mine = r.rid           # joining stands: ROOMs from before the join may still say we are out
        elif self.rooms.mine == r.rid:
            self.rooms.mine = None
            log.info("no longer in room %08X", r.rid)
        cur = self.rooms.our_start.current
        if cur and cur[0] == r.rid:
            st = r.start
            if self.rooms.mine != r.rid or st is None or st["stamp"] != cur[1] or \
                    me not in self.rooms.start_loading.included(st):
                self.rooms.our_start.end("no longer in that start", back=self.rooms.mine == r.rid)
            elif r.phase == PH_IDLE:
                self.rooms.our_start.end("the game is over" if old is not None and old.phase == PH_PLAYING else
                                         "the host cancelled the start", back=True)
            else:
                self.rooms.our_start.sync(st)
        self.rooms.our_start.follow(r)

    def on_refusal(self, p, body):
        if len(body) >= 6 and body[4] == RQ_ASK:
            r = self.rooms.by_id.get(struct.unpack(">I", body[:4])[0])
            if r is not None and r.host == p.hid:
                r.denied = self.L.clock()
            return
        if len(body) >= 6 and self.L.clock() < self.asked_until.get(p.hid, 0.0):
            rid, op, code = struct.unpack(">IBB", body[:6])
            r = self.rooms.by_id.get(rid)
            if op == RQ_JOIN and self.joining and self.joining[0] == rid and r is not None and r.host == p.hid:
                self.joining = None
            self.rooms.note = (code, self.L.clock() + ROOM_NOTE_S)
            if code == E_DISC and r is not None and self.L.versions.gate(r, self.L.hid):
                self.L.news.tell(*self.L.versions.own_line(r, self.L.versions.gate(r, self.L.hid)))
            log.info("room %08X: %s refused request %d (error %d)", rid, p.label(), op, code)

    def _refuse(self, p, rid, op, code):
        for _ in range(2):
            self.L._send(D_ROOM_NO, struct.pack(">IBB", rid, op, code), p)

    def ask(self, r, op, a=0):
        p = self.L.peers.get(r.host)
        if p is None or not p.sess:
            return E_NO_PEER
        body = struct.pack(">IBB", r.rid, op, a) + self.L.versions.trailer(r.game)
        for _ in range(3):
            self.L._send(D_ROOM_REQ, body, p)
        now = self.L.clock()
        self.asked_until = {h: t for h, t in self.asked_until.items() if t > now}
        self.asked_until[p.hid] = now + ROOM_NOTE_S
        return 0

    def _to_us(self, r):
        """The room's news as our player reads it: what it says keeps us from a seat, in our own words."""
        me, why = self.L.local["name"], self.L.versions.gate(r, self.L.hid)
        said = r.news[1].replace(r.names.get(self.L.hid) or me, me, 1)      # its helper may add id bytes to our name
        if why > 0 and said == self.L.versions.line(r, {self.L.hid: why}, False)[1]:
            return self.L.versions.own_line(r, why)
        return r.news[1], None

    def _follows(self, old, hid, now):
        """hid may say it hosts old now: old's host is gone for us too (as tick judges it) and hid is next in line."""
        return not (old.host == self.L.hid or self.host_here(old, now)) and self.rooms.next_host(old) == hid

    def host_here(self, r, now):
        """Another's room still has its host. The room may be lost on its way for ROOM_LOST_S and more while all else
        arrives: our own ends only once its host is silent altogether, or has said since that it holds it no more."""
        p = self.L.peers.get(r.host)
        if p is None or p.state != "linked":
            return False
        return now - r.heard < ROOM_LOST_S or (r.rid == self.rooms.mine and r.denied < r.heard and
                                               now - p.last_rx < ROOM_LOST_S)

    def ask_for_room(self, r, now):
        p = self.L.peers.get(r.host)
        if now - r.heard >= ROOM_ASK_S and now - r.ask_t >= ROOM_S and p is not None and p.sess:
            r.ask_t = now
            self.L._send(D_ROOM_REQ, struct.pack(">IBB", r.rid, RQ_ASK, 0), p)

    def _asked_in(self, rid, now):
        return self.joining is not None and self.joining[0] == rid and now < self.joining[1]

    def _not_in(self, r, p, old):
        """A room that lists us though we never asked: it is kept for the list without us, and its host is told."""
        me = self.L.hid
        r.members = [h for h in r.members if h != me]
        r.seats = [s if not s or s[0] != me else None for s in r.seats]
        r.line = [h for h in r.line if h != me]
        r.ready = [h for h in r.ready if h != me]
        r.requests.pop(me, None)
        for d in (r.names, r.mflags, r.pads):
            d.pop(me, None)
        if r.start:
            r.start["plays"] = [h if h != me else None for h in r.start["plays"]]
            r.start["watchers"] = [h for h in r.start["watchers"] if h != me]
        now = self.L.clock()
        r.told_out = old.told_out if old is not None else None
        if r.host == p.hid and (r.told_out is None or now - r.told_out >= LEAVE_AGAIN_S):
            r.told_out = now            # every ROOM that lists us is answered: a leave has no other acknowledgement
            self.L._send(D_ROOM_REQ, struct.pack(">IBB", r.rid, RQ_LEAVE, 0), p)

    def _cap(self, hid, rid):
        """Before rid becomes hid's room here: hid's rooms heard longest ago go, down to ROOMS_PER_HOST with it."""
        keep = (rid, self.rooms.mine, self.joining[0] if self.joining else None)
        theirs = sorted((r for r in self.rooms.by_id.values() if r.host == hid and r.rid not in keep),
                        key=lambda r: r.heard)
        for r in theirs[:max(0, len(theirs) - (ROOMS_PER_HOST - 1))]:
            self.rooms.forget(r.rid)


class RoomScreen:
    """The rooms and ours as our player sees them: the pages of ROOMS and ROOM for the Saturn, plain data for the
    page."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.handles, self.next_handle = {}, 1
        self.gen = Generations()

    def handle(self, rid):
        if rid not in self.handles:
            used = set(self.handles.values())
            if len(used) >= 254:
                return 0                # none left: 0 is no room's handle
            while self.next_handle in used or self.next_handle in (0, 0xFF):
                self.next_handle = self.next_handle % 254 + 1
            self.handles[rid] = self.next_handle
            self.next_handle = self.next_handle % 254 + 1
        return self.handles[rid]

    def by_handle(self, h):
        return next((rid for rid, x in self.handles.items() if x == h and rid in self.rooms.by_id), None)

    def listed(self):
        """Rooms to show: ours first, then the ones that invited us, then by host name."""
        rs = [r for r in self.rooms.by_id.values() if not r.closed]
        return sorted(rs,
                      key=lambda r: (r.rid != self.rooms.mine, not self.rooms.invited(r),
                                     self.rooms.name_of(r.host, r), r.rid))

    def view(self):
        """The lobby and our room as plain data (the browser companion's JSON)."""
        me = self.L.hid

        def who(h, r=None):
            return {"id": h.hex(), "name": self.rooms.name_of(h, r), "me": h == me}
        rooms = []
        for r in self.listed():
            rooms.append({"id": "%08x" % r.rid, "host": who(r.host, r), "game": "%08x" % r.game, "title": r.title,
                          "private": r.private, "playing": r.playing, "seats": len(r.seats), "taken": r.taken(),
                          "members": len(r.members), "mine": r.rid == self.rooms.mine, "invited": self.rooms.invited(r)})
        out = {"me": who(me), "rooms": rooms, "room": None,
               "players": [who(p.hid) for p in self.L.view.shown()
                           if p.state == "linked" and not self.rooms.in_room(p.hid)]}
        r = self.rooms.room()
        if r is not None:
            host = r.host == me
            missing = self.rooms.start_loading.missing(r) if r.phase in (PH_LOADING, PH_WAITING) else []
            out["room"] = {
                "id": "%08x" % r.rid, "host": who(r.host, r), "i_host": host, "game": "%08x" % r.game,
                "title": r.title, "private": r.private, "playing": r.playing, "delay_mode": DELAY_MODES[r.dmode], "delay_fix": r.fix,
                "seats": [dict(who(s[0], r), seat=i, pad=s[1], flags=r.mflags.get(s[0], 0)) if s else {"seat": i}
                          for i, s in enumerate(r.seats)],
                "watching": [dict(who(h, r), flags=r.mflags.get(h, 0)) for h in r.members if r.seat_of(h) is None],
                "invited": [who(h, r) for h in r.invites],
                "waiting": [who(h, r) for h in r.line],
                "requests": [dict(who(h, r), seat=s) for h, s in r.requests.items()],
                "phase": ("idle", "loading", "waiting", "playing")[r.phase], "secs": self.rooms.host_start.countdown(),
                "used": game_seats(r.title, r.game)[0] if r.game else ROOM_SEATS_MAX,
                "not_loaded": [who(h, r) for h in missing],
                "can": (["game", "private", "delay", "seat", "grant", "invite", "start", "wait", "leave"] if host else
                        ["take", "detach", "request", "wait", "leave"])}
        return out

    def idx(self, h):
        if h == self.L.hid:
            return 0
        p = self.L.peers.get(h)
        return p.idx if p is not None and p.state != "gone" else None

    def _rooms_rows(self):
        me = self.L.hid
        rows = []
        for r in self.listed():
            fl = ((RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing else 0) |
                  (RF_MINE if r.rid == self.rooms.mine else 0) | (RF_HOST if r.host == me else 0) |
                  (RF_INVITED if self.rooms.invited(r) else 0))
            idx = [x for x in (self.idx(h) for h in r.members) if x is not None][:ROOM_MEMBERS]
            host = self.idx(r.host)
            seats, taken = self.rooms.seating.places(r) if self.L.seats_client else (len(r.seats), r.taken())
            rows.append(struct.pack(">BBIBBBB", self.handle(r.rid), fl, r.game, seats, taken, len(r.members),
                                    0xFF if host is None else host) +
                        bytes([len(idx)]) + bytes(idx) + _pack_str(self.rooms.name_of(r.host, r), 12))
        return rows

    def rooms_body(self, start):
        rows = self._rooms_rows()
        out, n = b"", 0
        for row in rows[start:]:
            if 4 + len(out) + len(row) > MAX_LEN - 2:
                break
            out += row
            n += 1
        return bytes([self.gen("rooms", rows), min(len(rows), 255), start, n]) + out

    def _room_rows(self):
        r = self.rooms.room()
        if r is None:
            return []
        rows = []
        for i, s in enumerate(r.seats):
            if s:
                rows.append((s[0], self._seat_shown(r, i)))
        rows += [(h, SEAT_NONE) for h in r.members if r.seat_of(h) is None]
        rows += [(h, SEAT_INVITED) for h in r.invites]
        out = []
        for h, seat in rows:
            idx = self.idx(h)
            row = [0xFF if idx is None else idx, seat, r.mflags.get(h, 0) if seat != SEAT_INVITED else 0,
                   r.requests.get(h, SEAT_NONE)]
            if self.L.status_client:        # an older reader takes this byte as the name's length
                where = self.L.view.status_of(h)[0]
                row.append((W_PLAYING if where == W_WITH_OTHER else where) | self.L.versions.status_bits(r, h))
            out.append(bytes(row) + _pack_str(self.rooms.name_of(h, r), 12))
        return out

    def _seat_shown(self, r, seat):
        """Aether's menu has no seats past the game's (it reads them as P5 of 4): one there reads as watching."""
        return SEAT_NONE if self.L.pings_client and seat is not None and seat >= self.rooms.seating.used(r) else seat

    def _room_head(self):
        r = self.rooms.room()
        if r is None:
            code = self.rooms.note[0] if self.L.clock() < self.rooms.note[1] else 0
            return struct.pack(">BBIBBBB", 0, 0, 0, 0, SEAT_NONE, 0, code)
        me = self.L.hid
        fl = ((RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing and not self.L.going_home() else 0) | RF_MINE |
              (RF_HOST if r.host == me else 0))
        seat = self._seat_shown(r, r.seat_of(me))
        host = self.idx(r.host)
        code = self.rooms.note[0] if self.L.clock() < self.rooms.note[1] else 0
        return struct.pack(">BBIBBBB", self.handle(r.rid), fl, r.game, len(r.seats),
                           SEAT_NONE if seat is None else seat,
                           0xFF if host is None else host, code)

    def _room_tail(self):
        """After the rows: the start's phase, the seats the game uses, the news, the next host and the delay mode."""
        r = self.rooms.room()
        seq, text = self.L.news.now(short=True)
        news = bytes([seq]) + _pack_str(text, NEWS_MAX)
        if r is None:
            return bytes([PH_IDLE, 0]) + news + bytes([0xFF, DM_ADAPTIVE])
        nxt = self.rooms.next_host(r)
        nxt = self.idx(nxt) if nxt is not None else None
        tail = (bytes([PH_IDLE if self.L.going_home() else r.phase, self.rooms.seating.used(r) if r.game else ROOM_SEATS_MAX]) + news +
                bytes([0xFF if nxt is None else nxt, r.dmode]))
        if not r.line and not r.ready and not self.L.pings_client:
            return tail
        # then each member row's place in the wait line, 0: not waiting, in the rows' order (an older client stops
        # before it); the invited rows after them carry none, so the first page always has room for a row
        rows = ([s[0] for s in r.seats if s] + [h for h in r.members if r.seat_of(h) is None])[:ROOM_MEMBERS]
        tail += bytes([len(rows)] + [r.line.index(h) + 1 if h in r.line else 0 for h in rows])
        if not self.L.pings_client:
            return tail
        # then, for Aether's menu, each member's ping (ms, 0xFFFF unknown, ours too): at most ROOM_PINGS
        held = rows[:ROOM_PINGS]
        pings = [self.L.view.with_conn(0xFFFF if h == self.L.hid else self.L.view.ping_ms(self.L.peers.get(h)), h)
                 for h in held]
        tail += bytes([len(pings)]) + b"".join(struct.pack(">H", v) for v in pings)
        # then who is ready: the member rows' count and a 16-bit mask, row 0 the lowest bit
        mask = sum(1 << i for i, h in enumerate(rows[:16]) if h in r.ready)
        # then ms until the host's Start countdown ends, 0: none runs (u16, big-endian)
        tail += bytes([min(len(rows), 16)]) + struct.pack(">HH", mask, count_ms(r, self.L.clock()))
        if not self.L.links_client:
            return tail
        # then the ping limit, the game's default delay choice (DM_*, 0xFF: none) and Fixed's frames (0: measured)
        default = self.rooms.game_settings.default_mode(r)
        return tail + bytes([r.ping_max // 10, 0xFF if default is None else default, r.fix])

    def room_body(self, start):
        """One page of rows; the whole tail on the first page only (later ones end after phase and seats used)."""
        rows = self._room_rows()
        head, tail = self._room_head(), self._room_tail()
        gen = self.gen("room", (head, rows, tail))
        self.L.news.held = False
        if self.L.news.last[2] == float("inf"):
            self.L.news.last = self.L.news.last[:2] + (self.L.clock() + NEWS_S,) + self.L.news.last[3:]
        if self.rooms.note[1] == float("inf"):
            self.rooms.note = (self.rooms.note[0], self.L.clock() + ROOM_NOTE_S)
        if start:
            tail = tail[:2]
        room = MAX_LEN - 2 - 1 - len(head) - 3 - len(tail)
        page = []
        for row in rows[start:start + ROOM_PAGE]:
            if len(row) > room and page:
                break
            page.append(row)
            room -= len(row)
        return bytes([gen]) + head + bytes([min(len(rows), 255), start, len(page)]) + b"".join(page) + tail

    def gens(self):
        ours = self._room_head(), self._room_rows(), self._room_tail()
        return self.gen("rooms", self._rooms_rows()), self.gen("room", ours)


class RoomUpkeep:
    """What rooms need every pass: a hosted room's start goes on and lost members leave it, a guest notices that the
    host is gone and who takes over, and the state file knows whether we are in one."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.no_games_told = None       # (room, its game, why) when our player was last told why it sits out
        self.in_file = (False, 0.0)     # (the state file says we are in a room, when it last said so)

    def tick(self, now):
        for r in list(self.rooms.by_id.values()):
            if r.host == self.L.hid:
                self._host_turn(r, now)
            else:
                self._guest_turn(r, now)
        r = self.rooms.room()
        self.L.versions.tick(r)
        self.L.versions.send(now)
        self.rooms.who_plays.tell_gate(r)
        r = self.rooms.room()
        why = self.L.lists.no_games(self.L.hid) if r is not None else 0
        none = (r.rid, r.game, why) if why else None
        if none and none != self.no_games_told:
            self.L.news.tell(self.rooms.who_plays.why_me())
        self.no_games_told = none
        live = {(r.rid, r.start["stamp"]) for r in self.rooms.by_id.values() if r.start and r.phase != PH_IDLE}
        self.L.played = {k for k in self.L.played if k[:2] in live}
        if self.rooms.our_start.mate and not self.L.partner.want:
            self.rooms.our_start.mate = None
        if self.rooms.asked:
            self.rooms._watch_ask(now)
        kept, t = self.in_file
        if (self.rooms.room() is not None) != kept or (kept and self.L.wall() - t >= ROOM_KEEP_S):
            self.in_file = (self.rooms.room() is not None, self.L.wall())
            self.L.known.save()

    def _host_turn(self, r, now):
        """A room we host: who left, the countdown's end, the start's next step, and the room sent to everybody."""
        for h in [h for h in r.members if h != self.L.hid]:
            p = self.L.peers.get(h)
            if (p is None or p.state == "gone" or p.lflags & L_LEFT or
                    (p.state == "lost" and now - p.since >= ROOM_LOST_S)):
                why = "left the lobby" if p and p.lflags & L_LEFT else "is gone"
                self.rooms.remove(r, h, "%s %s" % (self.rooms.name_of(h, r), why))
        if r.rid not in self.rooms.by_id:
            return
        r.invites = [h for h in r.invites if self.rooms.linked(h)]
        if self.rooms.who_plays.note_gate(r) | self.rooms.seating.sit_out(r) | self.rooms.game_settings.restore(r):
            self.rooms.changed(r)
        over = r.count_end is not None and now >= r.count_end and not self.rooms.host_start.host_left(r)
        if over:
            for h in r.members:
                self.L.lists.end_wait(h)
        due = [s[0] for s in r.seats[:self.rooms.seating.used(r)]
               if s and self.rooms.can_play(s[0]) and self.L.lists.due(s[0])]
        wait = self.rooms.who_plays.unchecked(r)
        if over and (due or wait) and not r.count_late:
            r.count_late = True
            line, short = self.rooms.who_plays.who_lacks(r, due, r.title, r.game) \
                if due else self.L.versions.line(r, wait, True)
            self.rooms.say(r, short, me_too=False)
            self.L.news.tell(line, short)
            self.rooms.changed(r)
        if over and not due and not wait:       # a list, or which disc a player has, on its way holds the count
            err, _ = self.rooms.host_start.begin(r)  # the countdown ended: the load starts now
            if err:
                r.count_end = None
                if err == E_NOBODY:
                    self.rooms.say(r, "The start stopped: nobody to play")
                self.rooms.changed(r, "the countdown ended but the start could not (error %d)" % err)
            if r.rid not in self.rooms.by_id:
                return
        if self._say_away(r):
            self.rooms.changed(r)
        before = (dict(r.mflags), r.phase)
        self.rooms.host_start.step(r, now)
        self.rooms.refresh_flags(r)
        if (dict(r.mflags), r.phase) != before:
            r.ver += 1
            self.rooms.messages.send(r)
        elif now >= self.rooms.messages.next_send:
            self.rooms.messages.send(r)

    def _guest_turn(self, r, now):
        """Somebody else's room: it goes when its host is gone, but ours goes on with its next host."""
        ls = self.L.ls
        loading = r.phase in (PH_LOADING, PH_WAITING)
        if loading and r.start and ls is not None and ls.active and ls.sid == r.start["sid"]:
            r.phase, r.playing = PH_PLAYING, True       # our own game runs, though no room has said so yet
        cur = self.rooms.our_start.current
        if cur and cur[0] == r.rid and r.phase in (PH_LOADING, PH_WAITING) and r.expires is not None and \
                now >= r.expires + ROOM_LOST_S:
            self.rooms.our_start.end("the start lapsed", back=True)
        if self.rooms.messages.host_here(r, now):
            if r.rid == self.rooms.mine:
                self.rooms.messages.ask_for_room(r, now)
            return
        if r.rid != self.rooms.mine:
            self.rooms.forget(r.rid)
            return
        r.passed[r.host] = r.passed.get(r.host, 0) + 1
        nxt = self.rooms.next_host(r)
        if nxt is None:
            self.rooms.forget(r.rid)
            self.rooms.mine = None
            if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
                self.rooms.our_start.end("the room's host is gone")
            return
        self._next_host_takes(r, nxt, now)

    def _next_host_takes(self, r, nxt, now):
        old = r.host
        r.heard = now
        r.host = nxt
        self.L.news.tell("%s is gone - %s the host now" % (self.rooms.name_of(old, r),
                                                           "you are" if r.host == self.L.hid else
                                                           self.rooms.name_of(r.host, r) + " is"))
        if r.host == self.L.hid:
            self._take_over(r, old)

    def _take_over(self, r, old):
        """We are the room's host now, old is gone: its start is cancelled, and its game ends if old was in it."""
        log.info("room %08X: the host %s is gone; we are the host now", r.rid, self.rooms.name_of(old, r))
        r.passed = {}
        r.members = [h for h in r.members if h != old]
        r.seats = [s if not s or s[0] != old else None for s in r.seats]
        r.requests.pop(old, None)
        r.count_end = None      # the old host's countdown: the new host starts again
        if r.phase in (PH_LOADING, PH_WAITING):
            self.rooms.host_start.cancel(r, "the host is gone", send=False)
        st = r.start if r.phase == PH_PLAYING else None
        if st and st["kind"] != K_LOCKSTEP and old not in st["plays"]:
            st = None           # a relay game the host only watched runs on between its two seats
        if st:                  # its game ends for everyone
            r.ended = st["stamp"]
            self.rooms.say(r, "%s is gone - game over, %s hosts" % (
                self.rooms.name_of(old, r), self.rooms.name_of(self.L.hid)), me_too=False)
            self.rooms.host_start.set_phase(r, PH_IDLE, "the host is gone: its game is over")
        self.rooms.seating.fill(r)
        self.rooms.changed(r)
        if st:
            self.rooms.our_start.end_here(st, "the room's host is gone")
            for _ in range(2):
                self.rooms.messages.send(r)

    def _say_away(self, r):
        """Host: the room hears who is reconnecting and who is back. True when it was told something."""
        away = {h for h in r.members if self.rooms.reconnecting(h)}
        gone = [h for h in r.members if h in away and h not in r.away]
        back = [h for h in r.members if h in r.away and h not in away]
        r.away = away
        if not gone and not back:
            return False
        def line(named):
            parts = []
            for hs, verb in ((back, "back"), (gone, "reconnecting...")):
                names = [self.rooms.name_of(h, r) for h in hs]
                if len(names) == 1:
                    parts.append("%s is %s" % (names[0], verb))
                elif names:
                    who = ", ".join(names[:-1]) + " and " + names[-1] if named else "%d players" % len(names)
                    parts.append("%s are %s" % (who, verb))
            return ", ".join(parts)
        text = line(True)               # one news slot: every member that changed this tick is in the one line
        text = text if len(text) <= NEWS_MAX else line(False)
        self.rooms.say(r, text, me_too=any(h != self.L.hid for h in gone + back))
        return True

    def restarted(self, was):
        """This helper started while its state file says its player was in a room: the room did not come with it
        (234599a69). They are told on the page, by the room program's news and by the menu's note."""
        if was is None or not 0 <= self.L.wall() - was <= RESTART_SAY_S:
            return
        self.in_file = (True, was)      # the next tick writes the file without the room
        self.L.news.held = True
        self.rooms.note = (E_RESTARTED, float("inf"))
        self.L.news.tell("This helper restarted, so you are no longer in your room. Join it again from the rooms list.",
                         "Helper restarted: join the room again")


class GameSettings:
    """A room's Delay and Ping limit, by its game: what its host last chose there, else the game's default. Kept in the host's
    own state file by the game's title, so a new disc of it finds them."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    @staticmethod
    def _key(r):
        g = _room_game(r.title, r.game)
        return g[0] if g else "%08X" % r.game

    @staticmethod
    def default_mode(r):
        """The game's default delay choice; None: no game, or one without delay choices (a relay game)."""
        g = _room_game(r.title, r.game) if r.game else None
        return ROOM_DEFAULT_DELAY.get(g[0], DM_ADAPTIVE) if g and g[2] == K_LOCKSTEP else None

    def picked(self, r):
        """Host: the room has another game. The line that says what changed with it, or ""."""
        if not r.game:
            return ""
        was, default = (r.dmode, r.ping_max, r.fix), self.default_mode(r)
        early, r.early = r.early, {}
        for what, value in early.items():
            self._keep(r, what, value)
        mine = self.L.known.room_settings.get(self._key(r), {})
        r.instead = None
        r.dmode = mine.get("delay", DM_ADAPTIVE if default is None else default)
        r.ping_max, r.fix = mine.get("ping", 0), mine.get("fix", 0)
        delay = self._words(r) if (r.dmode, r.fix) != was[::2] and default is not None else ""
        ping = "" if r.ping_max == was[1] else "ping limit %d ms" % r.ping_max if r.ping_max else "no ping limit"
        if delay and ping:
            return "%s, %s" % (delay, ping)
        return "%s for this game: %s" % (("Delay", delay) if delay else ("Ping limit", ping[11:] or "off")) if delay or ping else ""

    def set_delay(self, mode, fix):
        """Host: how the lockstep input delay moves (DM_*), Fixed at `fix` frames (0: measured); the game's lockstep host
        acts on it, from now on."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        if not 0 <= mode < len(DELAY_MODES) or fix and (mode != DM_FIXED or fix not in FIX_FRAMES):
            return E_BAD_BODY, 0
        ls = self.L.ls
        if ls is not None and ls.host and ls.sid is not None and ls.edge is None and mode == DM_EDGE:
            # Per player starts with the next game
            ls.host_delay.live = ls.host_delay.live or dict(zip(("mode", "n"), ls.host_delay.chosen()))
        elif ls is not None and ls.host_delay.live:
            ls.host_delay.live = None              # the room's mode from now on (a method set while playing ends)
        if (r.dmode, r.fix) != (mode, fix) or r.instead is not None:
            r.dmode, r.fix, r.instead = mode, fix, None
            self.rooms.changed(r, "input delay %s" % self._words(r))
            self.chose(r, "delay", mode)
            self.chose(r, "fix", fix)
        return 0, mode

    @staticmethod
    def _words(r):
        return DELAY_WORDS[r.dmode] + (" %d" % r.fix if r.fix else "")

    def chose(self, r, what, value):
        """Host: our player chose the room's delay, its frames or the ping limit."""
        if not r.game:
            r.early[what] = value
            return
        self._keep(r, what, value)
        self.L.known.save_later()
        default = self.default_mode(r)
        if what == "delay" and default is not None:
            self.L.news.tell("Default here: " + DELAY_WORDS[default])

    def _keep(self, r, what, value):
        """A choice that is the default is not kept: a default that changes later is then theirs too."""
        kept = self.L.known.room_settings
        mine = kept.setdefault(self._key(r), {})
        mine.pop(what, None)
        if value != (self.default_mode(r) if what == "delay" else 0):
            mine[what] = value
        if not mine:
            del kept[self._key(r)]

    def may_fall_back(self, r):
        """Per player is this game's default, not a choice: where it cannot run, the game runs in Adaptive."""
        return r.dmode == DM_EDGE == self.default_mode(r)

    def fall_back(self, r, why):
        r.instead, r.dmode = r.dmode, DM_ADAPTIVE
        self.rooms.say(r, "This game runs in Adaptive", me_too=False)
        self.L.news.tell("This game runs in Adaptive: " + why, "This game runs in Adaptive")

    def restore(self, r):
        """Host, between games: the delay choice a start could not use is back. True when it was."""
        if r.instead is None or r.phase != PH_IDLE:
            return False
        r.dmode, r.instead = r.instead, None
        return True

    @staticmethod
    def load(saved):
        """What the state file holds, as far as it makes sense: {title: {"delay": DM_*, "fix": frames, "ping": ms}}."""
        out = {}
        for title, v in saved.items() if isinstance(saved, dict) else ():
            v = v if isinstance(v, dict) else {}
            mine = {"delay": DELAY_MODES.index(v["delay"])} if v.get("delay") in DELAY_MODES else {}
            if mine.get("delay") == DM_FIXED and v.get("fix") in FIX_FRAMES:
                mine["fix"] = v["fix"]
            if v.get("ping") in PING_LIMITS[1:]:
                mine["ping"] = v["ping"]
            if mine:
                out[title] = mine
        return out

    @staticmethod
    def saved(settings):
        return {t: dict(v, delay=DELAY_MODES[v["delay"]]) if "delay" in v else v for t, v in settings.items()}
class Rooms:
    """The rooms this helper knows, the one its player is in, and what the player does with them: the Saturn's ROOM_DO and
    the page call the same methods, which return (error, arg). Everything else of a room is in one of the parts."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.seating = RoomSeating(self)
        self.who_plays = WhoPlays(self)
        self.host_start = HostStart(self)
        self.start_loading = StartLoading(self)
        self.our_start = OurStart(self)
        self.game_settings = GameSettings(self)
        self.live_ports = LivePorts(self)
        self.messages = RoomMessages(self)
        self.screen = RoomScreen(self)
        self.upkeep = RoomUpkeep(self)
        self.by_id = {}  # type: dict[int, Room]
        self.mine = None                # rid of our room
        self.declined = set()           # rids whose invite we declined (until the host invites again)
        self.note = (0, 0.0)            # (code, until): the last refusal a host sent us
        self.walked_out = None      # the last room our player left
        self.refusal = ""    # why the last E_OLD_HELPER, E_NOT_LINKED, E_NOT_READY or E_TOO_MANY was answered
        self.asked = None  # type: list  # [rid, seat, when, seen in the host's copy]: our seat request
        self.title_of = lambda game: ""

    # -- reading --

    def room(self):
        return self.by_id.get(self.mine) if self.mine is not None else None

    def hosting(self):
        r = self.room()
        return r is not None and r.host == self.L.hid

    def name_of(self, hid, r=None):
        if hid == self.L.hid:
            return self.L.local["name"]
        p = self.L.peers.get(hid)
        if p is not None and p.name:
            return self.L.view.shown_name(p)
        return (r.names.get(hid, "") if r else "") or "PLAYER"

    def linked(self, hid):
        if hid == self.L.hid:
            return True
        p = self.L.peers.get(hid)
        return p is not None and p.state == "linked" and p.sess is not None and not p.lflags & L_LEFT

    def rooms_client(self, hid):
        if hid == self.L.hid:
            return self.L.rooms_client
        p = self.L.peers.get(hid)
        return p is not None and p.ver >= ROOMS_HELPER_VERSION and bool(p.lflags & L_ROOMS)

    def forget(self, rid):
        """The room is gone from our list: its handle and the start we acted on go with it."""
        self.by_id.pop(rid, None)
        self.screen.handles.pop(rid, None)
        self.our_start.done.pop(rid, None)

    def invited(self, r):
        return not self.L.out_of_lobby() and self.L.hid in r.invites and r.rid not in self.declined and \
            r.rid != self.mine

    def in_room(self, hid):
        return self.room_of(hid) is not None

    def next_host(self, r):
        """Who takes the room if its host leaves: the first member after it in join order that is still linked, one
        whose Saturn is reconnecting only when nobody else is. One passed over HOST_TRIES times is not in the room."""
        linked = [h for h in r.members if h != r.host and self.linked(h) and r.passed.get(h, 0) < HOST_TRIES]
        return next((h for h in linked if not self.reconnecting(h)), linked[0] if linked else None)

    def can_play(self, h):
        """Linked and its Saturn not reconnecting: a start includes it (a reconnecting member keeps its seat)."""
        return self.linked(h) and not self.reconnecting(h)

    def room_of(self, hid):
        return next((r for r in self.by_id.values() if not r.closed and hid in r.members), None)

    # -- the host's side --

    def say(self, r, text, me_too=True):
        """Host: news for everyone in the room (sent with it)."""
        r.news = (r.news[0] % 255 + 1, text[:NEWS_MAX])
        if me_too:
            self.L.news.tell(text)

    def game_news(self, text, short):
        """News from our game: to the whole room when we host it (short, as the wire carries), else to our player."""
        r = self.room()
        if r is not None and r.host == self.L.hid:
            self.say(r, short, me_too=False)
            self.changed(r)
        self.L.news.tell(text, short)

    def needs(self):
        """(text, short) while our player waits alone for others in a room with a game picked, or somebody's disc keeps
        them from a seat; else None."""
        r = self.room()
        if r is None or not r.game or r.playing or r.phase != PH_IDLE or r.count_end or \
                self.L.lists.no_games(self.L.hid):
            return None
        why = self.L.versions.gate(r, self.L.hid)
        if why > 0:
            return self.L.versions.own_line(r, why)
        if r.host == self.L.hid and r.gated:
            return self.L.versions.line(r, r.gated, True)
        if sum(1 for h in self.who_plays.counted(r) if not r.detached(h)) >= MIN_PLAYERS:
            return None
        text = "%s needs %d players" % (r.title, MIN_PLAYERS)
        return text, text if len(text) <= NEWS_MAX else "Needs %d players" % MIN_PLAYERS

    def refresh_flags(self, r):
        r.line = [h for h in r.line if h in r.members and not self.seating.in_game(r, h)]
        for h in r.members:
            f = r.mflags.get(h, 0) & M_DETACHED
            p = self.L.peers.get(h)
            f |= M_HOST if h == r.host else 0
            f |= M_NO_GAME if r.game and not self.who_plays.has_game(h, r.game) and not self.L.lists.due(h) else 0
            f |= M_WANTS if h in r.requests else 0
            f |= M_OLD if not self.rooms_client(h) else 0
            f |= M_LOST if h != self.L.hid and (p is None or p.state != "linked") else 0
            if r.phase in (PH_LOADING, PH_WAITING) and r.start and h in self.start_loading.included(r.start):
                f |= M_LOADED if self.start_loading.ready(h, r.start, r.start_t) and \
                    not self.start_loading.silent(h, r) else M_LOADING
            r.mflags[h] = f
            r.names[h] = self.name_of(h, r)
            r.pads.setdefault(h, 1)

    def reconnecting(self, hid):
        """That member's Saturn dropped its call unexpectedly and its helper holds its seat for it to call back."""
        if hid == self.L.hid:
            return self.L.presence.away_said()
        p = self.L.peers.get(hid)
        return p is not None and p.state == "linked" and bool(p.xflags & X_RECONNECTING)

    def changed(self, r, why=None):
        if why:
            log.info("room %08X: %s", r.rid, why)
        self.L.chores_t = 0.0
        self.refresh_flags(r)
        r.ver += 1
        self.messages.send(r)

    def add(self, r, hid, watch=False):
        if hid not in r.members:
            r.members.append(hid)
        r.names[hid] = self.name_of(hid, r)
        r.mflags[hid] = M_DETACHED if watch else 0
        r.pads[hid] = 1
        if hid in r.invites:
            r.invites.remove(hid)
        self.seating.fill(r)

    def remove(self, r, hid, why, news=None):
        if hid not in r.members:
            return
        gone = self.name_of(hid, r)
        r.members.remove(hid)
        if hid in r.ready:
            r.ready.remove(hid)
        r.seats = [s if not s or s[0] != hid else None for s in r.seats]
        r.requests.pop(hid, None)
        r.mflags.pop(hid, None)
        if r.start and r.phase in (PH_LOADING, PH_WAITING):
            if hid == r.host:
                self.host_start.cancel(r, "the host left", send=False)
            else:
                r.start["plays"] = [h if h != hid else None for h in r.start["plays"]]
                r.start["watchers"] = [h for h in r.start["watchers"] if h != hid]
                self.our_start.sync(r.start)
        if hid == r.host:
            r.count_end = None          # the host's countdown goes with it: the new host starts again
            if r.members:
                r.host = self.next_host(r) or r.members[0]
                why += "; %s is the host now" % self.name_of(r.host, r)
                self.say(r, news or "%s left - %s is host now" % (gone, self.name_of(r.host, r)), me_too=False)
            else:
                r.closed = True
        else:
            self.say(r, news or "%s left the room" % gone)
        self.seating.fill(r)
        self.changed(r, why)
        if r.closed:
            for _ in range(2):
                self.messages.send(r)
            self.forget(r.rid)

    # -- a member's side --

    # -- every second or so --

    # -- this helper's player's actions --

    def create(self, private=False):
        if self.L.relay.playing():
            return E_BUSY, 0
        if self.mine is not None:
            self.leave()
        now = self.L.clock()
        rid = struct.unpack(">I", os.urandom(4))[0] | 1
        r = Room(rid, self.L.hid, now)
        r.private = private
        self.by_id[rid] = r
        self.mine, self.messages.joining = rid, None
        self.add(r, self.L.hid)
        self.changed(r, "created (%s)" % ("private" if private else "public"))
        return 0, self.screen.handle(rid)

    def join(self, rid, watch=False):
        r = self.by_id.get(rid)
        if r is None or r.closed:
            return E_NO_ROOM, 0
        if self.mine == rid:
            return 0, 0
        if r.private and not self.invited(r):
            return E_PRIVATE, 0
        if r.phase in (PH_LOADING, PH_WAITING):
            return self.host_start.busy(r), 0
        if self.L.versions.host_too_old(r):
            self.L.news.tell(*self.L.versions.own_line(r, G_OLD_HOST))
            return E_DISC, 0
        if self.mine is not None:
            self.leave()
        self.declined.discard(rid)
        log.info("room %08X: asking %s to join", rid, self.name_of(r.host, r))
        self.messages.joining = (rid, self.L.clock() + ROOM_LOST_S)
        self.L.file_ids(r.game, fresh=True)
        return self.messages.ask(r, RQ_JOIN, int(watch)), 0

    def leave(self):
        r = self.room()
        self.messages.joining = None
        if r is None:
            return E_NO_ROOM, 0
        self.our_start.end("we left the room")
        self.mine, self.walked_out = None, r.rid
        self.our_start.mate = None
        if r.host == self.L.hid:
            self.remove(r, self.L.hid, "the host left")
        else:
            self.messages.ask(r, RQ_LEAVE)
            log.info("room %08X: left", r.rid)
        return 0, 0

    def answer(self, rid, yes):
        r = self.by_id.get(rid)
        if r is None:
            return E_NO_ROOM, 0
        if yes:
            return self.join(rid)
        self.declined.add(rid)
        log.info("room %08X: declined %s's invite", rid, self.name_of(r.host, r))
        return self.messages.ask(r, RQ_DECLINE), 0

    def invite(self, hid):
        """Invite a player to our room (a private one is made if we are in none). A player whose Saturn shows no
        rooms is asked to play instead (the 1:1 ask): arg 1."""
        p = self.L.peers.get(hid)
        if p is None or p.state != "linked" or p.lflags & L_LEFT:
            return E_NO_PEER, 0
        if self.L.lists.none_shared(p):
            self.L.news.tell("You and %s share no game" % self.L.view.shown_name(p))
            return E_NOT_IN_GAME, 0
        if not self.rooms_client(hid):
            return self.L.partner.ask(p.idx), 1
        if self.mine is None:
            err, _ = self.create(private=True)
            if err:
                return err, 0
        r = self.room()
        if r.host != self.L.hid:
            return E_NOT_HOST, 0
        if hid in r.members:
            return 0, 0
        if hid not in r.invites:
            if len(r.members) + len(r.invites) >= game_members(r.title, r.game):
                return E_FULL, 0
            r.invites.append(hid)
            self.changed(r, "invited %s" % p.label())
        return 0, 0

    def hosted(self):
        r = self.room()
        if r is None:
            return None, E_NO_ROOM
        if r.host != self.L.hid:
            return None, E_NOT_HOST
        return r, 0

    def set_game(self, game, title=None):
        """Host: the room's game, which every member must have, watchers too (else E_NOT_IN_GAME, arg = how many lack
        it)."""
        r, err = self.hosted()
        if err:
            return err, 0
        if r.phase == PH_PLAYING:
            return E_PLAYING, 0
        lack, line, short = self.who_plays.lacking(r, game,
                                                   self.title_of(game) or self.L.view.title_for(game) or "that game")
        if game and lack:
            self.L.news.tell(line, short)
            return E_NOT_IN_GAME, lack
        if game and self.who_plays.too_many(r, game, title or self.title_of(game) or self.L.view.title_for(game) or ""):
            return E_TOO_MANY, 0
        self.L.file_ids(game, fresh=True)
        self.L.versions.forget()
        if r.phase != PH_IDLE or r.count_end is not None:
            self.host_start.cancel(r, "the host picked another game", send=False)
        new = game != r.game
        r.game, r.game_t = game, self.L.clock() if new else r.game_t
        r.title = title if title is not None else (self.title_of(game) or self.L.view.title_for(game) or "")
        self.seating.resize(r, self.seating.room_seats(r))
        moves = self.seating.seat_owners(r)
        if moves:
            self.say(r, ", ".join("%s to P%d" % (self.name_of(h, r), s + 1) for h, s in moves) + ": has the game")
        line = self.game_settings.picked(r) if new else ""
        if line and not moves:
            self.say(r, line)
        self.seating.sit_out(r)
        self.changed(r, "game %08X %s, %d seats" % (game, r.title, len(r.seats)))
        return 0, 0

    def set_ping_limit(self, tens):
        """Host: who is further than that (10 ms) from the host's Saturn takes no seat from now on. The seated stay."""
        r, err = self.hosted()
        if err:
            return err, 0
        if tens * 10 not in PING_LIMITS:
            return E_BAD_BODY, 0
        if r.ping_max != tens * 10:
            r.ping_max = tens * 10
            self.changed(r, "ping limit %s" % (r.ping_max or "off"))
            self.game_settings.chose(r, "ping", r.ping_max)
        return 0, tens

    def set_delay_mode(self, mode, fix=0):
        return self.game_settings.set_delay(mode, fix)

    def set_private(self, private):
        r, err = self.hosted()
        if err:
            return err, 0
        if r.private != private:
            r.private = private
            self.changed(r, "private" if private else "public")
        return 0, 0

    def seat(self, hid, seat):
        """Host: move anyone (seat None: watch). Anyone else: take an open seat, or watch (detach)."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if hid not in r.members or (seat is not None and seat >= len(r.seats)):
            return E_SEAT, 0
        me = self.L.hid
        live = self.live_ports.now(r) if r.host == me else None
        if live:
            return self.live_ports.move(r, hid, seat, live)
        if r.playing:
            return self.host_start.busy(r), 0
        if r.host == me:
            who = self.who_plays.cannot_sit(r, hid, seat) if seat is not None else None
            if who:
                return self.who_plays.refuse_seat(r, who), 0
            self.seating.move(r, hid, seat)
            r.requests.pop(hid, None)
            self.changed(r, "%s %s" % (self.name_of(hid, r), "to P%d" % (seat + 1) if seat is not None else "watches"))
            return 0, 0
        if hid != me:
            return E_NOT_HOST, 0
        if seat is None:
            return self.messages.ask(r, RQ_DETACH), 0
        if r.seats[seat] and r.seats[seat][0] != me:
            return E_SEAT, 0
        return (self.who_plays.no_seat_for_us(r, seat) or self.messages.ask(r, RQ_TAKE, seat)), 0

    def request(self, seat):
        """Not the host: ask the host for a seat (None: withdraw it)."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return E_NOT_HOST, 0
        if seat is not None and seat >= len(r.seats):
            return E_SEAT, 0
        err = self.who_plays.no_seat_for_us(r, seat) if seat is not None else 0
        if err:
            return err, 0
        self.asked = None if seat is None else [r.rid, seat, self.L.clock(), False]
        return self.messages.ask(r, RQ_REQUEST, SEAT_NONE if seat is None else seat), 0

    def _watch_ask(self, now):
        """Our seat request: told when the host ignores it, withdrawn when it goes unanswered."""
        rid, seat, t, seen = self.asked
        r = self.room()
        me = self.L.hid
        if r is None or r.rid != rid or r.host == me or r.seat_of(me) == seat:
            self.asked = None
        elif me in r.requests:
            self.asked[3] = True
            if now - t >= REQ_WAIT_S:
                self.asked = None
                self.messages.ask(r, RQ_REQUEST, SEAT_NONE)
                self.L.news.tell("No answer from the host for P%d" % (seat + 1))
        elif seen:
            self.asked = None
            self.L.news.tell("The host did not give you P%d" % (seat + 1))
        elif now - t >= REQ_WAIT_S:
            self.asked = None

    def grant(self, hid, yes):
        """Host: give a member the seat it asked for (swapping), or ignore the request."""
        r, err = self.hosted()
        if err:
            return err, 0
        if hid not in r.requests:
            return E_NO_PEER, 0
        live = self.live_ports.now(r)
        if yes and live:
            return self.live_ports.move(r, hid, r.requests[hid], live)
        if yes and r.playing:
            return self.host_start.busy(r), 0
        seat = r.requests.pop(hid)
        if yes:
            who = self.who_plays.cannot_sit(r, hid, seat)
            if who:
                return self.who_plays.refuse_seat(r, who), 0
            self.seating.move(r, hid, seat)
        self.changed(r, "%s P%d for %s" % ("gave" if yes else "ignored", seat + 1, self.name_of(hid, r)))
        return 0, 0

    def kick(self, hid):
        """Host: take a member out of the room (it can join again)."""
        r, err = self.hosted()
        if err:
            return err, 0
        if hid == self.L.hid or hid not in r.members:
            return E_SEAT, 0
        if r.phase == PH_PLAYING:
            return E_PLAYING, 0
        name = self.name_of(hid, r)
        self.remove(r, hid, "the host removed %s" % name, news="%s removed %s from the room" % (
            self.name_of(self.L.hid), name))
        return 0, 0

    def set_ready(self, yes=True):
        """Say we are ready (or not) for the room's next game: every member sees it; Start does not wait for it."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return self.mark_ready(r, self.L.hid, yes), 0
        return self.messages.ask(r, RQ_READY if yes else RQ_UNREADY), 0

    def mark_ready(self, r, hid, yes):
        """Host: hid is ready (or not); refused while a start loads or the game plays."""
        if self.host_start.busy(r):
            return self.host_start.busy(r)
        if yes == (hid in r.ready):
            return 0
        if yes and self.L.versions.lacks(r, hid):
            return self.who_plays.refuse_seat(r, (hid, G_RAM4))
        if yes:
            r.ready.append(hid)
        else:
            r.ready.remove(hid)
        self.changed(r, "%s %s" % (self.name_of(hid, r), "is ready" if yes else "is not ready"))
        return 0

    def wait(self, yes=True):
        """Join (or leave) the room's wait line: the next game's free seats go to it."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return self.seating.wait(r, self.L.hid, yes), 0
        return self.messages.ask(r, RQ_WAIT if yes else RQ_UNWAIT), 0

    def do(self, op, **kw):
        """The actions by name, for the Saturn and the browser companion."""
        fn = {"create": self.create, "join": self.join, "leave": self.leave, "invite": self.invite,
              "answer": self.answer, "game": self.set_game, "private": self.set_private, "delay": self.set_delay_mode,
              "seat": self.seat,
              "request": self.request, "grant": self.grant, "start": self.host_start.press, "decide": self.host_start.decide,
              "end": self.our_start.end_game, "kick": self.kick, "switch": self.our_start.switch, "wait": self.wait}[op]
        return fn(**kw)

    def leave_all(self, why):
        if self.mine is not None:
            log.info("leaving our room: %s", why)
            self.leave()

    # -- what a player sees --


def parse_ports(text):
    out = []
    for part in text.split(","):
        lo, _, hi = part.strip().partition("-")
        if lo:
            out += range(int(lo), int(hi or lo) + 1)
    return tuple(p for p in out if 0 < p < 65536)


def ping_in_step(ms, i):
    """ms still shows as PING_STEPS[i]: inside the step, or past an edge by less than PING_HOLD of it."""
    lo = PING_STEPS[i - 1] if i else 0
    hi = PING_STEPS[i]
    return lo - max(15, int(lo * PING_HOLD)) < ms <= hi + max(15, int(hi * PING_HOLD))


class Generations:
    """One-byte generations the Saturn compares with the list it holds: each moves on whenever its content changes,
    so two different contents never share one across a change (a hash of the content did, 1 in 256)."""

    def __init__(self):
        self.seen = {}

    def __call__(self, key, content):
        old = self.seen.get(key)
        if old is None:
            gen = random.randrange(1, 256)
        elif old[0] != content:
            gen = old[1] % 255 + 1
        else:
            return old[1]
        self.seen[key] = (content, gen)
        return gen


def parse_address(raw, default_port=DEFAULT_UDP_PORT):
    """"10.0.0.22", "10.0.0.22:20011" or the disc's "#10*0*0*22#" -> (ip, port), or None."""
    s = raw.strip().strip("#").replace("*", ".")
    host, _, port = s.partition(":")
    try:
        parts = [int(x) for x in host.split(".")]
        port = int(port) if port else default_port
    except ValueError:
        return None
    if len(parts) != 4 or not all(0 <= x <= 255 for x in parts) or not 0 < port < 65536:
        return None
    return ".".join(str(x) for x in parts), port


# ---- games: switchboard discs in the games folder, and loading one on a MiSTer ----

def _cue_track1(cue):
    """Track 01's file beside the cue if it is MODE1/2352, else None."""
    try:
        with open(cue, errors="replace") as f:
            text = f.read(65536)
    except OSError:
        return None
    m = re.search(r'FILE\s+"([^"]+)"[^\n]*\n\s*TRACK\s+0?1\s+MODE1/2352', text, re.I)
    return os.path.join(os.path.dirname(cue), m.group(1)) if m else None


def _iso_records(read, lba, size):
    raw = b"".join(read(lba + k) for k in range((size + SECTOR_USER - 1) // SECTOR_USER))[:size]
    i = 0
    while i < len(raw):
        n = raw[i]
        if n == 0:
            i = (i // SECTOR_USER + 1) * SECTOR_USER
            continue
        e = raw[i:i + n]
        if n < 34 or 33 + e[32] > n:
            return
        name = e[33:33 + e[32]].decode("ascii", "replace").split(";")[0].upper()
        yield name, struct.unpack("<I", e[2:6])[0], struct.unpack("<I", e[10:14])[0], bool(e[25] & 2)
        i += n


# The switchboard image on a disc: ours, then the old names (mkdisc.py FRONT, OLD_FRONT)
IMAGE_PATHS = (("AETHER", "SB.BIN"), ("XBAND", "XBAND.BIN"))


def image_blob(cue):
    """AETHER/SB.BIN's (else XBAND/XBAND.BIN's) bytes from a disc's Track 01, or None."""
    bin_path = _cue_track1(cue)
    if bin_path is None:
        return None
    try:
        with open(bin_path, "rb") as f:
            def read(lba):
                f.seek(lba * SECTOR + 16)
                return f.read(SECTOR_USER)
            pvd = read(16)
            if pvd[1:6] != b"CD001":
                return None
            root = (struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0])
            dirs = {r[0]: r for r in _iso_records(read, *root) if r[3]}
            fb = next((f for d, n in IMAGE_PATHS if d in dirs
                       for f in _iso_records(read, dirs[d][1], dirs[d][2]) if f[0] == n and not f[3]), None)
            if fb is None or fb[2] > 4 << 20:
                return None
            blob = b"".join(read(fb[1] + k) for k in range((fb[2] + SECTOR_USER - 1) // SECTOR_USER))[:fb[2]]
    except (OSError, struct.error, IndexError):
        return None
    return blob


def disc_id(data):
    """sbc_disc_id: zlib's CRC-32, 0 taken as 1 (0 is "unknown" on the wire)."""
    return zlib.crc32(data) & 0xFFFFFFFF or 1


def read_disc_ids(cue):
    """(match id, disc title, files id, whole id) from the image's payload (mkdisc.py), or None if it has none.
    The ids are the switchboard's own (main.c disc_ids): from the payload on, and the whole file."""
    blob = image_blob(cue)
    if blob is None:
        return None
    size = struct.calcsize(PAYLOAD_FMT)
    for magic in (b"FDP2", b"FDP3", b"FDP4", b"FDP5"):
        at = blob.find(magic)
        while at >= 0:
            extra = payload_extra(blob, at + size)
            if extra is not None and at + size + extra <= len(blob):
                v = struct.unpack(PAYLOAD_FMT, blob[at:at + size])
                match_id, lib, ip, fld = v[2], v[-3], v[-2], v[-1]
                if match_id and at + size + extra + sum(-(-n // 4) * 4 for n in (lib, ip, fld)) == len(blob):
                    return (match_id, v[6].split(b"\0", 1)[0].decode("ascii", "replace"), disc_id(blob[at:]),
                            disc_id(blob))
            at = blob.find(magic, at + 1)
    return None


def payload_extra(blob, end):
    """Bytes of mkdisc.py's payload past PAYLOAD_FMT (which ends at end): FDP3 a mailbox, FDP4 then the save, FDP5
    then the save's default (mkdisc.py's payload_extra is the same); None if it runs past the blob."""
    magic = blob[end - struct.calcsize(PAYLOAD_FMT):][:4]
    if magic == b"FDP5":
        if end + 24 > len(blob):
            return None
        return 24 + -(-struct.unpack(">H", blob[end + 22:end + 24])[0] // 4) * 4
    return {b"FDP2": 0, b"FDP3": 4, b"FDP4": 24}.get(magic)


def read_disc(cue):
    """(match id, disc title) from the payload mkdisc.py put in the image, or None if it has none."""
    got = read_disc_ids(cue)
    return got[:2] if got else None


def lobby_disc(cue):
    """The disc a game goes back to, by its IP.BIN's product number: 2 Aether's own, 1 the lobby disc (lobby/mkdisc.py),
    0 neither."""
    bin_path = _cue_track1(cue)
    try:
        with open(bin_path, "rb") as f:
            f.seek(16)
            ip = f.read(0x30)
    except (OSError, TypeError):
        return 0
    if ip[:16] != b"SEGA SEGASATURN ":
        return 0
    return 2 if ip[0x20:].startswith(AETHER_PRODUCT) else 1 if ip[0x20:].startswith(LOBBY_PRODUCT) else 0


class GameShelf:
    """The switchboard discs in the `online` folder of each Saturn games location (or the folders given), read in
    the background and kept by match id."""

    def __init__(self, folders=None, roots=None, clock=time.monotonic, depth=4, cache=None):
        self.roots = list(SATURN_ROOTS if roots is None else roots)
        self.folders = list(folders) if folders is not None else None     # None: the online folders found
        self.online_dirs = []
        self.clock, self.depth, self.cache = clock, depth, cache
        self.games = []                 # [{"id", "title", "cue", "mtime"}] in title order
        self.lobby = None               # the lobby disc's cue, if one is in an online folder
        self.gen = 0
        self.busy = False
        self.scanned = None
        self.lock = threading.Lock()
        self._seen = {}                 # cue -> (bin size, bin mtime, read_disc result)
        try:
            with open(cache) as f:      # the last scan's list, served until this scan ends
                self.games = [g for g in json.load(f) if os.path.isfile(g["cue"])]
        except (OSError, TypeError, ValueError, KeyError):
            pass

    def searched(self):
        return self.folders if self.folders is not None else self.online_dirs

    def plain(self):
        """No folder to read: a Saturn whose discs we cannot see (a DreamPi)."""
        return not self.searched()

    def _find_online(self):
        out = []
        for r in self.roots:
            try:
                names = sorted(os.listdir(r))
            except OSError:
                continue
            out += [os.path.join(r, n) for n in names
                    if n.lower() in ONLINE_FOLDERS and os.path.isdir(os.path.join(r, n))]
        return out

    def _cues(self, top):
        base = top.rstrip(os.sep).count(os.sep)
        for d, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            if d.rstrip(os.sep).count(os.sep) - base >= self.depth:
                dirs[:] = []
            for f in sorted(files):
                if f.lower().endswith(".cue") and not f.startswith("."):
                    yield os.path.join(d, f)

    def scan(self):
        found, seen, lobby, best = {}, {}, None, 0
        if self.folders is None:
            self.online_dirs = self._find_online()
        for top in self.searched():
            for cue in self._cues(top):
                b = _cue_track1(cue)
                try:
                    st = os.stat(b) if b else None
                except OSError:
                    st = None
                if st is None:
                    continue
                key = (st.st_size, st.st_mtime)
                old = self._seen.get(cue)
                got, lob = old[2:] if old and old[:2] == key else (read_disc_ids(cue), None)
                if lob is None:
                    lob = 0 if got else lobby_disc(cue)
                seen[cue] = key + (got, lob)
                if lob > best:
                    lobby, best = cue, lob
                if got and (got[0] not in found or st.st_mtime > found[got[0]]["mtime"]):
                    found[got[0]] = {"id": got[0], "title": got[1].upper()[:TITLE_MAX] or
                                     "GAME %08X" % got[0], "cue": cue, "mtime": st.st_mtime, "disc": list(got[2:])}
        games = sorted(found.values(), key=lambda g: (g["title"], g["id"]))
        with self.lock:
            self._seen = seen
            self.lobby = lobby
            if [(g["id"], g["title"], g["cue"]) for g in games] != [(g["id"], g["title"], g["cue"]) for g in self.games]:
                self.gen = (self.gen + 1) & 0xFF
            self.games = games          # a disc updated in place changes only its ids
            self.scanned = self.clock()
        if self.cache:
            try:
                with open(self.cache + ".tmp", "w") as f:
                    json.dump(games, f)
                os.replace(self.cache + ".tmp", self.cache)
            except OSError as e:
                log.warning("games cache %s: %s", self.cache, e)
        log.info("games: %d switchboard disc%s in %s%s", len(games), "" if len(games) == 1 else "s",
                 ", ".join(self.searched()) or "(no games folder)",
                 "".join("\n  %08X %s: %s" % (g["id"], g["title"], g["cue"]) for g in games) +
                 ("\n  the lobby disc: %s" % lobby if lobby else ""))
        return games

    def scan_async(self):
        if self.folders == []:
            return
        with self.lock:
            if self.busy:
                return
            self.busy = True

        def run():
            try:
                self.scan()
            except Exception:
                log.exception("games scan")
            finally:
                with self.lock:
                    self.busy = False
        threading.Thread(target=run, daemon=True).start()

    def refresh(self):
        if self.folders == []:
            return
        if self.scanned is None or self.clock() - self.scanned > GAMES_RESCAN_S:
            self.scan_async()

    def find(self, game):
        with self.lock:
            return next((g for g in self.games if g["id"] == game), None)

    def disc_now(self, game):
        """(files, whole) of that game's disc file as it is now: read again only when the file changed since the scan.
        (0, 0): it has none; None: no such disc, or it cannot be read."""
        g = self.find(game)
        b = _cue_track1(g["cue"]) if g else None
        try:
            st = os.stat(b) if b else None
        except OSError:
            st = None
        if st is None:
            return None
        key, old = (st.st_size, st.st_mtime), self._seen.get(g["cue"])
        got = old[2] if old and old[:2] == key else read_disc_ids(g["cue"])
        return tuple(got[2:]) if got and got[0] == game else (0, 0)

    def listing(self):
        with self.lock:
            return [(g["id"], g["title"]) for g in self.games]

    def page(self, start, rows=None, gen=None, busy=None):
        """GAMES body: gen, flags, total, start, n, then n x {game u32, flags u8, title len+bytes}. rows: (id, flags,
        title) to page instead of our own list."""
        with self.lock:
            games, busy = list(self.games), self.busy if busy is None else busy
            gen = self.gen if gen is None else gen
        if rows is None:
            rows = [(g["id"], GAME_HERE, g["title"]) for g in games]
        out, n = b"", 0
        for gid, fl, title in rows[start:]:
            row = struct.pack(">IB", gid, fl) + _pack_str(title, TITLE_MAX)
            if 5 + len(out) + len(row) > MAX_LEN - 2:
                break
            out += row
            n += 1
        return bytes([gen & 0xFF, F_GAMES_BUSY if busy else 0, min(len(rows), 255), start, n]) + out

    def mgl_path(self, cue):
        """The cue as an MGL names it: always absolute (a relative one resolves against Main's first Saturn folder)."""
        return os.path.abspath(cue)


def pick_rows(mine, theirs):
    """The pick list for a pair: (id, flags, title), playable first. mine/theirs: {id: title}, or None for a Saturn
    whose discs nobody can see (it may own any of them)."""
    titles = {}
    for side in (theirs or {}), (mine or {}):
        titles.update(side)
    by_title = {}
    for side, d in (("mine", mine or {}), ("theirs", theirs or {})):
        for gid, t in d.items():
            by_title.setdefault((side, t), set()).add(gid)
    rows = []
    for gid, t in titles.items():
        here = mine is None or gid in mine
        there = theirs is None or gid in theirs
        fl = GAME_HERE if mine is not None and gid in mine else 0
        fl |= GAME_THEIRS if theirs is not None and gid in theirs else 0
        if here and there:
            fl |= GAME_PLAYABLE
        elif (not here and by_title.get(("mine", t))) or (not there and by_title.get(("theirs", t))):
            fl |= GAME_OTHER_VERSION
        rows.append((gid, fl, t))
    rows.sort(key=lambda r: (not r[1] & GAME_PLAYABLE, r[2], r[0]))
    return rows


class Launcher:
    """Loads a disc on a MiSTer: an MGL naming the NetLink core and the cue, then load_core on MiSTer_cmd."""

    def __init__(self, cmd=MISTER_CMD, mgl_dir=MGL_DIR, rbf=MISTER_RBF, clock=time.monotonic):
        self.cmd, self.mgl_dir, self.rbf, self.clock = cmd, mgl_dir, rbf, clock
        self.mgl = os.path.join(mgl_dir, MGL_NAME)
        self.sent_ino = self.sent_at = None

    def available(self):
        return bool(self.cmd) and os.path.exists(self.cmd)

    def write_mgl(self, path):
        esc = path.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
        text = ('<mistergamedescription>\n    <rbf>%s</rbf>\n    <file delay="5" type="s" index="0" path="%s"/>\n'
                '</mistergamedescription>\n' % (self.rbf, esc))
        tmp = self.mgl + ".tmp"
        with open(tmp, "wb") as f:           # the file name's own bytes, whatever the locale
            f.write(os.fsencode(text))
        os.replace(tmp, self.mgl)

    def loading(self):
        """From our load_core until Main, restarted for the core, has made a new MiSTer_cmd (a write before is lost)."""
        if self.sent_ino is None:
            return False
        try:
            same = os.stat(self.cmd).st_ino == self.sent_ino
        except OSError:
            same = True
        if same and self.clock() - self.sent_at < LOAD_SETTLE_S:
            return True
        self.sent_ino = None
        return False

    def load(self):
        """Never blocks: a MiSTer_cmd with no reader fails instead (ENXIO)."""
        fd = os.open(self.cmd, os.O_WRONLY | os.O_NONBLOCK | getattr(os, "O_APPEND", 0))
        try:
            ino = os.fstat(fd).st_ino
            os.write(fd, ("load_core %s\n" % self.mgl).encode())
        finally:
            os.close(fd)
        self.sent_ino, self.sent_at = ino, self.clock()


class PlayerFile:
    """The stored name, in the daemon's netlink_player.txt format: the name and a newline."""

    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with open(self.path) as f:
                name = f.read().strip().upper()
        except (OSError, TypeError):
            return ""
        return name if NAME_RE.fullmatch(name) else ""

    def save(self, name):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            f.write(name + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


# ---- the link test (linktest/, notes/design.md "Link test") ----

LT_UP, LT_ECHO, LT_PEER, LT_CTRL = 0xB1, 0xB2, 0xB3, 0xB4
LT_MIN = {LT_UP: 6, LT_ECHO: 6, LT_PEER: 8, LT_CTRL: 4}
LT_MAX = 1024               # bytes in one packet: the Saturn's receive buffer (linktest/lt.h LT_MAX)
LTC_CFG, LTC_REPORT, LTC_INFO, LTC_BYE, LTC_SWEEP = 0x01, 0x02, 0x03, 0x04, 0x05
LTC_PEERS, LTC_HREPORT, LTC_SET = 0x10, 0x11, 0x12
LTD_DATA, LTD_REFLECT, LTD_REPORT = 1, 2, 3
LTD_SATURN, LTD_WANT_REFLECT = 0x01, 0x02
LTP_IN, LTP_SATURN, LTP_REFLECTS, LTP_LOST = 0x01, 0x02, 0x04, 0x08     # PEERS row flags
LT_REPORT_S = 4.0
LT_PEERS_MIN_S = 1.0
LT_PEERS_S = 15.0
LT_FRESH_S = 15.0           # a peer's offsets, or its packets, older than this are unknown
LT_SAMPLES = 64
LT_SAMPLE_S = 10.0          # round trips older than this are left out: a setting's numbers are its own
LT_MATCH = 0x4C4E4B54       # the link test disc's match id (linktest/mkdisc.py)
LT_LOG = "sbhelper_linktest.csv"
LT_LOG_MAX = 8 << 20
LT_UNKNOWN = 0xFFFF
LT_RATES = ("every frame", "every 2nd frame", "every 4th frame", "every 8th frame", "bursts of 8 every 30")
LT_DIRS = ("up", "down", "both")
LT_DELAYS = (0, 2, 4, 8, 16, 30)
LT_EC = ("\\N3 (default)", "\\N0 off", "\\N2 required")
LT_COMP = ("unchanged", "%C0 off")
LT_MOD = ("unchanged", "+MS=V22B", "+MS=V32", "+MS=V32B", "+MS=V34")
LT_REP = ("W2 (default)", "\\V1")
LT_ACTIONS = {"redial": 1, "sweep": 2, "stop_sweep": 3, "redial_defaults": 1}
LT_WIN_S = 1.5              # traffic to the Saturn the line may hold unacknowledged, in seconds of its CONNECT rate
LT_WIN_MIN = 512
LT_WIN_PKTS = 64            # a DreamPi's netlink.py hangs if its 128-chunk queue is full when a call ends
LT_ACK_S = 1.0              # no ack this long: count the line as draining at its CONNECT rate
LT_VERDICT = ("ok", "round trip", "loss", "queue full", "no echo")
LT_CSV = ("utc", "src", "connect", "size", "rate", "dir", "mode", "players", "rtt_n", "rtt_min", "rtt_med", "rtt_p90",
          "rtt_unit", "up_Bps", "down_Bps", "up_pps", "down_pps", "bad", "gaps", "resends", "overruns", "framing",
          "cts_low", "skipped", "steps_per_s", "stall_fields", "svc_gap_max_us", "draw_us_per_s", "ctl_up_Bps",
          "ctl_down_Bps", "peers")


def lt_pack(sync, head, total):
    """One link test packet of `total` bytes (at least its header): sync, length (a 0 then 2 bytes past 255), head,
    pad, check. The pad avoids the bytes control framing stuffs."""
    total = max(total, len(head) + 3)
    if total > 255:
        total = max(total, len(head) + 5)
    lenb = bytes([0, total >> 8, total & 0xFF]) if total > 255 else bytes([total])
    npad = total - 2 - len(lenb) - len(head)
    body = lenb + head + bytes(0x30 + ((i + head[0]) & 0x3F) for i in range(npad))
    return bytes([sync]) + body + bytes([ls_chk(body)])


class LtParser:
    """Link test packets out of a byte stream: (sync, head after the length, total length). Bytes before a sync
    byte (an A5 control frame) are skipped; a bad check drops one byte and hunts again. mins: each sync's shortest
    packet (lab mode adds B5-B7: helper/labwire.py LAB_MIN)."""

    def __init__(self, mins=None):
        self.mins = mins or LT_MIN
        self.buf = bytearray()
        self.bad = self.junk = 0

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = next((k for k, b in enumerate(self.buf) if b in self.mins), -1)
            if i < 0:
                self.junk += len(self.buf)
                self.buf.clear()
                return out
            if i:
                self.junk += i
                del self.buf[:i]
            if len(self.buf) < 2:
                return out
            n, hl = self.buf[1], 2
            if n == 0:
                if len(self.buf) < 4:
                    return out
                n, hl = self.buf[2] << 8 | self.buf[3], 4
                ok = 255 < n <= LT_MAX
            else:
                ok = n >= self.mins[self.buf[0]]
            if not ok:
                self.bad += 1
                del self.buf[:1]
                continue
            if len(self.buf) < n:
                return out
            pkt = bytes(self.buf[:n])
            if ls_chk(pkt[1:-1]) != pkt[-1]:
                self.bad += 1
                del self.buf[:1]
                continue
            del self.buf[:n]
            out.append((pkt[0], pkt[hl:-1], n))


def lt_stats(samples):
    """(n, min, median, 90th percentile) of the samples; None for each when there are none."""
    s = sorted(samples)
    if not s:
        return 0, None, None, None
    return len(s), s[0], s[len(s) // 2], s[min(len(s) - 1, (len(s) * 9) // 10)]


def _u16(v):
    return LT_UNKNOWN if v is None else max(0, min(0xFFFE, int(round(v))))


def _opt(v):
    return None if v == LT_UNKNOWN else v


class LinkTest:
    """The link test disc's stream on the local call: echo its packets, pass them to the peers it picked (whose
    helpers deliver them to their own Saturn, or bounce them back), and log both sides' numbers."""

    def __init__(self, links=None, clock=time.monotonic, log_path=None):
        self.L = links  # type: Links
        self.clock = clock
        self.log_path = log_path
        self.deliver = None             # bytes to our Saturn, while the call is in link test mode
        self.close_call = None
        self.active = False
        self.seen = False               # a link test has run since the helper started (the page keeps its numbers)
        self.lab = None                 # lab mode hook (helper/lab_mode.py): None unless --lab
        self.agent_notes = None
        self._reset()

    def _reset(self):
        now = self.clock()
        self.cfg = dict(run=0, size=16, rate=0, dir=2, mode=0, ec=0, comp=0, mod=0, rep=0, peers=[])  # type: dict
        self.parser = LtParser()
        self.connect = self.dial = ""
        self.sat_ver = 0
        self.since = self.win_t = now
        self.ended = None
        self.win = collections.Counter()
        self.tot = collections.Counter()
        self.last_seq = None
        self.echo_t = {}
        self.hrtt = collections.deque(maxlen=LT_SAMPLES)
        self.fps, self.fps_mark, self.fps_first = None, None, None
        self.sat, self.sat_t = None, None
        self.helper_view = None
        self.offs = {}                  # peer hid -> (median, minimum, t): its Saturn's offsets of ours
        self.from_peer = {}             # peer hid -> (kind, t): 1 its Saturn's packets came, 2 its helper reflected ours
        self.first_off = {}             # peer idx -> (t, kind, minimum offset): the drift's start, on our clock
        self.reflected = 0
        self.line_Bps = DTE_BPS / 10.0
        self.tx_total = self.acked = 0
        self.ack_t = self.decay_t = now
        self.unacked = collections.deque()      # tx_total after each packet not yet known delivered
        self.echo_mark = {}
        self.next_report = now + LT_REPORT_S
        self.peers_sig, self.peers_at = None, 0.0
        self.peers_wake = 0.0           # an unchanged list's next check by time (events are checked as they come)
        self.sweep = []

    # -- the call --

    def begin(self, body):
        """LT_GO: ver u8, CONNECT string len+bytes, dial settings len+bytes."""
        self._reset()
        self.active = self.seen = True
        self.sat_ver = body[0] if body else 0
        raw, off = _lenstr(body, 1, 80)
        self.connect = _ascii(raw) if raw is not None else ""
        raw, _ = _lenstr(body, off, 80) if raw is not None else (None, 0)
        self.dial = _ascii(raw) if raw is not None else ""
        m = re.search(r"\d{3,6}", self.connect)
        if m:
            self.line_Bps = min(int(m.group()), self.L.line.bps if self.L else DTE_BPS) / 10.0
        log.info("link test: begins (disc version %d); CONNECT %r; dial %r", self.sat_ver, self.connect or "unknown",
                 self.dial or "unknown")
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.parser = self.lab.new_parser()
            self.lab.on_lt_go(body)
        self._csv(dict(src="begin", connect=self.connect, peers=self.dial))

    def end(self, why):
        if not self.active:
            return
        self.active = False
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.lab.call_closed(why)
        self.ended = self.clock()
        log.info("link test: ends (%s) after %.0f s; %s", why, self.clock() - self.since,
                 " ".join("%s %d" % kv for kv in sorted(self.tot.items())))

    def _in_flight(self, now):
        """(bytes, packets) sent to the Saturn and not yet known delivered: its acks, else time at the CONNECT rate."""
        start = max(self.ack_t + LT_ACK_S, self.decay_t)
        if now > start:
            self.acked = min(self.tx_total, self.acked + int(self.line_Bps * (now - start)))
            self.decay_t = now
        while self.unacked and self.unacked[0] <= self.acked:
            self.unacked.popleft()
        return self.tx_total - self.acked, len(self.unacked)

    def _acked(self, mark, now):
        if mark is not None:
            self.acked = max(self.acked, mark)
            self.ack_t = now

    def _to_saturn(self, pkt, ctl=False):
        """Control always goes; data only while the line holds less than its window, so neither a page's command nor
        a DreamPi's call end waits behind a backlog. False: not sent."""
        if not (self.active and self.deliver):
            return False
        if self.lab and self.lab.holding():  # lab mode hook (helper/lab_mode.py): an SD or raw window holds every byte
            self.win["held"] += 1
            return False
        if not ctl:
            nb, npk = self._in_flight(self.clock())
            if nb + len(pkt) > max(LT_WIN_MIN, LT_WIN_S * self.line_Bps) or npk >= LT_WIN_PKTS:
                self.win["dropped"] += 1
                self.tot["dropped"] += 1
                return False
        if not self.deliver(pkt):
            return False
        self.tx_total += len(pkt)
        self.unacked.append(self.tx_total)
        self.win["tx"] += len(pkt)
        if ctl:
            self.win["ctl_tx"] += len(pkt)
        return True

    def _ctl_out(self, typ, body):
        return self._to_saturn(lt_pack(LT_CTRL, bytes([typ]) + body, 0), True)

    def from_saturn(self, data):
        now = self.clock()
        self.win["rx"] += len(data)
        if self.lab and self.lab.raw_in(data):  # lab mode hook (helper/lab_mode.py): a raw window's bytes
            return
        for sync, head, total in self.parser.feed(data):
            if self.lab and self.lab.on_packet(sync, head, total):  # lab mode hook (helper/lab_mode.py)
                continue
            if sync == LT_UP and len(head) >= 3:
                self._up(head, total, now)
            elif sync == LT_CTRL and head:
                self.win["ctl_rx"] += total
                self._ctrl(head[0], head[1:], now)
            else:
                self.tot["odd"] += 1
        self.tot["bad"] = self.parser.bad

    def _up(self, head, total, now):
        seq, t = head[0], head[1] << 8 | head[2]
        self.win["up_pkts"] += 1
        if self.last_seq is not None:
            d = (seq - self.last_seq) & 0xFF
            if d == 0 or d >= 128:
                self.tot["dups"] += 1
            else:
                self.tot["gaps"] += d - 1
                self.last_seq = seq
        else:
            self.last_seq = seq
        if len(head) >= 5:
            ack = head[3] << 8 | head[4]
            ts = self.echo_t.pop(ack >> 4, None) if ack & 0xF != 0xF else None
            if ack & 0xF != 0xF:
                self._acked(self.echo_mark.pop(ack >> 4, None), now)
            if ts is not None:
                r = now - ts - (ack & 0xF) / (self.fps or 60.0)
                if -0.05 <= r < 60.0:
                    self.hrtt.append((now, max(0.0, r)))
        size = self.cfg["size"] if self.cfg["dir"] in (1, 2) else 0
        if self._to_saturn(lt_pack(LT_ECHO, bytes(head[:3]), size)):
            self.echo_t[t & 0xFFF] = now
            self.echo_mark[t & 0xFFF] = self.tx_total
            self.win["echoes"] += 1
        if self.L:
            body = bytes([LTD_DATA, LTD_SATURN | LTD_WANT_REFLECT, seq]) + struct.pack(">HH", t, total)
            for idx in self.cfg["peers"]:
                p = self.L._peer_by_idx(idx)
                if p is not None and p.state == "linked":
                    self.L._send(D_LT, body, p)

    def _ctrl(self, typ, body, now):
        if typ in (LTC_CFG, ) and len(body) >= 11:
            self._take_cfg(body, "Saturn")
        elif typ == LTC_REPORT:
            self._report(body, now)
        elif typ == LTC_INFO:
            raw, off = _lenstr(body, 1, 80)
            if raw is not None:
                self.connect = _ascii(raw)
                raw, _ = _lenstr(body, off, 80)
                self.dial = _ascii(raw) if raw is not None else self.dial
            log.info("link test: CONNECT %r; dial %r", self.connect, self.dial)
        elif typ == LTC_SWEEP and len(body) >= 17:
            ph, size, pl, med, p90, up, down, gaps, skip, verdict = struct.unpack(">BHBHHHHHHB", body[:17])
            row = dict(phase="size" if ph == 1 else "players", size=size, players=pl, rtt_med=_opt(med),
                       rtt_p90=_opt(p90), up_Bps=up, down_Bps=down, gaps=gaps, skipped=skip,
                       verdict=LT_VERDICT[verdict] if verdict < len(LT_VERDICT) else str(verdict))
            self.sweep.append(row)
            log.info("link test sweep: %s step size %d B, %d players: round trip median %s p90 %s fields, up %d down "
                     "%d B/s, %d lost, %d not sent: %s", row["phase"], size, pl, row["rtt_med"], row["rtt_p90"], up,
                     down, gaps, skip, row["verdict"])
            self._csv(dict(src="sweep", size=size, players=pl, rtt_med=row["rtt_med"], rtt_p90=row["rtt_p90"],
                           rtt_unit="fields", up_Bps=up, down_Bps=down, gaps=gaps, skipped=skip,
                           peers="verdict " + row["verdict"], rate=row["phase"]))
        elif typ == LTC_BYE:
            log.info("link test: the Saturn leaves (BYE %d)", body[0] if body else 0)
            if self.close_call:
                self.close_call("link test BYE: the Saturn hangs up")

    def _take_cfg(self, body, who):
        run, size, rate, d, mode, ec, comp, mod, rep, n = struct.unpack(">BHBBBBBBBB", body[:11])
        peers = list(body[11:11 + n])
        cfg = dict(run=run, size=size, rate=rate, dir=d, mode=mode, ec=ec, comp=comp, mod=mod, rep=rep, peers=peers)
        if cfg != self.cfg:
            if {k: v for k, v in cfg.items() if k != "run"} != {k: v for k, v in self.cfg.items() if k != "run"}:
                self.hrtt.clear()
            self.cfg = cfg
            log.info("link test: %s set %s", who, self.cfg_text())
            self._csv(dict(src="cfg", peers=self.cfg_text()))

    def cfg_text(self):
        c = self.cfg
        mode = "free" if not c["mode"] else "lockstep window %d" % LT_DELAYS[min(c["mode"], len(LT_DELAYS)) - 1]
        return "%s, %d B, %s, %s, %s, players %s" % (
            "running" if c["run"] else "stopped", c["size"], LT_RATES[c["rate"]] if c["rate"] < len(LT_RATES) else "?",
            LT_DIRS[c["dir"]] if c["dir"] < len(LT_DIRS) else "?", mode,
            ",".join(self._name(i) for i in c["peers"]) or "none")

    def _name(self, idx):
        p = self.L._peer_by_idx(idx) if self.L else None
        return p.name if p is not None and p.name else "#%d" % idx

    def _report(self, b, now):
        if len(b) < 48:
            return
        v = struct.unpack(">IB" + "H" * 21, b[:47])
        frames, fps = v[0], v[1]
        (rn, rmin, rmed, rp90, up, down, upp, dnp, bad, gaps, res, oe, fe, cts, skip, steps, stall, gapus, drawus,
         cup, cdn) = v[2:]
        if self.fps_mark is not None and now > self.fps_mark[0] + 1.0:
            df = (frames - self.fps_mark[1]) & 0xFFFFFFFF
            self.fps = df / (now - self.fps_mark[0])
        self.fps_mark = (now, frames)
        if self.fps_first is None:
            self.fps_first = (now, frames)
        n = b[47]
        rows, off, out = [], 48, []
        for _ in range(n):
            if off + 7 > len(b):
                break
            idx, kind, med, mn, gp = struct.unpack(">BBHHB", b[off:off + 7])
            off += 7
            row = dict(idx=idx, kind=kind, off_med=_opt(med), off_min=_opt(mn), gaps=gp, drift=None)
            first = self.first_off.get(idx)
            if row["off_min"] is None or not kind:
                self.first_off.pop(idx, None)
            elif first is None or first[1] != kind:
                self.first_off[idx] = (now, kind, row["off_min"])
            elif now - first[0] >= 20.0:
                d = ((row["off_min"] - first[2] + 0x8000) & 0xFFFF) - 0x8000
                row["drift"] = round(d * 60.0 / (now - first[0]), 1)
            rows.append(row)
        self.sat = dict(frames=frames, fps=fps, rtt_n=rn, rtt_min=_opt(rmin), rtt_med=_opt(rmed), rtt_p90=_opt(rp90),
                        up_Bps=up, down_Bps=down, up_pps=upp, down_pps=dnp, bad=bad, gaps=gaps, resends=res,
                        overruns=oe, framing=fe, cts_low=_opt(cts), skipped=skip,
                        steps_per_s=None if steps == LT_UNKNOWN else steps / 10.0, stall_fields=stall,
                        svc_gap_max_us=_opt(gapus), draw_us_per_s=_opt(drawus), ctl_up_Bps=cup, ctl_down_Bps=cdn,
                        peers=rows)
        self.sat_t = now
        if self.L:
            for r in rows:
                p = self.L._peer_by_idx(r["idx"])
                r["name"] = p.name if p is not None else "#%d" % r["idx"]
                if p is not None and r["off_med"] is not None:
                    out.append(p.hid + struct.pack(">HH", r["off_med"], _u16(r["off_min"])))
            body = bytes([LTD_REPORT, len(out)]) + b"".join(out)
            for r in rows:
                p = self.L._peer_by_idx(r["idx"])
                if p is not None and p.state == "linked":
                    self.L._send(D_LT, body, p)
        ms = 1000.0 / (fps or 60)
        log.info("link test, Saturn's numbers: round trip %s fields (min/med/p90, n %d; %s ms median), up %d B/s %d/s, "
                 "down %d B/s %d/s, bad %d, lost %d, resent %d, overruns %d, framing %d, CTS low %s, not sent %d, "
                 "steps %s/s, stalled %d fields, UART gap max %s us, drawing %s us/s, control %d/%d B/s; peers %s",
                 "/".join("-" if x is None else str(x) for x in (self.sat["rtt_min"], self.sat["rtt_med"],
                                                                  self.sat["rtt_p90"])), rn,
                 "-" if self.sat["rtt_med"] is None else "%.0f" % (self.sat["rtt_med"] * ms), up, upp, down, dnp, bad,
                 gaps, res, oe, fe, "unknown" if cts == LT_UNKNOWN else cts, skip,
                 "-" if steps == LT_UNKNOWN else "%.1f" % (steps / 10.0), stall,
                 "unknown" if gapus == LT_UNKNOWN else gapus, "unknown" if drawus == LT_UNKNOWN else drawus, cup, cdn,
                 self._peer_text(rows) or "none")
        row = dict(src="saturn", rtt_unit="fields", peers=self._peer_text(rows))
        row.update({k: self.sat[k] for k in LT_CSV if k in self.sat and k != "peers"})
        self._csv(row)

    def _peer_text(self, rows):
        out = []
        for r in rows:
            mine = self.offs.get(self._hid(r["idx"]))
            rtt = self.peer_rtt(r, mine)
            out.append("%s:%s med %s min %s rtt %s drift %s lost %d" % (
                r.get("name") or "#%d" % r["idx"], ("-", "saturn", "echo")[min(r["kind"], 2)], r["off_med"],
                r["off_min"], "-" if rtt is None else rtt, "-" if r.get("drift") is None else r["drift"], r["gaps"]))
        return "; ".join(out)

    def _hid(self, idx):
        p = self.L._peer_by_idx(idx) if self.L else None
        return p.hid if p is not None else None

    def peer_rtt(self, row, theirs):
        """Saturn-to-Saturn round trip in fields: a reflected peer's offset is the round trip itself; two Saturns'
        offsets of each other add up to it (their clocks cancel). None when unknown."""
        if row["off_med"] is None:
            return None
        if row["kind"] == 2:
            return row["off_med"]
        if row["kind"] == 1 and theirs and self.clock() - theirs[2] < LT_FRESH_S:
            return ((row["off_med"] + theirs[0] + 0x8000) & 0xFFFF) - 0x8000
        return None

    # -- the peers --

    def on_datagram(self, p, body):
        if not body:
            return
        now = self.clock()
        kind = body[0]
        if kind >= 0x10:  # lab mode hook (helper/lab_mode.py): lab helpers' datagrams (an older helper ignores them)
            if self.agent_notes and self.agent_notes.on_datagram(p, body):
                return
            if agent_note_msg(body) is not None:    # no --agent-notes: dropped, and never the lab's
                return
            if self.lab:
                self.lab.on_datagram(p, body)
            return
        if kind == LTD_DATA and len(body) >= 7:
            fl, seq = body[1], body[2]
            t, n = struct.unpack(">HH", body[3:7])
            if self.active and p.idx in self.cfg["peers"]:
                self.from_peer[p.hid] = (1, now)
                self._to_saturn(lt_pack(LT_PEER, bytes([p.idx, seq, t >> 8, t & 0xFF, 0]), max(8, min(n, LT_MAX))))
                self.win["peer_pkts"] += 1
            elif fl & LTD_WANT_REFLECT:
                self.L._send(D_LT, bytes([LTD_REFLECT, seq]) + struct.pack(">HH", t, n), p)
                self.reflected += 1
        elif kind == LTD_REFLECT and len(body) >= 6:
            seq = body[1]
            t, n = struct.unpack(">HH", body[2:6])
            if self.active and p.idx in self.cfg["peers"]:
                self.from_peer[p.hid] = (2, now)
                self._to_saturn(lt_pack(LT_PEER, bytes([p.idx, seq, t >> 8, t & 0xFF, 1]), max(8, min(n, LT_MAX))))
                self.win["peer_pkts"] += 1
        elif kind == LTD_REPORT and len(body) >= 2:
            for k in range(body[1]):
                row = body[2 + 12 * k:14 + 12 * k]
                if len(row) == 12 and self.L and row[:8] == self.L.hid:
                    med, mn = struct.unpack(">HH", row[8:])
                    self.offs[p.hid] = (med, _opt(mn), now)

    def _linked(self):
        return sorted((p for p in self.L.peers.values() if p.state != "gone"), key=lambda p: p.idx) if self.L else []

    def _peers_body(self):
        rows = []
        now = self.clock()
        for p in self._linked():
            fl = (LTP_IN if p.idx in self.cfg["peers"] else 0) | (LTP_LOST if p.state != "linked" else 0)
            got = self.from_peer.get(p.hid)
            if got and now - got[1] < LT_FRESH_S:
                fl |= LTP_SATURN if got[0] == 1 else LTP_REFLECTS
            nb = (p.name or "?").encode("ascii", "replace")[:12]
            rows.append(bytes([p.idx, fl, len(nb)]) + nb)
            if len(rows) == MAX_PEERS:
                break
        return bytes([len(rows)]) + b"".join(rows)

    # -- every few seconds --

    def next_due(self):
        if not self.active:
            return None
        return max(0.0, min(self.next_report, max(self.peers_at + LT_PEERS_MIN_S, self.peers_wake)) - self.clock())

    def tick(self):
        if not self.active:
            return
        now = self.clock()
        if now >= self.peers_at + LT_PEERS_MIN_S:
            body = self._peers_body()
            if body != self.peers_sig or now >= self.peers_at + LT_PEERS_S:
                self.peers_sig, self.peers_at, self.peers_wake = body, now, 0.0
                self._ctl_out(LTC_PEERS, body)
            else:
                # Unchanged: every step still looks (a peer's packet or state change goes out on the step that brought
                # it), but nothing wakes select for it until the resend or a peer's packets going stale.
                stale = [t + LT_FRESH_S for _, t in self.from_peer.values() if now - t < LT_FRESH_S]
                self.peers_wake = min([self.peers_at + LT_PEERS_S] + stale)
        if now < self.next_report:
            return
        self.next_report = now + LT_REPORT_S
        dt = max(1e-3, now - self.win_t)
        w, self.win, self.win_t = self.win, collections.Counter(), now
        n, mn, med, p90 = lt_stats([r for t, r in self.hrtt if now - t < LT_SAMPLE_S])
        ms = (lambda x: None if x is None else x * 1000.0)
        rows = []
        for idx in self.cfg["peers"]:
            p = self.L._peer_by_idx(idx) if self.L else None
            o = self.offs.get(p.hid) if p is not None else None
            if o and now - o[2] < LT_FRESH_S:
                rows.append(bytes([idx]) + struct.pack(">HH", o[0], _u16(o[1])))
        self.helper_view = dict(up_Bps=w["rx"] / dt, down_Bps=w["tx"] / dt, up_pps=w["up_pkts"] / dt,
                                echoes_per_s=w["echoes"] / dt, peer_pkts_per_s=w["peer_pkts"] / dt,
                                ctl_up_Bps=w["ctl_rx"] / dt, ctl_down_Bps=w["ctl_tx"] / dt, bad=self.tot["bad"],
                                gaps=self.tot["gaps"], resends=self.tot["dups"], dropped_per_s=w["dropped"] / dt,
                                dropped=self.tot["dropped"], rtt_n=n, rtt_min=ms(mn),
                                rtt_med=ms(med), rtt_p90=ms(p90), reflected=self.reflected,
                                saturn_fps=None if self.fps is None else round(self.fps, 3),
                                saturn_fps_run=self._fps_run(now))
        h = self.helper_view
        self._ctl_out(LTC_HREPORT, struct.pack(">HHHHHHHHH", _u16(h["up_Bps"]), _u16(h["down_Bps"]), _u16(h["bad"]),
                                               _u16(h["gaps"]), _u16(h["resends"]), n, _u16(h["rtt_min"]),
                                               _u16(h["rtt_med"]), _u16(h["rtt_p90"])) +
                      bytes([len(rows)]) + b"".join(rows))
        log.info("link test, helper's numbers: round trip %s ms (min/med/p90, n %d: echo sent -> the Saturn's next "
                 "packet, less the fields it held it), from the Saturn %.0f B/s %.1f/s, to it %.0f B/s (%.1f echoes/s, "
                 "%.1f peer packets/s), control %.0f/%.0f B/s, bad %d, lost %d, resent %d, reflected for peers %d, "
                 "not sent (line full) %.1f/s, Saturn fields/s %s",
                 "/".join("-" if x is None else "%.0f" % x for x in (h["rtt_min"], h["rtt_med"], h["rtt_p90"])), n,
                 h["up_Bps"], h["up_pps"], h["down_Bps"], h["echoes_per_s"], h["peer_pkts_per_s"], h["ctl_up_Bps"],
                 h["ctl_down_Bps"], h["bad"], h["gaps"], h["resends"], self.reflected, h["dropped_per_s"],
                 "unknown" if self.fps is None else "%.3f" % self.fps)
        self._csv(dict(src="helper", connect=self.connect, rtt_n=n, rtt_min=h["rtt_min"], rtt_med=h["rtt_med"],
                       rtt_p90=h["rtt_p90"], rtt_unit="ms", up_Bps=h["up_Bps"], down_Bps=h["down_Bps"],
                       up_pps=h["up_pps"], down_pps=h["echoes_per_s"] + h["peer_pkts_per_s"], bad=h["bad"],
                       gaps=h["gaps"], resends=h["resends"], ctl_up_Bps=h["ctl_up_Bps"],
                       ctl_down_Bps=h["ctl_down_Bps"], peers="reflected %d" % self.reflected))

    def _fps_run(self, now):
        """The Saturn's video fields per second of our clock since its first REPORT (the drift's referent)."""
        if self.fps_first is None or self.fps_mark is None or self.fps_mark[0] - self.fps_first[0] < 10.0:
            return None
        return round(((self.fps_mark[1] - self.fps_first[1]) & 0xFFFFFFFF) / (self.fps_mark[0] - self.fps_first[0]), 3)

    # -- the log file and the page --

    def _csv(self, row):
        if not self.log_path:
            return
        c = self.cfg
        base = dict(utc=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".%03dZ" % (int(time.time() * 1000) % 1000),
                    size=c["size"], rate=LT_RATES[c["rate"]] if c["rate"] < len(LT_RATES) else c["rate"],
                    dir=LT_DIRS[c["dir"]] if c["dir"] < len(LT_DIRS) else c["dir"],
                    mode="free" if not c["mode"] else "lockstep %d" % LT_DELAYS[min(c["mode"], len(LT_DELAYS)) - 1],
                    players=len(c["peers"]))
        base.update({k: v for k, v in row.items() if v is not None})
        try:
            if os.path.exists(self.log_path) and os.path.getsize(self.log_path) > LT_LOG_MAX:
                os.replace(self.log_path, self.log_path + ".1")
            new = not os.path.exists(self.log_path)
            with open(self.log_path, "a") as f:
                if new:
                    f.write(",".join(LT_CSV) + "\n")
                f.write(",".join(self._cell(base.get(k, "")) for k in LT_CSV) + "\n")
        except OSError as e:
            log.warning("link test log %s: %s", self.log_path, e)
            self.log_path = None

    @staticmethod
    def _cell(v):
        if isinstance(v, float):
            v = "%.1f" % v
        v = str(v)
        return '"%s"' % v.replace('"', "'") if any(ch in v for ch in ',"\n') else v

    def view(self):
        """The page's link test section, or None before any has run."""
        if not self.seen:
            return None
        now = self.clock()
        c = self.cfg
        players = []
        for p in self._linked():
            got = self.from_peer.get(p.hid)
            kind = got[0] if got and now - got[1] < LT_FRESH_S else 0
            players.append(dict(id=p.hid.hex(), name=p.name or "?", idx=p.idx, linked=p.state == "linked",
                                selected=p.idx in c["peers"], kind=("", "Saturn", "helper echo")[kind]))
        sat = dict(self.sat) if self.sat else None
        if sat:
            sat["peers"] = [dict(r, rtt=self.peer_rtt(r, self.offs.get(self._hid(r["idx"])))) for r in sat["peers"]]
            sat["age"] = round(now - self.sat_t, 1)
            sat["ms_per_field"] = round(1000.0 / (sat["fps"] or 60), 2)
        return {"active": self.active, "seconds": round((self.ended or now) - self.since), "connect": self.connect or None,
                "dial": self.dial or None, "cfg": dict(c, rate_text=LT_RATES[c["rate"]] if c["rate"] < len(LT_RATES)
                                                     else "?", text=self.cfg_text()),
                "options": {"sizes": [6, 8, 16, 32, 64, 128, 256, 512, 1024], "rates": list(LT_RATES),
                            "dirs": list(LT_DIRS), "modes": ["free"] + ["lockstep %d" % d for d in LT_DELAYS],
                            "ec": list(LT_EC), "comp": list(LT_COMP), "mod": list(LT_MOD), "rep": list(LT_REP)},
                "players": players, "saturn": sat, "helper": self.helper_view, "sweep": self.sweep[-40:],
                "log": self.log_path}

    def set_from_page(self, req):
        """(HTTP status, reply): knobs from the page, sent to the Saturn as SET; it applies them and its CFG follows."""
        if not self.active:
            return 409, {"ok": False, "error": "No link test is running on your Saturn."}
        c = dict(self.cfg)
        try:
            for k, top in (("run", 1), ("rate", len(LT_RATES) - 1), ("dir", 2), ("mode", len(LT_DELAYS)),
                           ("ec", len(LT_EC) - 1), ("comp", len(LT_COMP) - 1), ("mod", len(LT_MOD) - 1),
                           ("rep", len(LT_REP) - 1)):
                if k in req:
                    v = int(req[k])
                    if not 0 <= v <= top:
                        raise ValueError(k)
                    c[k] = v
            if "size" in req:
                c["size"] = int(req["size"])
                if not 6 <= c["size"] <= LT_MAX:
                    raise ValueError("size")
            if "toggle" in req:
                hid = bytes.fromhex(req["toggle"])
                p = self.L.peers.get(hid) if self.L else None
                if p is None:
                    raise ValueError("player")
                c["peers"] = [i for i in c["peers"] if i != p.idx] if p.idx in c["peers"] else c["peers"] + [p.idx]
            action = LT_ACTIONS.get(req.get("action"), 0) if req.get("action") else 0
            if req.get("action") and not action:
                raise ValueError("action")
            if req.get("action") == "redial_defaults":
                c.update(ec=0, comp=0, mod=0, rep=0)
        except (KeyError, ValueError, TypeError):
            return 400, {"ok": False, "error": "Bad request."}
        body = bytes([action]) + struct.pack(">BHBBBBBBBB", c["run"], c["size"], c["rate"], c["dir"], c["mode"],
                                             c["ec"], c["comp"], c["mod"], c["rep"], len(c["peers"])) + \
            bytes(c["peers"][:MAX_PEERS])
        if not self._ctl_out(LTC_SET, body):
            return 409, {"ok": False, "error": "The Saturn's call is not taking it."}
        self.cfg = c                    # the Saturn's CFG confirms it a round trip later; the next action builds on this
        log.info("link test: the page asks %s%s", json.dumps({k: v for k, v in req.items() if k != "op"}),
                 " (applied by the Saturn; its CFG follows)")
        return 200, {"ok": True}


# ---- notes: a line of text from a player's page to its room, or to the lobby (notes/design.md, Notes) ----

NOTE_MAX = 80
NOTE_KEEP = 20
NOTE_BURST, NOTE_RATE = 5, 1.0      # per sender: a burst of 5, then one a second; the rest are dropped and counted
NOTE_COPIES = 2                     # each note goes twice (the link does not resend); the receiver drops the copy
NOTE_SEEN = 64


def note_text(s):
    return "".join(c if " " <= c <= "~" else "?" for c in s).strip()


class Notes:
    def __init__(self, links):
        self.L = links  # type: Links
        self.seq = struct.unpack(">I", os.urandom(4))[0]    # a restarted helper's notes are not taken for copies
        self.ring = collections.deque(maxlen=NOTE_KEEP)
        self.n = 0
        self.buckets = {}               # helper id -> (tokens, when)
        self.seen = {}                  # helper id -> its last NOTE_SEEN sequence numbers
        self.dropped = self.copies = 0

    def _allow(self, hid, now):
        tokens, t = self.buckets.get(hid, (NOTE_BURST, now))
        tokens = min(NOTE_BURST, tokens + (now - t) * NOTE_RATE)
        ok = tokens >= 1
        self.buckets[hid] = (tokens - 1 if ok else tokens, now)
        return ok

    def _room_of(self, hid, room):
        """The room a note belongs to: a room note goes to its sender's room alone, so that is ours; -1: we have left it.
        None: the lobby."""
        r = self.L.rooms.room()
        return None if not room else r.rid if r is not None and hid in r.members else -1

    def _keep(self, hid, text, room):
        self.n += 1
        self.ring.append({"n": self.n, "t": int(self.L.wall()), "id": hid.hex(), "from": self.L.rooms.name_of(hid),
                          "me": hid == self.L.hid, "room": room, "rid": self._room_of(hid, room), "text": text})

    def recipients(self):
        """(peers, room): our room's other members when we are in one, else every linked peer the lobby shows."""
        L, R = self.L, self.L.rooms
        r = R.room()
        if r is not None:
            return [L.peers[h] for h in r.members if h != L.hid and h in L.peers and R.linked(h)], True
        return [p for p in L.view.shown() if p.state == "linked" and p.sess is not None], False

    def from_page(self, req):
        text = req.get("text")
        if not isinstance(text, str) or not note_text(text):
            return 400, {"ok": False, "error": "Write a note first."}
        text = note_text(text)
        if len(text) > NOTE_MAX:
            return 400, {"ok": False, "error": "A note is at most %d characters." % NOTE_MAX}
        L = self.L
        L.presence.touch()
        to, room = self.recipients()
        if not to:
            return 409, {"ok": False, "error": "Nobody to send it to."}
        if not self._allow(L.hid, L.clock()):
            return 409, {"ok": False, "error": "Too many notes: wait a second."}
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        body = struct.pack(">IB", self.seq, 1 if room else 0) + _pack_str(text, NOTE_MAX)
        for _ in range(NOTE_COPIES):
            for p in to:
                L._send(D_NOTE, body, p)
        self._keep(L.hid, text, room)
        log.info("note to %s: %s", ", ".join(p.name or p.label() for p in to), text)
        return 200, {"ok": True, "arg": len(to)}

    def on_datagram(self, p, body):
        if len(body) < 6:
            return
        seq, scope = struct.unpack(">IB", body[:5])
        raw, _ = _lenstr(body, 5, NOTE_MAX)
        if raw is None:
            return
        seen = self.seen.setdefault(p.hid, collections.deque(maxlen=NOTE_SEEN))
        if seq in seen:
            self.copies += 1
            return
        seen.append(seq)
        if not self._allow(p.hid, self.L.clock()):
            self.dropped += 1
            log.debug("note from %s dropped: too many", p.label())
            return
        text = note_text(_ascii(raw))
        if text:
            self._keep(p.hid, text, bool(scope & 1))
            log.info("note from %s: %s", self.L.rooms.name_of(p.hid), text)

    def view(self):
        """Only the notes of our own room, or the lobby's when we are in none."""
        mine = self.L.rooms.mine if self.L.rooms.room() is not None else None
        return {"notes": [n for n in self.ring if n["rid"] == mine], "notes_dropped": self.dropped}


LTD_LAB_SYNC = 0x10         # lab_mode.py's JSON kind of D_LT; a helper without --lab ignores D_LT kinds >= 0x10
AGENT_NOTE_MAX = 1024       # bytes of UTF-8
AGENT_NOTE_RESEND_S, AGENT_NOTE_TRIES = 1.0, 10
AGENT_NOTE_WATCH_S = 1.0
AGENT_NOTE_SEEN = 256
AGENT_NOTE_BURST, AGENT_NOTE_RATE = 20, 2.0     # per sender; a note over it is not acked, so it comes again
AGENT_NOTE_IN, AGENT_NOTE_OUT = "note.in", "note.out"
AGENT_NOTE_IN_MAX = 1 << 20     # bytes of note.in; a note past it starts a new file, the full one kept as note.in.1


def agent_note_text(s):
    """s with control characters as spaces, or None: empty, not text, or over AGENT_NOTE_MAX bytes."""
    if not isinstance(s, str):
        return None
    s = "".join(" " if unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") else c for c in s).strip()
    return s if s and len(s.encode("utf-8")) <= AGENT_NOTE_MAX else None


def agent_note_msg(body):
    """The {"op": "note"} or {"op": "note_ack"} in a D_LT body of kind LTD_LAB_SYNC, else None."""
    if body[:1] != bytes([LTD_LAB_SYNC]) or b'"note' not in body:
        return None
    try:
        m = json.loads(body[1:].decode("utf-8"))
    except ValueError:
        return None
    return m if isinstance(m, dict) and m.get("op") in ("note", "note_ack") else None


class AgentNotes:
    """Text between the agents driving two helpers (--agent-notes; off otherwise): `ctl note TEXT` or a line appended
    to note.out goes to the lab peer (else every linked peer) as an LTD_LAB_SYNC {"op": "note"}, resent until acked;
    one received is appended to note.in as "time, the sender's helper id, the name it gave, text" and acked."""

    def __init__(self, links, state_dir, lab=lambda: None):
        self.L = links  # type: Links
        self.lab, self.clock = lab, links.clock
        self.in_path = os.path.join(state_dir, AGENT_NOTE_IN)
        self.out_path = os.path.join(state_dir, AGENT_NOTE_OUT)
        self.id = struct.unpack(">I", os.urandom(4))[0]     # a restarted helper's ids are not taken for copies
        self.pending = collections.OrderedDict()            # id -> {"m", "to": {hid: tries}, "t": next send}
        self.seen, self.buckets = {}, {}
        self.watch_t = self.clock()
        try:
            st = os.stat(self.out_path)
            self.out_pos, self.out_ino = st.st_size, st.st_ino     # what was there before we started is not sent
        except OSError:
            self.out_pos, self.out_ino = 0, None
        self.out_tail = b""

    def recipients(self):
        lab = self.lab()
        p = lab.peer() if lab is not None else None
        if p is not None:
            return [p]
        return [p for p in self.L.peers.values() if p.state == "linked" and p.sess is not None]

    def me(self):
        lab = self.lab()
        name = self.L.local.get("name") or self.L.hid.hex()[:8]
        return name + ("/" + lab.label if lab is not None and getattr(lab, "label", None) else "")

    def send(self, text):
        """(True, what was sent) or (False, why not); it goes out from tick()."""
        t = agent_note_text(text)
        if t is None:
            return False, "a note is 1-%d bytes of UTF-8 text" % AGENT_NOTE_MAX
        to = self.recipients()
        if not to:
            return False, "no linked helper to send it to"
        self.id = (self.id + 1) & 0xFFFFFFFF
        m = {"op": "note", "id": self.id, "from": self.me(), "text": t}
        self.pending[self.id] = {"m": m, "to": dict((p.hid, 0) for p in to), "t": self.clock()}
        names = ", ".join(p.name or p.label() for p in to)
        log.info("note %d to %s: %s", self.id, names, t)
        return True, "note %d to %s" % (self.id, names)

    def _send(self, p, m):
        self.L._send(D_LT, bytes([LTD_LAB_SYNC]) + json.dumps(m, ensure_ascii=False).encode("utf-8"), p)

    def tick(self):
        now = self.clock()
        if now >= self.watch_t + AGENT_NOTE_WATCH_S:
            self.watch_t = now
            self._watch()
        for nid, n in list(self.pending.items()):
            if now < n["t"]:
                continue
            n["t"] = now + AGENT_NOTE_RESEND_S
            for hid, tries in list(n["to"].items()):
                p = self.L.peers.get(hid)
                if tries >= AGENT_NOTE_TRIES:
                    log.warning("note %d: no ack from %s after %d tries", nid, p.label() if p else hid.hex(), tries)
                    del n["to"][hid]
                    continue
                n["to"][hid] = tries + 1
                if p is not None and p.state == "linked":
                    self._send(p, n["m"])
            if not n["to"]:
                del self.pending[nid]

    def next_due(self):
        due = [self.watch_t + AGENT_NOTE_WATCH_S] + [n["t"] for n in self.pending.values()]
        return max(0.0, min(due) - self.clock())

    def _watch(self):
        try:
            st = os.stat(self.out_path)
        except OSError:
            self.out_pos, self.out_ino, self.out_tail = 0, None, b""
            return
        if st.st_ino != self.out_ino or st.st_size < self.out_pos:     # a new or truncated file: from its start
            self.out_pos, self.out_ino, self.out_tail = 0, st.st_ino, b""
        if st.st_size == self.out_pos:
            return
        try:
            with open(self.out_path, "rb") as f:
                f.seek(self.out_pos)
                data = f.read(64 * AGENT_NOTE_MAX)
        except OSError as e:
            log.warning("note.out: %s", e)
            return
        self.out_pos += len(data)
        lines = (self.out_tail + data).split(b"\n")
        self.out_tail = lines.pop()[:4 * AGENT_NOTE_MAX]
        for raw in lines:
            text = raw.decode("utf-8", "replace")
            if text.strip():
                ok, what = self.send(text)
                if not ok:
                    log.warning("note.out: %s: %r not sent", what, text[:80])

    def _allow(self, hid, now):
        tokens, t = self.buckets.get(hid, (AGENT_NOTE_BURST, now))
        tokens = min(AGENT_NOTE_BURST, tokens + (now - t) * AGENT_NOTE_RATE)
        ok = tokens >= 1
        self.buckets[hid] = (tokens - 1 if ok else tokens, now)
        return ok

    def on_datagram(self, p, body):
        """True if body was a note or its ack (LinkTest's D_LT kinds >= 0x10, before the lab's)."""
        m = agent_note_msg(body)
        if m is None:
            return False
        nid = m.get("id")
        if not isinstance(nid, int) or isinstance(nid, bool):
            return True
        if m["op"] == "note_ack":
            n = self.pending.get(nid)
            if n is not None and n["to"].pop(p.hid, None) is not None:
                log.info("note %d acked by %s", nid, p.name or p.label())
                if not n["to"]:
                    del self.pending[nid]
            return True
        text = agent_note_text(m.get("text"))
        if text is None:
            return True
        seen = self.seen.setdefault(p.hid, collections.deque(maxlen=AGENT_NOTE_SEEN))
        if nid not in seen:
            if not self._allow(p.hid, self.clock()):
                return True
            frm = re.sub(r"\s+", "_", agent_note_text(m.get("from")) or "") or p.name or p.hid.hex()[:8]
            # p.hid is the link's (every datagram is MAC'd under its session); frm is only what the note says
            line = "%s %s %s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.L.wall())), p.hid.hex(),
                                      frm, text)
            try:
                if os.path.exists(self.in_path) and \
                        os.path.getsize(self.in_path) + len(line.encode("utf-8")) > AGENT_NOTE_IN_MAX:
                    os.replace(self.in_path, self.in_path + ".1")
                with open(self.in_path, "a", encoding="utf-8") as f:
                    f.write(line)
            except OSError as e:
                log.warning("note from %s not kept: %s", frm, e)
                return True             # not acked: it comes again
            seen.append(nid)
            log.info("note from %s: %s", frm, text)
        self._send(p, {"op": "note_ack", "id": nid})
        return True


def save_crc(save):
    """A save's checksum on the wire: sbc.c's sbc_disc_id, CRC-32 with 0 taken as 1."""
    return zlib.crc32(save) & 0xFFFFFFFF or 1


def save_unpack(packed, total):
    """The `total` bytes that `packed` stands for, or None when it is broken or stands for another length."""
    out, at, n = bytearray(), 0, len(packed)
    while at < n:
        c = packed[at]
        at += 1
        if c < 0x80:
            if at + c + 1 > n:
                return None
            out += packed[at:at + c + 1]
            at += c + 1
        else:
            size = c - 0x80 + SAVE_COPY_MIN
            if at + 2 > n:
                return None
            back = packed[at] << 8 | packed[at + 1]
            at += 2
            if not 0 < back <= len(out):
                return None
            piece = out[len(out) - back:len(out) - back + size]
            out += (piece * (size // back + 1))[:size]
        if len(out) > total:
            return None
    return bytes(out) if len(out) == total else None


def save_pack(save):
    """save packed, or save itself when that is no shorter."""
    out, plain, seen, at, n = bytearray(), bytearray(), {}, 0, len(save)
    longest = 0x7F + SAVE_COPY_MIN
    while at < n:
        room, size, back = min(longest, n - at), 0, 0
        for was in reversed(seen.get(save[at:at + SAVE_COPY_MIN], ())[-SAVE_LOOKS:]):
            if size == room:
                break
            if save[was:was + size + 1] != save[at:at + size + 1]:
                continue
            while size < room and save[was + size] == save[at + size]:
                size += 1
            back = at - was
        step = max(size, 1)
        for p in range(at, min(at + step, n - SAVE_COPY_MIN + 1)):
            seen.setdefault(save[p:p + SAVE_COPY_MIN], []).append(p)
        if not size:
            plain += save[at:at + 1]
        if plain and (size or len(plain) == 0x80 or at + 1 == n):
            out.append(len(plain) - 1)
            out += plain
            plain = bytearray()
        if size:
            out += struct.pack(">BH", 0x80 + size - SAVE_COPY_MIN, back)
        at += step
        if len(out) >= n:
            break
    out = bytes(out)
    return out if len(out) < n and save_unpack(out, n) == save else save


class OurGames:
    """The games our own Saturn can load: the list its menu sent (MY_GAMES), else what is in this computer's online
    folders; and that list as the menu and the page show it, in a room and with a partner."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.from_saturn = None  # type: dict[int, str]  # from MY_GAMES: used instead of the online folders
        self.part = {}
        self.file_pairs = {}            # match id -> GameShelf.disc_now when that game was last picked
        self.list_key, self.list_gen = None, random.randrange(256)
        self.list_gens = Generations()

    def forget(self):
        """Our Saturn has no list of its own any more: the online folders' again."""
        self.from_saturn, self.part = None, {}

    def new_program(self):
        """HELLO: a page of the list from another call is no part of this one's."""
        self.part = {}

    def mine(self):
        """([(id, title)], plain): the client's MY_GAMES list when it sent one, else the online folders'."""
        if self.links and self.links.card_unread:
            return [], True
        if self.from_saturn is not None:
            return sorted(self.from_saturn.items(), key=lambda kv: (kv[1], kv[0])), False
        return self.helper.shelf.listing(), self.helper.shelf.plain()

    def source(self):
        listing, plain = self.mine()
        key = (self.from_saturn is not None, plain, tuple(listing))
        if key != self.list_key:
            self.list_key, self.list_gen = key, (self.list_gen + 1) & 0xFF
        return self.list_gen, listing, plain

    def file_ids(self, game, fresh=False):
        """The pair of the disc file here that our Saturn would play game from, for a listed game; None: it loads its
        own."""
        if not ROOM_PROGRAMS.get(game) or self.from_saturn is not None or self.helper.saturn_caps & CAP_LOADS_DISCS:
            return None
        if fresh or self.file_pairs.get(game) is None:
            self.file_pairs[game] = self.helper.shelf.disc_now(game)
        return self.file_pairs[game]

    def busy(self):
        return self.from_saturn is None and self.helper.shelf.busy

    def _ours(self):
        """{id: title}: our list; with none, the disc in our Saturn."""
        listing, plain = self.mine()
        return dict(listing) if not plain else {self.helper.game: self.helper.title} if self.helper.game else {}

    def room_rows(self):
        """GAMES rows in our room: every game we or a member list, 01 we have it, 02 another member has it, 04 every
        member has it; ours first, then the rest."""
        R = self.links.rooms
        r = R.room()
        titles = self._ours()
        counted = R.who_plays.counted(r)
        for h in r.members:
            p = self.links.peers.get(h)
            if p is not None and p.games:
                for g, t in p.games.items():
                    titles.setdefault(g, t)
        rows = []
        for g, t in titles.items():
            fl = GAME_HERE if R.who_plays.has_game(self.links.hid, g) else 0
            fl |= GAME_THEIRS if any(h != self.links.hid and R.who_plays.has_game(h, g) for h in r.members) else 0
            fl |= GAME_PLAYABLE if all(R.who_plays.has_game(h, g) for h in counted) else 0
            rows.append((g, fl, t))
        rows.sort(key=lambda x: (not x[1] & GAME_HERE, not x[1] & GAME_PLAYABLE, x[2], x[0]))
        return rows

    def pick_list(self):
        """(rows, gen) for GAMES to a lobby Saturn: in a room, the room's (room_rows); with a partner, the pair's list,
        playable first."""
        if self.links and self.links.rooms.room() is not None:
            rows = self.room_rows()
            return rows, self.list_gens("pick", (0x100, rows))
        p = self.links.partner.peer() if self.links else None
        if p is None:
            rows = [(gid, GAME_HERE | GAME_PLAYABLE, t) for gid, t in self.mine()[0]]
        else:
            rows = pick_rows(self._ours(), self.links.lists.of_peer(p))
        return rows, self.list_gens("pick", (p.idx if p else 0, rows))

    def of_player(self, idx):
        """(rows, gen, busy) for GAMES with a player's number: that player's games, those we have too first."""
        p = self.links._peer_by_idx(idx)
        theirs, busy = self.links.lists.of_card(p) if p else ({}, False)
        rows = [row for row in pick_rows(self._ours(), theirs) if row[1] & GAME_THEIRS]
        return rows, self.list_gens("player", (idx, rows)), busy

    def on_my_games(self, call, seq, body):
        if call.get("was_reset") and len(body) >= 5:    # its one game: the card's list stays for the menu
            return encode(T_OK, seq, bytes([0, min(body[3] + body[4], 255)]))
        if len(body) < 5:
            return self.helper.error(seq, E_BAD_BODY)
        gen, flags, total, start, n = body[:5]
        if flags & (MYG_UNREAD | MYG_CLEAR) and self.links:
            self.links.card_unread = bool(flags & MYG_UNREAD)
        if flags & MYG_UNREAD:
            log.info("MY_GAMES: the Saturn's card did not answer")
            self.forget()
            return self.helper.ok(seq)
        if flags & MYG_CLEAR:
            if self.from_saturn is not None:
                log.info("MY_GAMES: cleared; the online folders' list again")
            self.forget()
            return self.helper.ok(seq)
        off, part = 5, []
        for _ in range(n):
            if off + 5 > len(body):
                return self.helper.error(seq, E_BAD_BODY)
            gid = struct.unpack(">I", body[off:off + 4])[0]
            t, off = _lenstr(body, off + 4, TITLE_MAX)
            if t is None:
                return self.helper.error(seq, E_BAD_BODY)
            part.append((gid, _ascii(t).upper()))
        if start + n > total:
            return self.helper.error(seq, E_BAD_BODY)
        if self.part.get("gen") != gen:
            self.part = {"gen": gen}
        self.part[start] = part
        got = sum(len(v) for k, v in self.part.items() if k != "gen")
        if got >= total:
            self.from_saturn = {g: t for k, v in self.part.items() if k != "gen" for g, t in v if g}
            self.part = {}
            if self.links:
                self.links.card_unread = False
            log.info("MY_GAMES: %d game%s from the Saturn%s", len(self.from_saturn),
                     "" if len(self.from_saturn) == 1 else "s",
                     "".join("\n  %08X %s" % kv for kv in sorted(self.from_saturn.items())))
        return encode(T_OK, seq, bytes([0, min(got, 255)]))


class DiscLaunch:
    """Discs this helper loads itself, on a MiSTer: the game a start or our player picked, the same one again when it
    didn't boot, and Aether's own disc when a game is over."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.lobby = 0                  # the game whose end the pending load_core (the lobby disc's) follows
        self.lobby_loading = False      # that load_core went out: the lobby disc is coming (until its HELLO)
        self.own_back = False           # that load_core's disc is the game's own: no lobby disc here
        self.press_reset = False        # that disc did not load: only its player's Reset brings our Saturn back
        self.at = self.until = None
        self.waited = False

    def new_program(self):
        """HELLO: a disc is there, so none is on its way."""
        self.at, self.lobby, self.lobby_loading = None, 0, False
        self.own_back = self.press_reset = False

    def for_start(self, game, what="partner's pick"):
        """The partner picked game (or our room started it): load it here when we can (a MiSTer with the disc), else
        our player puts it in."""
        L = self.links
        if game == self.helper.game and (L is None or (L.presence.here and L.local["where"] == W_SWITCHBOARD)):
            if self.at is not None and self.lobby:
                self.at, self.lobby = None, 0     # the start is for this disc: no lobby reload
                log.info("%s %08X: this disc; the lobby reload is off", what, game)
            return
        if self.own_back and game == self.helper.game and (self.at is not None or self.lobby_loading):
            log.info("%s %08X: its disc is loading already", what, game)
            if L:
                L.partner.want_launch = True
                L.presence.loading = self.lobby_loading      # else go says so
                L._info_all()
            return
        if self.helper.saturn_caps & CAP_LOADS_DISCS:
            if self.helper.our_games.from_saturn is not None and game not in self.helper.our_games.from_saturn:
                log.info("%s %08X: not in the list our Saturn sent", what, game)
                return
            self.helper.loads.next_load = (game, LOAD_PARTNER)
            log.info("%s %08X: our Saturn is told to load it", what, game)
            return
        g = self.helper.shelf.find(game) if self.helper.our_games.from_saturn is None else None
        if self.load_here(g, game, what):
            self.links.partner.want_launch = True
        elif not (g and self.helper.launcher and self.helper.launcher.available()):
            log.info("%s %08X: %s", what, game, "not in our online folder" if not g else "the player swaps the disc")

    def load_here(self, g, game, what):
        """A MiSTer with game's disc (g, its shelf entry) loads it: load_core shortly. False: it cannot."""
        if not (g and self.helper.launcher and self.helper.launcher.available()):
            return False
        try:
            self.helper.launcher.write_mgl(self.helper.shelf.mgl_path(g["cue"]))
        except OSError as e:
            log.warning("%s %08X: cannot write %s: %s", what, game, self.helper.launcher.mgl, e)
            return False
        self.lobby, self.own_back, self.press_reset = 0, False, False
        self.at = self.helper.clock() + LAUNCH_DELAY_S
        self.until, self.waited = self.at + LAUNCH_WAIT_S, False
        log.info("%s %08X %s: loading %s", what, game, g["title"], self.helper.shelf.mgl_path(g["cue"]))
        return True

    def retry_boot(self, game):
        """Our Saturn's game never ran after GO: load its disc again. Returns how, or None (nothing here can)."""
        if self.load_here(self.helper.shelf.find(game) if self.helper.our_games.from_saturn is None else None, game,
                           "boot retry"):
            return "load_core"
        if self.helper.saturn_caps & CAP_LOADS_DISCS or self.helper.loads.from_menu:
            return "LOAD once its switchboard calls back"
        return None

    def start_ended(self, game):
        """The room's start for game ended before it began here: a load not sent yet stays unsent."""
        self.helper.trip.start_ended(game)
        if self.at is not None and not self.lobby:
            self.at = None
            log.info("start of %08X ended: its load is cancelled", game)
        if self.helper.loads.next_load and self.helper.loads.next_load[0] == game:
            self.helper.loads.next_load = None
        if self.links:
            self.links.partner.want_launch = False

    def _way_back(self):
        """(cue, what, own) of the disc that takes our Saturn from its game back to the room: the lobby disc, else its
        game's own (its switchboard shows the room), unless our Saturn is in that switchboard already. None: neither."""
        if self.helper.shelf.lobby:
            return self.helper.shelf.lobby, "the lobby disc", False
        if not self.helper.lobby_return or self.helper.lab or self.helper.in_hello or \
                self.helper.our_games.from_saturn is not None or self.helper.loads.from_menu or \
                self.helper.saturn_caps & CAP_LOADS_DISCS or \
                    (self.links and self.links.local["where"] == W_SWITCHBOARD):
            return None
        g = self.helper.shelf.find(self.helper.game)
        if not (g and os.path.isfile(g["cue"])):
            log.info("no lobby disc, and %08X is not in our online folder: its player must press Reset",
                     self.helper.game)
            return None
        return g["cue"], "its own disc (no lobby disc)", True

    def _own_failed(self, why):
        """The game's own disc did not load for the way back to the room."""
        self.own_back, self.lobby, self.press_reset = False, 0, True
        log.warning("back to the room: %s; our player must press Reset", why)
        if self.links:
            self.links.partner.want_launch = False
            self.links.presence.set_returning(False)

    def game_over(self, game, why):
        """The game our Saturn was in ended (its switchboard came back, or the others left): on a MiSTer, load the
        lobby disc, or without one the game's own. Only while this Saturn is on the call in that game, so another core
        or disc is never replaced."""
        if not (self.helper.lobby_return and game and game == self.helper.game and self.helper.launcher and
                self.helper.launcher.available() and (self.helper.in_hello or self.helper.away_since is None)):
            return
        # lab mode hook (helper/lab_mode.py): the lab loads its own discs (SBLINK after a game step)
        if self.helper.lab:
            log.info("game %08X over (%s): lab mode, so no lobby disc", game, why)
            return
        if self.helper.in_hello and self.helper.saturn_caps & CAP_ROOMS:
            log.info("game %08X over (%s): its switchboard is the lobby panel; no reload", game, why)
            return
        way = self._way_back()
        if way is None or way[2] and self.helper.in_end:    # a call that ended may be a player on to another core
            return
        path = self.helper.shelf.mgl_path(way[0])
        try:
            self.helper.launcher.write_mgl(path)
        except OSError as e:
            log.warning("game over: cannot write %s: %s", self.helper.launcher.mgl, e)
            if way[2]:
                self._own_failed("its own disc cannot be loaded")
            return
        self.own_back = way[2]
        self.at = self.helper.clock() + LOBBY_RETURN_S
        self.until, self.waited, self.lobby = self.at + LAUNCH_WAIT_S, False, game
        log.info("game %08X over (%s): back to %s %s in %.0f s", game, why, way[1], path, LOBBY_RETURN_S)

    def leave_to_room(self):
        """Our Saturn leaves its game for the room: a MiSTer loads the lobby disc, or without one the game's own (True);
        else its hook resets the console, and a Satiator's switchboard is then sent back to the menu (HELLO)."""
        self.helper.loads.return_sent = False
        way = self._way_back() if self.helper.our_games.from_saturn is None and self.helper.launcher and \
            self.helper.launcher.available() else None
        if way is None:
            return False
        path = self.helper.shelf.mgl_path(way[0])
        try:
            self.helper.launcher.write_mgl(path)
        except OSError as e:
            log.warning("back to the room: cannot write %s: %s", self.helper.launcher.mgl, e)
            if way[2]:
                self._own_failed("its own disc cannot be loaded")
            return False
        self.own_back = way[2]
        self.at = self.helper.clock() + LAUNCH_DELAY_S
        self.until, self.waited, self.lobby = self.at + LAUNCH_WAIT_S, False, self.helper.game or 1
        log.info("back to the room: loading %s %s", way[1], path)
        return True

    def start_cancelled(self, game, why):
        """A room's start ended before our Saturn's GO (its window, the host, START_EXPIRE_S): a Saturn already on that
        game's disc goes back to the room as after its game (#20), not left in its switchboard: a MiSTer loads the lobby
        disc; one that Aether's menu started goes back to it (MenuTrip)."""
        L = self.links
        if not (game and game == self.helper.game and L.local["where"] == W_SWITCHBOARD):
            return
        if self.leave_to_room():
            L.presence.set_returning(True)
        elif not self.helper.trip.begin() and not self.helper.trip.can():
            log.info("start of %08X ended before our Saturn's GO (%s): nothing here can send it back to the room",
                     game, why)

    def hook_resets(self, game):
        """A switch to game: our Saturn's game hook resets the console, unless this helper loads game itself."""
        return not (self.helper.our_games.from_saturn is None and self.helper.launcher and self.helper.launcher.available() and
                    self.helper.shelf.find(game))

    def manual_step(self):
        """What our player must do by hand for the room's start, or None: a console that cannot load discs."""
        L = self.links
        if not L or not L.partner.want or L.partner.want == self.helper.game and L.local["where"] == W_SWITCHBOARD:
            return None
        if self.helper.launcher and self.helper.launcher.available() and self.helper.our_games.from_saturn is None and \
                self.helper.shelf.find(L.partner.want):
            return None
        r = L.rooms.room()
        title = (r.title if r is not None and r.game == L.partner.want else "") or L.rooms.title_of(L.partner.want) or \
            L.view.title_for(L.partner.want) or "%08X" % L.partner.want
        in_game = L.reset_needed or (L.local["where"] == W_PLAYING and not (L.ls is not None and L.ls.active))
        if L.partner.want == self.helper.game:
            return "Press Reset on your Saturn to restart %s" % title
        if in_game:
            return "Press Reset on your Saturn" + ("" if self.helper.saturn_caps & CAP_LOADS_DISCS else
                                                   ", then put in %s" % title)
        return None if self.helper.saturn_caps & CAP_LOADS_DISCS else "Put in %s" % title

    def go(self, now):
        """Send the pending load_core, or wait while Main restarts (a core loading, MiSTer_cmd without a reader)."""
        why = "a core is still loading" if self.helper.launcher.loading() else None
        if why is None:
            try:
                self.helper.launcher.load()
                log.info("load_core %s sent to %s", self.helper.launcher.mgl, self.helper.launcher.cmd)
                self.at = None
                if self.lobby:
                    self.lobby = 0
                    self.lobby_loading = True
                    self.helper.loads.until, self.helper.loads.secs = now + PICK_S, PICK_S
                    if self.own_back and self.links and self.links.partner.want_launch:    # a start waits for this disc
                        self.links.presence.loading = True
                        self.links._info_all()
                elif self.links:
                    self.links.presence.loading = True
                    self.links._info_all()
                return
            except OSError as e:
                if e.errno != errno.ENXIO:
                    log.warning("cannot load the disc: %s: %s", self.helper.launcher.cmd, e)
                    self.at = None
                    if self.own_back:
                        self._own_failed("its own disc did not load")
                    return
                why = "%s has no reader" % self.helper.launcher.cmd
        if now >= self.until:
            log.warning("cannot load the disc: %s after %.0f s", why, LAUNCH_WAIT_S)
            self.at = None
            if self.own_back:
                self._own_failed("its own disc did not load")
            return
        if not self.waited:
            log.info("load_core waits: %s", why)
            self.waited = True
        self.at = now + LAUNCH_RETRY_S

    def lobby_disc_here(self):
        return bool(self.helper.shelf.lobby and self.helper.launcher and self.helper.launcher.available())

    def back_to_lobby(self, seq):
        if not self.lobby_disc_here():
            return self.helper.error(seq, E_LAUNCH)
        path = self.helper.shelf.mgl_path(self.helper.shelf.lobby)
        try:
            self.helper.launcher.write_mgl(path)
        except OSError as e:
            log.warning("back to the lobby: cannot write %s: %s", self.helper.launcher.mgl, e)
            return self.helper.error(seq, E_LAUNCH)
        self.at = self.helper.clock() + LAUNCH_DELAY_S
        self.until, self.waited, self.lobby = self.at + LAUNCH_WAIT_S, False, self.helper.game or 1
        self.helper.set_pick(0)
        log.info("PICK the lobby: loading %s", path)
        return encode(T_OK, seq, bytes([0, PICK_LOADING]))


class SaturnLoads:
    """Discs our Saturn loads itself, from a menu on a Satiator: LOAD tells it to, LOADING says it does; after a game,
    or a RESET in one, it goes back to that menu."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.next_load = None                 # (game, LOAD_ why): a LOAD answers the next POLL
        self.until = self.secs = None
        self.loaded_t = None            # the pending start (want_t) our Saturn last said LOADING for
        self.from_menu = False          # a Satiator menu (HELLO game 0, caps LOADS_DISCS) launched our Saturn's disc
        self.menu_disc = None           # [game, LOADs left]: the disc that menu launched, while it may go back to it
        self.return_sent = False        # this return to the room's LOAD of LOBBY_PICK was taken (LOADING)

    def new_program(self):
        """HELLO: the disc it was told to load, or was loading, is there or never came."""
        self.next_load = self.until = None

    def body(self):
        """LOAD for a client that mounts images itself, while its pick or the partner's still stands, else None."""
        if not self.next_load:
            return None
        game, why = self.next_load
        if why == LOAD_RETURN:
            return struct.pack(">IB", game, why) + _pack_str("", TITLE_MAX) + _pack_str("", 12)
        L = self.links
        p = L.partner.peer() if L else None
        again = L is not None and L.ls is not None and L.ls.boot.reloading() == game
        if not again and not ((L is not None and L.partner.want == game) if p is not None or why == LOAD_PARTNER else
                              self.helper.pick == game):
            self.next_load = None
            return None
        title = (self.helper.our_games.from_saturn or {}).get(game) or (L.view.title_for(game) if L else "")
        return (struct.pack(">IB", game, why) + _pack_str(title, TITLE_MAX) +
                _pack_str(L.view.shown_name(p) if p is not None else "", 12))

    def room_first(self, call):
        """Whether this POLL gets STATE before the room's LOAD: a menu that has just booted ignores that LOAD until it
        has read its room, which it does after a STATE. Until it loads, as its ROOM? may go unanswered too."""
        if call.get("stated") or self.helper.game or not self.helper.saturn_caps & CAP_ROOMS or \
                not (self.links and self.links.rooms.our_start.current):
            return False
        n = call["room_first"] = call.get("room_first", 0) + 1
        return n % ROOM_FIRST_POLLS == 1

    def on_loading(self, call, seq, body):
        if len(body) < 5:
            return self.helper.error(seq, E_BAD_BODY)
        game, status = struct.unpack(">IB", body[:5])
        if self.next_load and self.next_load[0] == game:
            self.next_load = None
        L = self.links
        self.helper.trip.on_loading(game)
        if game == LOBBY_PICK:
            self.menu_disc, call["was_reset"] = None, False     # sent back once: if it comes back, it stays
            if L:
                self.helper.trip.taken()
                L.news.hold()
            self.return_sent = call["returning"] = True
            log.info("LOADING the menu: our Saturn goes back to the menu that launched its disc (%s)",
                     "it cannot" if status == LD_FAILED else "returning")
            return self.helper.ok(seq)
        if status == LD_FAILED:
            log.info("LOADING %08X: the Saturn cannot load it", game)
            if L and L.partner.want == game:
                L.partner.drop("our Saturn cannot load it")
                L.rooms.our_start.cannot_load()
            if self.helper.pick == game:
                self.helper.set_pick(0)
            return self.helper.ok(seq)
        log.info("LOADING %08X %s", game, (self.helper.our_games.from_saturn or {}).get(game, ""))
        if L and L.partner.want == game:
            self.loaded_t = L.partner.want_t
        call["loading"] = True
        self.helper.launch.at = None
        self.until, self.secs = self.helper.clock() + LOAD_HOLD_S, LOAD_HOLD_S
        if L:
            L.presence.loading = True
            L.partner.want_launch = bool(game) and L.partner.want == game
        if game:
            self.helper.set_pick(game, LOAD_HOLD_S)
        if L:
            L._info_all()
        return self.helper.ok(seq)

    def was_reset(self, caps, same_line):
        """Whether this HELLO is from a disc a Satiator menu launched, RESET since: its way back (CAP_MENU_RETURN) was
        in memory and is gone. A power switch cuts the line, so on another line only a quick redial counts."""
        if self.helper.game and caps & CAP_MENU_RETURN and (self.from_menu or caps & CAP_LOADS_DISCS):
            self.menu_disc = [self.helper.game, RESET_LOADS]
            return False
        away = 0.0 if self.helper.away_since is None else self.helper.clock() - self.helper.away_since
        if not (self.menu_disc and self.menu_disc[0] == self.helper.game and not self.helper.lab and
                (same_line or away <= RESET_REDIAL_S)):
            self.menu_disc = None
        return self.menu_disc is not None

    def reset_back(self, call):
        """A POLL of a disc that was RESET: LOAD of the menu, as after a game, unless a start waits for this disc."""
        pend = self.helper.pending()
        if pend and pend[0] == self.helper.game:
            return
        if not self.menu_disc[1]:
            log.info("RESET: our Saturn does not take the way back to its menu; it stays on its disc's own lobby")
            self.menu_disc = self.next_load = None
            call["was_reset"] = False
            return
        self.menu_disc[1] -= 1
        if self.next_load:
            return
        self.next_load = (LOBBY_PICK, LOAD_RETURN)
        log.info("RESET: our Saturn was RESET on %08X; back to the Satiator menu it came from (LOAD)", self.helper.game)
        if self.links:
            self.links.presence.set_returning(True)
            if self.links.rooms.room() is not None:
                self.links.news.tell("Reset pressed: back to the room")


class MenuTrip:
    """Our Saturn is on a game's disc that Aether's menu started, and its start, or its room, is over: its player reads why and
    where it goes, then it is told to load the menu. Once: a menu that does not load leaves it on the disc."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.say_t = self.load_t = None     # when the line is said, and when the LOAD goes out after it
        self.out = False                    # it goes because it is in no room any more
        self.told = None                    # when the LOAD went out, until our Saturn took it
        self.before = None                  # the news our line took the place of: it waits for the menu
        self.failed = False                 # the menu did not load from this disc
        self.loaded_for = 0                 # the game a room's start had our Saturn load, until it is there
        self.reason = None                  # ... and the news as that start ended meanwhile
        self.room = None                    # the room we were in at the last look
        self.missed_t = None                # since when the room plays without us

    def can(self):
        h, L = self.helper, self.links
        return bool(L and h.game and not h.lab and not self.failed and L.presence.here and not L.presence.said_bye and
                    L.local["where"] == W_SWITCHBOARD and h.saturn_caps & CAP_MENU_RETURN and
                    (h.loads.from_menu or h.saturn_caps & CAP_LOADS_DISCS))

    def begin(self, reason="", out=False):
        """reason: why, when nobody has said it yet. False: there is no menu to go to, or it is on its way already."""
        if not self.can() or self._going():
            return False
        L, now = self.links, self.helper.clock()
        if reason:
            L.news.tell(reason)
        self.out = out
        self.say_t = now if out and not reason else now + HOME_WHY_S
        log.info("%08X: its start or room is over; our Saturn goes back to the menu that started it", self.helper.game)
        return True

    def on_way(self):
        """The disc is to show our lines: it shows no news while its room starts or plays."""
        return self.say_t is not None or self.load_t is not None or self.told is not None

    def _going(self):
        return self.on_way() or \
            self.links.presence.returning or self.helper.loads.next_load == (LOBBY_PICK, LOAD_RETURN)

    def stop(self):
        self.say_t = self.load_t = self.told = None

    def _stays(self):
        """Why it stays on this disc after all, or None."""
        L, game = self.links, self.helper.game
        cur = L.rooms.our_start.current
        if not self.can():
            return "it is not there any more"
        if cur and cur[2] == game or L.partner.want == game:
            return "a start for this disc"
        if L.ls is not None and L.ls.sid is not None or L.relay.patch is not None:
            return "its game"
        return "it is in a room again" if self.out and L.rooms.mine is not None else None

    def _waits(self, now):
        """A start for this disc may come at once: its countdown runs; or the answer of a room it asked to join."""
        r, ask = self.links.rooms.room(), self.links.rooms.messages.joining
        return r is None and ask is not None and now < ask[1] or \
            r is not None and r.game == self.helper.game and r.count_end is not None and now < r.count_end + HOME_WHY_S

    def tick(self, now):
        if not self.links:
            return
        self._look(now)
        if self.told is not None and now >= self.told + HOME_TAKE_S:
            self.helper.loads.next_load = None
            self._did_not("our Saturn did not take the LOAD of its menu")
        if self.say_t is None and self.load_t is None:
            return
        why = self._stays()
        if why:
            log.info("our Saturn stays on %08X: %s", self.helper.game, why)
            self.stop()
        elif self._waits(now):
            self.say_t, self.load_t = max(now, self.say_t or 0.0), None
        elif self.say_t is not None and now >= self.say_t:
            up = self.links.news.up()
            self.before = self.before if up and up[0] == HOME_LINE else up
            self.links.news.tell(HOME_LINE)
            self.say_t, self.load_t = None, now + HOME_SAY_S
        elif self.load_t is not None and now >= self.load_t:
            self.load_t, self.told = None, now
            self.helper.loads.return_sent = False
            self.helper.loads.next_load = (LOBBY_PICK, LOAD_RETURN)
            self.links.presence.set_returning(True)

    def _look(self, now):
        """Whether we are out of our room, or it plays without us."""
        L, R = self.links, self.links.rooms
        was, self.room = self.room, R.mine
        if was is not None and R.mine is None:
            self.begin("" if R.walked_out == was else "You are out of the room" if was in R.by_id else "The room has closed",
                       out=True)
        cur, r = R.our_start.current, R.room()
        missed = cur and r is not None and cur[0] == r.rid and cur[2] == self.helper.game and r.phase == PH_PLAYING and \
            r.start and r.start["kind"] == K_LOCKSTEP and (L.ls is None or L.ls.sid is None) and self.can()
        self.missed_t = (self.missed_t or now) if missed else None
        if missed and now - self.missed_t >= HOME_MISSED_S:
            R.our_start.end("it runs without our Saturn")
            self.begin("The game began without you")

    def taken(self):
        """LOADING: it goes. The menu shows the news from before our line."""
        if self.told is None:
            return
        self.told = None
        self.links.news.back_to(self.before)
        self.before = None

    def on_loading(self, game):
        cur = self.links.rooms.our_start.current if self.links else None
        self.loaded_for, self.reason = game if cur and cur[2] == game else 0, None

    def start_ended(self, game):
        if self.loaded_for == game:
            self.reason = self.links.news.up()

    def on_hello(self, came_back):
        """came_back: it had gone to load its menu."""
        game, loaded_for, self.loaded_for = self.helper.game, self.loaded_for, 0
        if not game:
            self.failed = False
            return self.stop()
        if came_back and not self.failed:
            self._did_not("the menu did not load")
        elif loaded_for == game and not self._stays():
            self.links.news.tell(*self.reason or ("The start was cancelled",))
            self.begin()

    def _did_not(self, why):
        log.info("%s: it stays on %08X", why, self.helper.game)
        self.stop()
        self.failed = True
        self.links.presence.set_returning(False)
        self.links.news.tell("The menu didn't load")

    def next_due(self):
        return [t for t in (self.say_t, self.load_t, self.told and self.told + HOME_TAKE_S) if t is not None]
class SaveRequests:
    """Our Saturn's saves over the call: its own for a game it may host (SAVE_PUT, SAVE_ZPUT), and the shared one of the
    game about to start (SAVE?, SAVE_ZQ)."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.kept = collections.OrderedDict()  # game -> (our Saturn's save for it, its packed form), the newest last

    def put(self, call, seq, body):
        """SAVE_PUT total u16, off u16, piece: our Saturn's save for its disc, in order (total 0: it has none)."""
        if len(body) < 4:
            return self.helper.error(seq, E_BAD_BODY)
        total, off = struct.unpack(">HH", body[:4])
        piece = body[4:]
        if total > SAVE_MAX or off + len(piece) > total:
            return self.helper.error(seq, E_BAD_BODY)
        if off == 0:
            call["save_in"] = bytearray(total)
            if self.links:
                self.links.save_total = total
        buf = call.get("save_in")
        if buf is None or len(buf) != total:
            return self.helper.error(seq, E_BAD_BODY)
        buf[off:off + len(piece)] = piece
        if self.links:
            self.links.save_t = self.links.clock()
        if off + len(piece) == total and self.links:
            self._here("SAVE_PUT", bytes(buf))
        return self.helper.ok(seq)

    def _here(self, how, save, packed=None):
        """Our Saturn's save for its disc is here, whole (b"": it has none)."""
        L = self.links
        L.my_save, L.my_packed, L.my_save_game, L.save_due = save, packed, self.helper.game, False
        self.kept.pop(self.helper.game, None)
        if save:
            self.kept[self.helper.game] = (save, packed)
        while len(self.kept) > SAVES_KEPT:
            self.kept.popitem(last=False)
        log.info("%s: our Saturn's save for %08X: %s%s", how, self.helper.game,
                 "%d bytes" % len(save) if save else "none",
                 ", packed %d" % len(packed) if packed and len(packed) < len(save) else "")

    def have(self, call, seq, body):
        """SAVE_HAVE total u16, crc u32: the save our Saturn has now -> OK arg 1, it is here (total 0: it has none, and
        that is taken); 0: send it."""
        if len(body) < 6 or not self.links:
            return self.helper.error(seq, E_BAD_BODY)
        total, crc = struct.unpack(">HI", body[:6])
        if total > SAVE_MAX:
            return self.helper.error(seq, E_BAD_BODY)
        L = self.links
        L.save_t = L.clock()
        save, packed = self.kept.get(self.helper.game, (b"", None)) if total else (b"", None)
        if total and (len(save) != total or save_crc(save) != crc):
            return encode(T_OK, seq, b"\0\0")
        L.save_total = len(packed or save)
        self._here("SAVE_HAVE", save, packed)
        return encode(T_OK, seq, b"\0\1")

    def put_packed(self, call, seq, body):
        """SAVE_ZPUT total u16, crc u32, packed u16, off u16, piece: our Saturn's save, packed (packed == total: plain),
        in order. The last piece is refused when it does not unpack to that length and CRC."""
        if len(body) < 11 or not self.links:
            return self.helper.error(seq, E_BAD_BODY)
        head, (total, crc, size, off), piece = body[:8], struct.unpack(">HIHH", body[:10]), body[10:]
        if total > SAVE_MAX or not 0 < size <= total or off + len(piece) > size:
            return self.helper.error(seq, E_BAD_BODY)
        L = self.links
        if off == 0:
            call["save_z"] = (head, bytearray())
            L.save_total = size         # what the modem carries: _save_time's wait is for that
        was, buf = call.get("save_z", (None, b""))
        if was != head or off > len(buf):
            return self.helper.error(seq, E_BAD_BODY)
        buf[off:off + len(piece)] = piece
        L.save_t = L.clock()
        if len(buf) == size:
            packed = bytes(buf)
            save = packed if size == total else save_unpack(packed, total)
            if save is None or save_crc(save) != crc:
                log.warning("SAVE_ZPUT: our Saturn's save for %08X did not unpack to what it said: refused",
                            self.helper.game)
                return self.helper.error(seq, E_BAD_BODY)
            self._here("SAVE_ZPUT", save, packed)
        return self.helper.ok(seq)

    def packed_piece(self, call, seq, body):
        """SAVE_ZQ off u16, piece u8 -> SAVE_Z has u8 (SAVE's), total u16, crc u32, packed u16, off u16, up to `piece`
        bytes of the packed save (packed == total: plain; piece 0: only the head)."""
        if len(body) < 3 or not self.links:
            return self.helper.error(seq, E_BAD_BODY)
        off, size = struct.unpack(">HB", body[:3])
        L = self.links
        L.save_t = L.clock()
        ls = L.ls
        live = ls is not None and ls.sid is not None
        if live and not self.offered(call):
            log.info("SAVE_ZQ: refused, the session is not the one our Saturn was offered")
            return self.helper.error(seq, E_BUSY)
        if not live or ls.shared_save.data is None:
            return encode(T_SAVE_Z, seq, bytes(SAVE_Z_HEAD))
        if ls.shared_save.packed is None:    # before our Saturn's GO: no game is on this line, nor starts without it
            ls.shared_save.packed = save_pack(ls.shared_save.data)
        piece = ls.shared_save.packed[off:off + min(size, 126 - SAVE_Z_HEAD)]
        return encode(T_SAVE_Z, seq,
                      struct.pack(">BHIHH", SAVE_OWN if ls.host else 1, len(ls.shared_save.data),
                                  save_crc(ls.shared_save.data),
                                  len(ls.shared_save.packed), off) + piece)

    def offered(self, call):
        """The session is the one whose START this call last had, its save here: its SAVE? and GO go through. False: it
        began again since, or still waits for the host's save."""
        ls = self.links.ls
        return not ls.shared_save.waiting and call.get("ls_offered", ls.sid) == ls.sid

    def piece(self, call, seq, body):
        """SAVE? off u16 [piece u8] -> SAVE has u8 (0: no shared save in this session; SAVE_OWN: it is our Saturn's
        own, the host's, so its game writes it back), total u16, off u16, piece (SAVE_PIECE, or the size asked for up to
        SAVE_PIECE_MAX). E_BUSY, never 0, for a session that is not (yet) the Saturn's to start (offered)."""
        if len(body) < 2:
            return self.helper.error(seq, E_BAD_BODY)
        off = struct.unpack(">H", body[:2])[0]
        size = min(body[2], SAVE_PIECE_MAX) if len(body) >= 3 and body[2] else SAVE_PIECE
        if self.links:
            self.links.save_t = self.links.clock()
        ls = self.links.ls if self.links else None
        live = ls is not None and ls.sid is not None
        if live and not self.offered(call):
            log.info("SAVE?: refused, the session is not the one our Saturn was offered")
            return self.helper.error(seq, E_BUSY)
        blob = ls.shared_save.data if live else None
        if blob is None:
            return encode(T_SAVE, seq, struct.pack(">BHH", 0, 0, 0))
        has = SAVE_OWN if ls.host else 1
        return encode(T_SAVE, seq, struct.pack(">BHH", has, len(blob), off) + blob[off:off + size])


class RoomRequests:
    """What our Saturn asks of the rooms (ROOM_DO) and of the old two-player search (FIND)."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links

    def _shows_rooms(self):
        if not self.links.rooms_client:
            self.links.rooms_client = True      # a program that reads rooms shows them (an invite reaches it)
            self.links._info_all()

    def rooms(self, call, seq, body):
        self._shows_rooms()
        return encode(T_ROOMS, seq, self.links.rooms.screen.rooms_body(body[0] if body else 0))

    def room(self, call, seq, body):
        self._shows_rooms()
        return encode(T_ROOM, seq, self.links.rooms.screen.room_body(body[0] if body else 0))

    def do_once(self, call, seq, body):
        """A resend (our answer was lost) gets the same answer again: CREATE or INVITE must not run twice."""
        self._shows_rooms()
        last = call.get("room_do")
        if last and last[:2] == (seq, body):
            return last[2]
        reply = self._do(seq, body)
        call["room_do"] = (seq, body, reply)
        return reply

    def _do(self, seq, body):
        """ROOM_DO: op u8, a u8, b u32 -> OK arg, or ERROR. a: a peer idx (0: us), a seat (FF: none) or a room."""
        if len(body) < 6:
            return self.helper.error(seq, E_BAD_BODY)
        op, a, b = body[0], body[1], struct.unpack(">I", body[2:6])[0]
        R, L = self.links.rooms, self.links
        if op in DISC_REPORT_OPS:
            if len(body) >= 6 + DISC_REPORT:
                L.versions.report(body[6:])
            elif op == RO_DISC:
                return self.helper.error(seq, E_BAD_BODY)
            # not a declined invite, nor a restart
            elif not self.helper.game and (b or op not in (RO_ANSWER, RO_SWITCH)):
                L.versions.menu_reports = False

        def hid_of(idx):
            if idx == 0:
                return L.hid
            p = L._peer_by_idx(idx)
            return p.hid if p is not None else None
        seat, more = None if a == SEAT_NONE else a, b""
        if op == RO_CREATE:
            err, arg = R.create(private=bool(a))
        elif op == RO_JOIN:
            rid = R.screen.by_handle(a)
            err, arg = R.join(rid, watch=bool(b)) if rid is not None else (E_NO_ROOM, 0)
        elif op == RO_LEAVE:
            err, arg = R.leave()
        elif op == RO_INVITE:
            h = hid_of(a)
            err, arg = R.invite(h) if h else (E_NO_PEER, 0)
        elif op == RO_ANSWER:
            rid = R.screen.by_handle(a)
            err, arg = R.answer(rid, bool(b)) if rid is not None else (E_NO_ROOM, 0)
        elif op == RO_GAME:
            err, arg = R.set_game(b)
            if err == E_NOT_IN_GAME and L.seats_client:
                lack = R.who_plays.lackers(b)
                more = bytes([len(lack)] + lack)
        elif op == RO_PRIVATE:
            err, arg = R.set_private(bool(a))
        elif op == RO_SEAT:
            h = hid_of(b & 0xFF)
            err, arg = R.seat(h, seat) if h else (E_NO_PEER, 0)
        elif op == RO_REQUEST:
            err, arg = R.request(seat)
        elif op == RO_GRANT:
            h = hid_of(a)
            err, arg = R.grant(h, bool(b)) if h else (E_NO_PEER, 0)
        elif op == RO_START:
            err, arg = R.host_start.press()
        elif op == RO_DECIDE:
            err, arg = R.host_start.decide(a)
        elif op == RO_END:
            err, arg = R.our_start.end_game()
        elif op == RO_KICK:
            h = hid_of(a)
            err, arg = R.kick(h) if h else (E_NO_PEER, 0)
        elif op == RO_SWITCH:
            err, arg = R.our_start.switch(b)
        elif op == RO_DELAY:
            err, arg = R.set_delay_mode(a, b)
        elif op == RO_PINGS:
            err, arg = R.set_ping_limit(a)
        elif op in (RO_WAIT, RO_UNWAIT):
            err, arg = R.wait(op == RO_WAIT)
        elif op in (RO_READY, RO_UNREADY):
            err, arg = R.set_ready(op == RO_READY)
        elif op == RO_DISC:
            err, arg = 0, 0
        else:
            return self.helper.error(seq, E_BAD_BODY)
        log.info("ROOM_DO %d %d %08X -> %s", op, a, b, "error %d" % err if err else "OK %d" % arg)
        return encode(T_ERROR, seq, bytes([err, 0]) + more) if err else encode(T_OK, seq, bytes([0, min(arg, 255)]))

    def find(self, call, seq, body):
        if len(body) < 3 or body[2] > ROLE_DIRECT:
            return self.helper.error(seq, E_BAD_BODY)
        room = body[:2]
        if room != b"\x00\x00" and not all(0x30 <= b <= 0x39 for b in room):
            return self.helper.error(seq, E_BAD_BODY)
        role, addr = body[2], None
        if role == ROLE_DIRECT:
            raw, _ = _lenstr(body, 3, 32)
            addr = parse_address(_ascii(raw)) if raw is not None else None
            if addr is None:
                return self.helper.error(seq, E_BAD_BODY)
        if not self.links.finder.start(room.decode() if room != b"\x00\x00" else None, role, addr):
            return self.helper.error(seq, E_FULL, MAX_PEERS)
        return self.helper.ok(seq)


class SaturnHello:
    """HELLO: a program on our Saturn calls, a menu, a room program or a game's disc. What it can do is noted, what
    stood for the one before it ends, and WELCOME says what this helper can do."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links

    def answer(self, call, seq, body):
        if len(body) < 5:
            return self.helper.error(seq, E_BAD_BODY)
        ver, caps = body[0], struct.unpack(">I", body[1:5])[0]
        if ver < MIN_SATURN_VERSION:
            log.info("HELLO from version %d refused (helper needs %d)", ver, MIN_SATURN_VERSION)
            return self.helper.error(seq, E_VERSION, VERSION)
        prev = call.get("hello_game") if call["hello"] else None
        if not self.helper.set_game(body, 5):
            return self.helper.error(seq, E_BAD_BODY)
        # known before INFO says it is here
        early = self._disc(body) if ROOM_PROGRAMS.get(self.helper.game) else None
        # the disc's second HELLO only adds CAP_LOADS_DISCS (a Satiator found); any other repeat is a reset
        again = prev == self.helper.game and not call["caps"] & CAP_LOADS_DISCS and \
            caps == call["caps"] | CAP_LOADS_DISCS
        same_line = call["hello"] or call.get("kept_line", False)
        call.update(hello=True, ver=ver, caps=caps, hello_game=self.helper.game, stated=False, room_first=0)
        self.helper.saturn_ver, self.helper.saturn_caps = ver, caps
        if not self.helper.game:
            self.helper.loads.from_menu = bool(caps & CAP_LOADS_DISCS)
            self.helper.menu_title = self.helper.title    # a menu or a switchboard disc: the page's theme may follow it
        call["was_reset"] = self.helper.loads.was_reset(caps, same_line)
        if self.helper.our_games.from_saturn is not None and not caps & CAP_LOADS_DISCS and self.helper.game and \
                self.helper.game not in self.helper.our_games.from_saturn:
            log.info("the Saturn's game list dropped: %08X %r is not in it", self.helper.game, self.helper.title)
            self.helper.our_games.forget()
        if self.links:
            self._tell_links(ver, caps)
        was = call.pop("relay_game", 0)
        name = self.helper.player.load()
        came_back = self.helper.loads.return_sent and bool(self.links) and self.links.presence.returning
        returning = self.helper.launch.lobby if self.helper.launch.at is not None else 0
        self._start_afresh()
        if self.links:
            self._links_afresh(name, ver, caps, again)
        if returning and not self.helper.launch.lobby:
            self.helper.launch.game_over(returning, "its switchboard came back")
        self.helper.in_hello = False
        self._what_it_loads(caps)
        if self.links:
            self.helper.trip.on_hello(came_back)
        # lab mode hook (helper/lab_mode.py): a game step answers the front with T_LOAD (lab_game.py)
        if self.helper.lab:
            self.helper.lab.on_hello(caps, self.helper.game)
        disc = self._disc(body) if early is None else early
        log.info("HELLO ver %d caps %08X game %08X %r; name %r%s%s", ver, caps, self.helper.game, self.helper.title,
                 name, "; back from %08X" % was if was else "", disc)
        return self._welcome(seq, name, ver, caps, was)

    def _tell_links(self, ver, caps):
        """What this program shows of the others."""
        self.links.rooms_client = bool(caps & CAP_ROOMS)
        self.links.ram4 = bool(caps & CAP_RAM4)
        self.links.pings_client = bool(caps & CAP_PINGS) or self.helper.title == AETHER_TITLE
        self.links.roster_client = bool(caps & CAP_ROSTER) and ver >= LOBBY_SATURN_VERSION
        self.links.presence.slow_back = bool(self.helper.game) and not caps & (CAP_MENU_RETURN | CAP_LOADS_DISCS)
        self.links.seats_client = bool(caps & CAP_ROOM_SEATS)
        self.links.links_client = bool(caps & CAP_LINKS)
        self.links.status_client = ver >= STATUS_SATURN_VERSION
        self.links.menu_ver = ver if caps & CAP_LOADS_DISCS and not self.helper.game else 0
        self.links.card_unread = self.links.card_unread and self.links.menu_ver >= STATUS_SATURN_VERSION

    def _start_afresh(self):
        for part in (self.helper.our_games, self.helper.launch, self.helper.loads):
            part.new_program()
        self.helper.in_hello = True
        self.helper.set_pick(0)
        self.helper.shelf.refresh()

    def _links_afresh(self, name, ver, caps, again):
        """again: the same disc once more, only saying that it found a Satiator."""
        L = self.links
        # a Saturn nobody sits at (CAP_UNATTENDED: a test card driven remotely) is never idle; not CAP_DEBUG,
        # which every switchboard disc sends (sbc.h SB_CAPS)
        L.presence.touch_counts = ver >= LOBBY_SATURN_VERSION and not caps & CAP_UNATTENDED
        L.presence.touch()
        L.presence.loading = L.partner.want_launch = L.reset_needed = False
        if not again:
            L.relay.end("re-attach")
            if L.ls and not L.ls.boot.reattach() and L.ls.active:
                L.ls.end("our Saturn re-attached")
            L.partner.clear_ready("HELLO", forget=ver < LOBBY_SATURN_VERSION)
        L.my_save, L.my_packed, L.save_total, L.save_due = None, None, 0, bool(caps & CAP_SAVE)
        L.set_local(name=name, where=W_SWITCHBOARD, partner=NO_HID)
        L.presence.set_here(True)

    def _what_it_loads(self, caps):
        """A Saturn with a Satiator: what LOAD tells it on its next POLL, a start it is late for or the way to its
        menu."""
        L = self.links
        if caps & CAP_LOADS_DISCS and L and L.partner.want and L.partner.want != self.helper.game and \
                (L.rooms.our_start.current or L.partner.peer()):
            if self.helper.loads.loaded_t == L.partner.want_t:
                log.info("pending start %08X: our Saturn said LOADING and came back on %08X; not loaded again",
                         L.partner.want, self.helper.game)
                if not self.helper.game and not (L.ls and L.ls.boot.reloading()):
                    L.rooms.our_start.came_back()
            else:
                self.helper.loads.next_load = (L.partner.want, LOAD_PARTNER)
                log.info("pending start %08X: our Saturn loads it (LOAD on its next POLL)", L.partner.want)
        reboot = L.ls.boot.reloading() if L and L.ls else 0
        if caps & CAP_LOADS_DISCS and reboot and reboot != self.helper.game and not L.ls.boot.reload_sent:
            self.helper.loads.next_load, L.ls.boot.reload_sent = (reboot, LOAD_PARTNER), True
            log.info("boot retry %08X: our Saturn loads it again (LOAD on its next POLL)", reboot)
        if L and L.presence.returning and self.helper.game and caps & CAP_MENU_RETURN and \
                not self.helper.loads.return_sent and (self.helper.loads.from_menu or caps & CAP_LOADS_DISCS):
            self.helper.loads.next_load = (LOBBY_PICK, LOAD_RETURN)
            log.info("back to the room: our Saturn's switchboard returns to the Satiator menu (LOAD)")

    def _welcome(self, seq, name, ver, caps, was):
        caps_out = CAPS if self.links else CAPS & ~(CAP_PEERS | CAP_PLAY)
        if ver < STATUS_SATURN_VERSION:
            caps_out &= ~(CAP_ROOM_STATUS | CAP_DISC_REPORT | CAP_PLAYER_GAMES)
        if self.links and self.links.seats_client:
            caps_out |= CAP_ROOM_SEATS
        caps_out |= caps & (CAP_SAVE_PACKED | CAP_LINKS) if self.links else 0
        if self.helper.launcher and self.helper.launcher.available():
            caps_out |= CAP_LAUNCH
        if self.helper.launch.lobby_disc_here():
            caps_out |= CAP_LOBBY_DISC
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py)
            caps_out |= self.helper.lab.caps()
        caps_out |= self.helper.debug_caps
        if self.helper.line.keep_s:
            caps_out |= CAP_KEEP_LINE
        nb = name.encode("ascii")
        body_out = bytes([VERSION]) + struct.pack(">I", caps_out) + bytes([len(nb)]) + nb + struct.pack(">I", was)
        pend = self.helper.pending()
        if ver >= LOBBY_SATURN_VERSION and pend:
            body_out += struct.pack(">I", pend[0]) + _pack_str(pend[1], 12)
            log.info("pending start: %08X with %s", pend[0], pend[1])
        return encode(T_WELCOME, seq, body_out)

    def _disc(self, body):
        """Our Saturn's disc ids (HELLO after the title; a disc before them sends none) and its file's here, given to
        the links for DiscCheck. Returns HELLO's log text."""
        _, end = _lenstr(body, 9, TITLE_MAX)
        sat = struct.unpack(">II", body[end:end + 8]) if end + 8 <= len(body) else (0, 0)
        g = self.helper.shelf.find(self.helper.game) if self.helper.game else None
        here = tuple((g.get("disc") if g else None) or (0, 0))
        if self.helper.game and self.links:
            self.links.set_disc(self.helper.game, sat, here)
        if sat[0] and here[0] and sat != here:
            log.info("our Saturn's disc %08X build %08X is not the disc file's here (%08X %08X, %s)", sat[0], sat[1],
                     here[0], here[1], g["cue"])
        return "; disc %08X build %08X" % sat if sat[0] else ""


class Helper:
    """Answers our Saturn's requests on the helper call, one at a time (handle); one instance outlives every call. What
    its own games, discs, saves and room requests need is in the parts."""

    def __init__(self, player_file, links=None, shelf=None, launcher=None, clock=None, lobby_return=True, lt_log=None):
        self.player = PlayerFile(player_file)
        self.lobby_return = lobby_return
        self.in_hello = self.in_end = False     # inside a HELLO, inside the end of a call
        self.links = links  # type: Links
        self.shelf = shelf or GameShelf(folders=[])
        self.launcher = launcher
        self.clock = clock or (links.clock if links else time.monotonic)
        self.our_games = OurGames(self)
        self.launch = DiscLaunch(self)
        self.loads = SaturnLoads(self)
        self.trip = MenuTrip(self)
        self.saves = SaveRequests(self)
        self.room_requests = RoomRequests(self)
        self.hello = SaturnHello(self)
        self.answers, self.asks_others = self._answers()
        self.game = 0
        self.title = ""
        self.pick = 0
        self.pick_until = None
        self.saturn_ver = self.saturn_caps = 0
        self.menu_title = ""            # the HELLO title of our Saturn's last program (game 0); a game's HELLO keeps it
        self.away_since = self.clock()
        self.lt = LinkTest(links, self.clock, lt_log)
        self.lab = None                 # lab mode hook (helper/lab_mode.py): lab_mode.attach sets it
        self.debug_caps = 0             # --debug-remote: CAP_DEBUG in WELCOME
        self.agent_notes = None         # attach_agent_notes: note.in / note.out beside the state file
        self.line = links.line if links else SaturnLine()
        # a MiSTer's daemon keeps it
        self.line.survives_reset = lambda: bool(self.launcher and self.launcher.available())
        if links:
            links.lt = self.lt
            links.on_want = self.launch.for_start
            links.rooms.our_start.on_start = lambda game: self.launch.for_start(game, "the room's start")
            links.rooms.our_start.on_unstart = self.launch.start_ended
            links.rooms.title_of = lambda game: dict(self.our_games.mine()[0]).get(game, "")
            links.on_game_over = self.launch.game_over
            links.hook_reset = self.launch.hook_resets
            links.leave_to_room = self.launch.leave_to_room
            links.start_cancelled = self.launch.start_cancelled
            links.has_menu, links.going_home = self.trip.can, self.trip.on_way
            links.retry_boot = self.launch.retry_boot
            links.games_source = self.our_games.source
            links.file_ids = self.our_games.file_ids
            links.set_local(name=self.player.load())

    def attach_agent_notes(self, state_dir):
        if self.links:
            self.agent_notes = self.lt.agent_notes = AgentNotes(self.links, state_dir, lambda: self.lab)
        return self.agent_notes

    def set_presence(self, present):
        if present:
            self.away_since = None
        elif self.away_since is None:
            self.away_since = self.clock()
        if self.links:
            self.links.presence.set_here(present)

    def set_pick(self, game, hold=PICK_S):
        self.pick = game
        self.pick_until = self.clock() + hold if game else None
        if self.links:
            self.links.set_local(pick=game)

    def next_due(self):
        due = [t for t in (self.launch.at, self.pick_until, self.loads.until) if t is not None] + self.trip.next_due()
        lt = self.lt.next_due()
        if lt is not None:
            due.append(self.clock() + lt)
        lab = self.lab.next_due() if self.lab else None  # lab mode hook (helper/lab_mode.py)
        if lab is not None:
            due.append(self.clock() + lab)
        if self.agent_notes:
            due.append(self.clock() + self.agent_notes.next_due())
        return max(0.0, min(due) - self.clock()) if due else None

    def tick(self):
        now = self.clock()
        self.lt.tick()
        self.trip.tick(now)
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.lab.tick()
        if self.agent_notes:
            self.agent_notes.tick()
        if self.launch.at is not None and now >= self.launch.at:
            self.launch.go(now)
        if self.pick_until is not None and now >= self.pick_until:
            log.info("pick %08X expired: no HELLO from that disc", self.pick)
            self.set_pick(0)
        if self.loads.until is not None and now >= self.loads.until:
            log.info("LOADING lapsed: no HELLO in %.0f s", self.loads.secs)
            self.loads.until = None
            # its room and seat stay held (returning) for a late one
            if self.launch.lobby_loading and self.launch.own_back:
                self.launch.own_back, self.launch.press_reset = False, True
                log.warning("back to the room: its own disc has not called back; our player must press Reset")
            self.launch.lobby_loading = False
            if self.links:
                self.links.presence.loading = self.links.partner.want_launch = False
                self.links._info_all()

    def _pick(self, call, seq, body):
        if len(body) < 4:
            return self.error(seq, E_BAD_BODY)
        game = struct.unpack(">I", body[:4])[0]
        if game == LOBBY_PICK:
            return self.launch.back_to_lobby(seq)
        partner = self.links.partner.peer() if self.links else None
        if partner is not None and self.saturn_ver >= LOBBY_SATURN_VERSION:
            rows, _ = self.our_games.pick_list()
            row = next((r for r in rows if r[0] == game), None)
            if row is not None and not row[1] & GAME_PLAYABLE:
                return self.error(seq, E_NOT_PLAYABLE, row[1])
            err = self.links.partner.pick(game)
            if err:
                return self.error(seq, err)
            if game == self.game:
                self.set_pick(0)
                log.info("PICK %08X: this disc; starting it with %s", game, partner.label())
                return encode(T_OK, seq, bytes([0, PICK_THIS_DISC]))
        elif game == self.game:
            self.set_pick(0)
            return self.ok(seq)
        if self.saturn_caps & CAP_LOADS_DISCS:
            self.launch.at, self.launch.lobby = None, 0
            self.loads.next_load = (game, LOAD_OWN)
            self.set_pick(game)
            log.info("PICK %08X: our Saturn loads it", game)
            return encode(T_OK, seq, bytes([0, PICK_LOAD_IT]))
        g = self.shelf.find(game) if self.our_games.from_saturn is None else None
        launch = bool(g and self.launcher and self.launcher.available())
        if launch:
            path = self.shelf.mgl_path(g["cue"])
            try:
                self.launcher.write_mgl(path)
            except OSError as e:
                log.warning("PICK %08X: cannot write %s: %s", game, self.launcher.mgl, e)
                return self.error(seq, E_LAUNCH)
            self.launch.lobby = 0
            self.launch.at = self.clock() + LAUNCH_DELAY_S
            self.launch.until, self.launch.waited = self.launch.at + LAUNCH_WAIT_S, False
            if self.links and self.links.partner.want == game:
                self.links.partner.want_launch = True
        self.set_pick(game)
        log.info("PICK %08X %s%s", game, g["title"] if g else "(not in the games folder)",
                 "; loading %s" % self.shelf.mgl_path(g["cue"]) if launch else "; the player swaps the disc")
        return encode(T_OK, seq, bytes([0, PICK_LOADING if launch else PICK_PUT_IN]))

    def new_call(self):
        return {"hello": False, "ver": 0, "caps": 0}

    def pending(self):
        """(game, partner name) of a start the partner and we agreed on, waiting for both discs, or None."""
        L = self.links
        p = L.partner.peer() if L else None
        if L and L.ls and not (p is not None and L.partner.want):
            return L.ls.session_start.offer(self.game)
        return (L.partner.want, p.name) if p is not None and L.partner.want else None

    def call_ended(self, call):
        self.lt.end("local call ended")
        self.in_end = True
        if call.get("hello"):
            self.saturn_caps, self.loads.next_load = 0, None
        if self.links and self.links.ls and not self.links.ls.boot.reattach() and self.links.ls.active:
            self.links.ls.end("local call ended")
        pt = self.links.relay.patch if self.links else None
        if pt and pt.active and (call.get("hello") or call.get("resumed")):
            self.links.relay.hold("local call ended")
            self.in_end = False
            return
        if self.links and call.get("hello"):
            self.links.relay.end("local call ended")
            self.links.partner.clear_ready("local call ended", forget=call.get("ver", 0) < LOBBY_SATURN_VERSION)
            self.links.set_local(where=W_AWAY, partner=NO_HID)
        self.in_end = False

    def _hung_up(self, call, body):
        """A BYE nobody calls back from: the menu's plain one. A disc's, or any without --keep-line, may be on its way
        back to the menu, whose own call then wants the seat."""
        L = self.links
        return (self.line.keep_s and body[:1] != bytes([BYE_KEEP]) and call.get("hello_game") == 0 and
                bool(call["caps"] & CAP_LOADS_DISCS) and
                not (call.get("loading") or call.get("returning") or L.presence.loading or L.presence.returning))

    def error(self, seq, code, arg=0):
        return encode(T_ERROR, seq, bytes([code, arg]))

    def ok(self, seq):
        return encode(T_OK, seq, b"\x00\x00")

    def set_game(self, body, off):
        if len(body) < off + 4:
            return False
        game = struct.unpack(">I", body[off:off + 4])[0]
        title, end = _lenstr(body, off + 4, TITLE_MAX)
        if title is None:
            return False
        self.game, self.title = game, _ascii(title)
        if self.links:
            self.links.set_local(game=self.game, title=self.title)
        return True

    def _answers(self):
        """What answers each request, as (call, seq, body) -> reply bytes; and those that need the other helpers."""
        return {
            T_HELLO: self.hello.answer, T_SET_NAME: self._set_name, T_MY_GAME: self._my_game, T_POLL: self._poll,
            T_TITLE_Q: self._title, T_BYE: self._bye, T_GAMES_Q: self._games, T_PICK: self._pick,
            T_MY_GAMES: self.our_games.on_my_games, T_LOADING: self.loads.on_loading, T_LT_GO: self._link_test,
            T_SAVE_PUT: self.saves.put, T_SAVE_Q: self.saves.piece, T_SAVE_HAVE: self.saves.have,
            T_SAVE_ZPUT: self.saves.put_packed, T_SAVE_ZQ: self.saves.packed_piece,
        }, {
            T_ROOMS_Q: self.room_requests.rooms, T_ROOM_Q: self.room_requests.room,
            T_ROOM_DO: self.room_requests.do_once, T_FIND: self.room_requests.find, T_CANCEL_FIND: self._cancel_find,
            T_ONLINE: self._online, T_ASK: self._ask, T_ANSWER: self._answer, T_READY: self._ready,
            T_UNREADY: self._unready, T_GO: self._go, T_DROP: self._drop,
        }

    def handle(self, call, ftype, seq, body):
        """Reply bytes for one request, or None."""
        if self.links and self.links.ls:
            self.links.ls.boot.saturn_spoke()
        if ftype == T_HELLO:
            return self.answers[ftype](call, seq, body)
        if ftype not in self.answers and ftype not in self.asks_others:
            log.debug("type %02X ignored", ftype)
            return None
        if not call["hello"]:
            return self.error(seq, E_NEED_HELLO)
        alone = ftype == T_POLL and call["ver"] >= LOBBY_SATURN_VERSION and not (len(body) >= 2 and body[1] & 1)
        by_menu = ftype == T_ROOM_DO and body[:1] == bytes([RO_DISC])
        if self.links and not alone and not by_menu:        # its player did something
            self.links.presence.touch()
        if ftype in self.answers:
            return self.answers[ftype](call, seq, body)
        if not self.links:
            return self.error(seq, E_NO_LINKS)
        return self.asks_others[ftype](call, seq, body)

    def _set_name(self, call, seq, body):
        raw, _ = _lenstr(body, 0, 12)
        name = _ascii(raw).strip() if raw is not None else ""
        if not NAME_RE.fullmatch(name):
            log.info("SET_NAME %r refused", raw)
            return self.error(seq, E_BAD_NAME)
        try:
            self.player.save(name)
        except OSError as e:
            log.warning("SET_NAME %r: cannot write %s (%s)", name, self.player.path, e)
            return self.error(seq, E_STORE)
        log.info("SET_NAME %r stored in %s", name, self.player.path)
        if self.links:
            self.links.set_local(name=name)
        return self.ok(seq)

    def _my_game(self, call, seq, body):
        same = len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.game
        if self.links and not same:     # the switchboard repeats HELLO's game: a start agreed since then stands
            self.links.partner.clear_ready("MY_GAME")
        if not self.set_game(body, 0):
            return self.error(seq, E_BAD_BODY)
        if self.pick == self.game:
            self.set_pick(0)
        log.info("MY_GAME %08X %r", self.game, self.title)
        if self.lab:    # lab mode hook: a game step's session file is published now (lab_game.py)
            self.lab.on_my_game(self.game)
        return self.ok(seq)

    def _poll(self, call, seq, body):
        """What our Saturn has to do next (START, LOAD), else what is new (STATE)."""
        if call.get("was_reset"):
            self.loads.reset_back(call)
        if self.links and self.links.presence.returning and not call.get("returning") and \
                not (self.loads.next_load and self.loads.next_load[0] == LOBBY_PICK):
            self.links.presence.set_returning(False)
        start = self.links.relay.start_body() if self.links else None
        ls = self.links.ls if self.links else None
        if ls and ls.boot.pending and not ls.shared_save.waiting and ls.game == self.game:
            start = ls.boot.pending
            call["ls_offered"] = ls.sid
        if start:
            return encode(T_START, seq, start)
        load = self.loads.body()
        if load and not self.loads.room_first(call):
            return encode(T_LOAD, seq, load)
        call["stated"] = not load       # it reads its room now; no more STATEs once a LOAD stands
        busy = F_GAMES_BUSY if self.our_games.busy() else 0
        if not self.links:
            return encode(T_STATE, seq, bytes([busy, 0]))
        gen = self.our_games.pick_list()[1] if call["ver"] >= LOBBY_SATURN_VERSION else 0
        return encode(T_STATE, seq,
                      self.links.view.state_body(call["ver"] >= PICK_SATURN_VERSION, busy, call["ver"],
                                                 body[0] if body else 0, gen,
                                                 body[2] if len(body) >= 3 else None))

    def _title(self, call, seq, body):
        if len(body) < 4:
            return self.error(seq, E_BAD_BODY)
        game = struct.unpack(">I", body[:4])[0]
        title = self.links.view.title_for(game) if self.links else (self.title if game == self.game else "")
        return encode(T_TITLE, seq, body[:4] + _pack_str(title, TITLE_MAX))

    def _bye(self, call, seq, body):
        log.info("BYE reason %d", body[0] if body else 0)
        self.loads.menu_disc, call["was_reset"] = None, False
        if self.links:
            self.links.presence.said_bye = True
            if self._hung_up(call, body):
                self.links.rooms.leave_all("our player hung up")
        call["close"] = "BYE: the Saturn hangs up"
        call["linger"] = True
        call["keep"] = body[:1] == bytes([BYE_KEEP])
        return self.ok(seq)

    def _games(self, call, seq, body):
        busy = self.our_games.busy()
        if call["ver"] >= LOBBY_SATURN_VERSION and self.links:
            if len(body) > 1 and body[1]:
                rows, gen, busy = self.our_games.of_player(body[1])
            else:
                rows, gen = self.our_games.pick_list()
            return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0, rows, gen, busy))
        if self.our_games.from_saturn is not None:
            rows = [(gid, GAME_HERE, t) for gid, t in self.our_games.mine()[0]]
            return encode(T_GAMES, seq,
                          self.shelf.page(body[0] if body else 0, rows, self.our_games.source()[0], busy))
        return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0))

    def _link_test(self, call, seq, body):
        self.lt.begin(body)
        call["lt_go"] = True
        return encode(T_GO_ACK, seq)

    def _done(self, seq, err):
        return self.error(seq, err) if err else self.ok(seq)

    def _online(self, call, seq, body):
        self.links.presence.set_online(bool(body[0]) if body else True)
        return self.ok(seq)

    def _ask(self, call, seq, body):
        return self._done(seq, self.links.partner.ask(body[0]) if body else E_BAD_BODY)

    def _answer(self, call, seq, body):
        if len(body) < 2:
            return self.error(seq, E_BAD_BODY)
        return self._done(seq, self.links.partner.ask(body[0]) if body[1] else self.links.partner.decline(body[0]))

    def _cancel_find(self, call, seq, body):
        self.links.finder.cancel()
        return self.ok(seq)

    def _ready(self, call, seq, body):
        if len(body) < 5:
            return self.error(seq, E_BAD_BODY)
        return self._done(seq, self.links.partner.ready(body[0], struct.unpack(">I", body[1:5])[0]))

    def _unready(self, call, seq, body):
        return self._done(seq, self.links.partner.unready())

    def _go(self, call, seq, body):
        """Our Saturn starts the game it was given the START of."""
        if len(body) < 5:
            return self.error(seq, E_BAD_BODY)
        idx, game = body[0], struct.unpack(">I", body[1:5])[0]
        if self.links.ls and self.links.ls.boot.pending:
            if not self.saves.offered(call) or not self.links.ls.boot.go(game):
                return self.error(seq, E_NO_MATCH)
            call["ls_go"] = self.links.presence.slow_back = True
            return encode(T_GO_ACK, seq)
        if not self.links.relay.go(idx, game):
            log.info("GO %d %08X refused: no such start pending", idx, game)
            return self.error(seq, E_NO_MATCH)
        call["go"] = True
        call["relay_game"] = game
        self.links.presence.slow_back = True
        return encode(T_GO_ACK, seq)

    def _drop(self, call, seq, body):
        if not body:
            return self.error(seq, E_BAD_BODY)
        return self.ok(seq) if self.links.drop(body[0]) else self.error(seq, E_NO_PEER)


# -- the browser companion: a page on the home network for this helper's player (notes/design.md, "Companion") --

WEB_PORT = 7926
WEB_POLL_S = 0.5            # how often a parked long-poll is checked for a change
# the page's looks: NAME.json beside this script (--page-theme NAME)
THEMES_DIR = os.path.join(os.path.dirname(os.path.abspath(globals().get("__file__", "sbhelper.py"))), "themes")
WEB_WAIT_S = 20.0
WEB_IDLE_S = 10.0           # a connection that has not sent a whole request by then is closed
WEB_MAX_CONNS = 16
WEB_MAX_REQ = 16384
WEB_BIND_S = 30.0           # no LAN address yet (boot, Wi-Fi): look again this often
WEB_ERRORS = {E_NOT_HOST: "Only the host can do that.", E_NO_ROOM: "That room is gone.",
              E_PRIVATE: "That room is private: you need an invite.", E_PLAYING: "That room is playing a game.",
              E_NO_GAME: "Pick a game first.", E_NOBODY: "Not enough players with the game for it.",
              E_SEAT: "That seat is taken.", E_NO_PEER: "That player is not linked.", E_FULL: "That room is full.",
              E_DISC: "Not everyone's disc is the room's version: see the room's news.",
              E_BUSY: "You are in a game.", E_STARTING: "The game is starting: cancel the start first.",
              E_NOT_IN_GAME: "They are not in this game: they can play from the next one.",
              E_PORT_OFF: "No pad is plugged in that port this game (a COM or OFF plays it)."}
WHERE_TEXT = {W_WITH_ME: "Playing with you", W_IDLE: "Idle", W_GONE: "Gone", W_RETURNING: "Returning",
              W_RECONNECTING: "Reconnecting", W_OFFLINE: "Offline"}
MEMBER_FLAGS = ((M_HOST, "HOST"), (M_NO_GAME, "NO GAME"), (M_LOST, "LOST"), (M_OLD, "NO ROOMS ON ITS MENU"),
                (M_LOADING, "LOADING"), (M_LOADED, "READY"))
PHASE_TEXT = ("In the room", "Starting", "Starting", "Playing")


def lan_address():
    """The address this host's default route leaves by, if it is a private one; else None (no page)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("198.51.100.1", 9))      # a route lookup only: UDP connect sends nothing
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return ip if web_host_ok(ip) else None


HOME_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
                                               "169.254.0.0/16", "::1/128", "fc00::/7", "fe80::/10")]


def _home(ip):
    """A home-network address (RFC 1918, loopback, link-local); not CGNAT 100.64/10, which other customers share."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    return any(a in n for n in HOME_NETS if n.version == a.version)


def web_host_ok(ip):
    """The page may only listen on a home-network IPv4 address: never 0.0.0.0, never a public one."""
    return "." in ip and _home(ip)


def web_client_ok(ip):
    return _home(ip)


def web_hostname_ok(host):
    """The Host header: an address or a home-network name. A public name is a DNS-rebinding page, refused."""
    host = host.strip().lower()
    if host.startswith("["):
        host = host[1:host.find("]")] if "]" in host else ""
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    return bool(re.fullmatch(r"[a-z0-9-]+", host)) or host.endswith((".local", ".lan", ".home", ".home.arpa",
                                                                      ".internal"))


class Companion:
    """What the page shows and does: every action is this helper's player's, under the same rules as its Saturn."""

    OPS = ("create", "join", "leave", "answer", "invite", "game", "private", "seat", "request", "grant", "start",
           "decide", "end", "kick", "lt_set", "switch", "restart", "delay", "method", "house")
    HOST_OPS = ("game", "private", "grant", "start", "decide", "end", "kick", "switch", "restart", "delay")
    DECIDE = {"go": DEC_GO, "wait": DEC_WAIT, "cancel": DEC_CANCEL}

    def __init__(self, helper):
        self.H, self.L = helper, helper.links  # type: Helper, Links
        self.cost_s, self.builds = 0.0, 0

    def _title(self, game):
        return (self.L.view.title_for(game) or "%08X" % game) if game else ""

    def _where(self, where, game):
        t = self._title(game)
        if where == W_SWITCHBOARD:
            return "In lobby"
        if where == W_WITH_OTHER:
            return ("Playing " + t).strip()
        if where == W_SWITCHING:
            return ("Picked " + t).strip()
        if where == W_LOADING:
            return ("Loading " + t).strip()
        return WHERE_TEXT.get(where, "Joining")

    def _mine(self):
        L, H = self.L, self.H
        if H.launch.press_reset:
            return "Game over: press Reset"
        if L.presence.returning:
            return "Returning to the room"
        if L.presence.away_said():
            return self._where(*L.view.status_of(L.hid))
        if H.launch.lobby_loading or (H.launch.at is not None and H.launch.lobby):
            return "Loading the lobby"
        if L.presence.loading or H.launch.at is not None:
            return self._where(W_LOADING, L.partner.want or H.pick)
        where = L.presence.where()
        if L.view.lobby_state() == LB_OFFLINE and where != W_PLAYING:
            return "Offline"
        if where == W_PLAYING:
            pt = L.relay.patch
            if not ((L.ls is not None and L.ls.active) or (pt is not None and (pt.active or pt.held_since is not None))):
                return "Game over: press Reset" if not H.launch.lobby_disc_here() else "Game over"
            return ("Playing " + self._title(L.local["game"])).strip()
        if where == W_SWITCHBOARD and L._lflags(False) & L_IDLE:
            return "Idle"
        return self._where(*(L.view.status_of(L.hid) if where == W_AWAY else (where, L.local["game"])))

    def _theirs(self, p):
        w = self.L.view.row_where(p, True, True)
        return self._where(*(self.L.view.status_of(p.hid) if w[0] in (W_AWAY, W_RECONNECTING, W_LOST) else w))

    def _who(self, h, r=None):
        return {"id": h.hex(), "name": self.L.rooms.name_of(h, r), "me": h == self.L.hid}

    def _member(self, r, h):
        R = self.L.rooms
        fl = r.mflags.get(h, 0)
        p = self.L.peers.get(h)
        status = self._mine() if h == self.L.hid else (self._theirs(p) if p else "")
        if r.playing:
            fl &= ~M_OLD                # a game's own switchboard never shows rooms
        live = self.L.rooms.live_ports.now(r)
        seat = r.seat_of(h)
        if live and (seat is None or seat >= live[1] or seat in live[2]) and status.startswith("Playing"):
            status = "Watching " + r.title
        ls = self.L.ls
        c = ls.rcfg if ls is not None and ls.rcfg and ls.rcfg["sid"] == ls.sid else None
        port = ls.port_of(h) if c else None
        if port is not None and ls.seat_gone(port) and not status.startswith("Returning"):
            status = "Left - idle pad"
        if status == "In lobby":       # on the menu, here; or a start's member on its game disc before play
            w, g = self.L.view.status_of(h)
            status = self._where(W_LOADING, g) if w == W_LOADING else "In the room"
        out = dict(self._who(h, r), status=status, tags=[t for bit, t in MEMBER_FLAGS if fl & bit])
        if h == R.next_host(r):
            out["tags"].append("NEXT HOST")
        if h in r.requests:
            out["wants"] = r.requests[h] + 1
        out["watching"] = r.seat_of(h) is None
        line = self.L.versions.member_line(r, h)
        if line:
            out["disc"] = line
        return out

    def _room(self, r):
        R, me = self.L.rooms, self.L.hid
        host = r.host == me
        live = R.live_ports.now(r)
        seats = []
        for i, s in enumerate(r.seats):
            seats.append(dict(self._member(r, s[0]), seat=i + 1) if s else {"seat": i + 1})
            if live:
                seats[-1]["port"] = "now" if i < live[1] and i not in live[2] else "off" if i < live[1] else "out"
        out = {"id": "%08x" % r.rid, "host": self._who(r.host, r), "i_host": host, "game": "%08x" % r.game,
               "title": r.title, "private": r.private, "playing": r.playing, "seats": seats,
               "delay_mode": DELAY_MODES[r.dmode], "delay_fix": r.fix,
               "delay_default": dict(enumerate(DELAY_MODES)).get(R.game_settings.default_mode(r)),
               "watching": [self._member(r, h) for h in r.members if r.seat_of(h) is None],
               "invited": [self._who(h, r) for h in r.invites],
               "requests": [dict(self._who(h, r), seat=s + 1) for h, s in r.requests.items()],
               "my_seat": None if r.seat_of(me) is None else r.seat_of(me) + 1,
               "my_request": r.requests[me] + 1 if me in r.requests else None, "games": [],
               "phase": ("idle", "loading", "waiting", "playing")[r.phase], "secs": R.host_start.countdown(),
               "used": game_seats(r.title, r.game)[0] if r.game else ROOM_SEATS_MAX,
               "not_loaded": [R.name_of(h, r) for h in (R.start_loading.missing(r) if r.phase in (PH_LOADING, PH_WAITING) else [])],
               "live": bool(live and host), "in_game": sorted(h.hex() for h in live[3]) if live else [],
               "can_ask": not host and (r.phase == PH_IDLE or bool(live)),   # a guest asks for a seat mid-game too
               "switching": bool(host and R.our_start.switching and R.our_start.switching[0] == r.rid)}
        if host:
            for g, fl, t in self.H.our_games.room_rows():
                if fl & GAME_HERE:
                    out["games"].append({"id": "%08x" % g, "title": t, "all": bool(fl & GAME_PLAYABLE),
                                         "without": [R.name_of(h, r) for h in R.who_plays.counted(r) if not R.who_plays.has_game(h, g)]})
            out["no_games"] = R.who_plays.why_me() or NO_GAMES_HERE
            out["games"].sort(key=lambda x: (x["title"].encode("ascii", "replace"), x["id"]))     # the panel's order
        return out

    def _health(self):
        L, ls = self.L, self.L.ls
        now = L.clock()
        if ls is not None and ls.sid is not None:
            ports = ls.relay.ports if ls.relay else ls.ports
            names = ["" if s is None or s >= len(ls.srcs) or not ls.srcs[s] else ls._src_name(s) for s in ports]
            names += ["P%d" % (i + 1) for i in range(len(names), ls.seats)]
            f = ls.feed
            delay = ls.session_log.health["delay"] if ls.session_log.health else ls.delay
            out = {"kind": "lockstep", "title": self._title(ls.game), "delay": delay, "seats": ls.seats,
                   "host": L.rooms.name_of(ls.host_hid), "you_host": ls.host, "started": ls.active,
                   "you": {"seat": None if ls.seat is None else ls.seat + 1, "stalls": f.aux["stalls"],
                           "drops": f.aux["drops"], "rx_bad": f.aux["rx_bad"], "runs": f.run + 1},
                   "report": None, "desyncs": ls.relay.desync if ls.relay and ls.relay.checked_n else None,
                   "checks": ls.relay.desync_text(ls._src_name) if ls.relay else None, "sid": "%08x" % ls.sid,
                   "first_differed": dict((p, f) for p, (f, _) in ls.relay.part_first.items()) if ls.relay else None,
                   "method": ls.host_delay.method_view() if ls.host and ls.room else None}
            h = ls.session_log.health
            if h:
                rows = [dict(x, seat=i + 1, name=names[i]) for i, x in enumerate(h["rows"][:len(names)])]
                live = [x for x in rows if not x["gone"] and x["held"]]
                worst = max(live, key=lambda x: x["held"]) if live else None
                out["report"] = {"frame": h["frame"], "fps": None if h["fps"] is None else round(h["fps"], 1),
                                 "rows": [dict(x, late=None if x["late"] is None else round(x["late"])) for x in rows],
                                 "waits_on": worst["name"] if worst else None, "t": round(h["t"], 1)}
            return out, (now - h["t"]) if h else None
        pt = L.relay.patch
        if pt is not None and pt.active:
            p = L.peers.get(pt.hid)
            return ({"kind": "relay", "title": self._title(pt.game), "partner": pt.name, "sent": pt.tx_bytes,
                     "received": pt.rx_bytes, "lost": pt.lost}, (now - p.last_rx) if p else None)
        return None, None

    def state(self):
        """(state, live): live (ages, the page's own cost) changes every call and is left out of the version."""
        t0 = time.perf_counter()
        L, R, me = self.L, self.L.rooms, self.L.hid
        mine = R.room()
        can_invite = mine is None or mine.host == me

        def where(h, status):
            r = R.room_of(h)
            if r is None or status != "In lobby":
                return status
            return "In your room" if r.host == me else "In %s's room" % R.name_of(r.host, r)
        players = [dict(self._who(me), status=where(me, self._mine()), room=mine is not None, invite=False)]
        others = []
        for p in L.view.shown():
            if p.state == "gone":
                continue
            status = self._theirs(p)
            others.append(dict(self._who(p.hid), status=where(p.hid, status), room=R.in_room(p.hid),
                               free=status == "In lobby" and not R.in_room(p.hid),
                               invited=bool(mine and p.hid in mine.invites),
                               invite=can_invite and p.state == "linked" and not (
                                   mine and (p.hid in mine.members or p.hid in mine.invites))))
        players += sorted(others, key=lambda x: not x.pop("free"))     # free players first
        rooms = []
        for r in R.screen.listed():
            if r.rid == R.mine:
                continue
            rooms.append({"id": "%08x" % r.rid, "host": self._who(r.host, r), "title": r.title,
                          "private": r.private, "playing": r.playing, "seats": len(r.seats), "taken": r.taken(),
                          "members": len(r.members), "invited": R.invited(r),
                          "who": [R.name_of(h, r) for h in r.members],
                          "can_join": not r.playing and (not r.private or R.invited(r))})
        health, age = self._health()
        code, until = R.note
        if mine:
            where = ("Your room" if mine.host == me else "%s's room" % R.name_of(mine.host, mine)) + \
                " - " + (mine.title or "no game yet") + " - " + PHASE_TEXT[mine.phase]
        else:
            where = ("Not in the lobby", "Looking for players", "In the lobby", "Left the lobby (idle)", "Offline",
                     "Lobby full", "Left the lobby (Saturn off)")[L.view.lobby_state()]
        prompt = L.ls.title_prompt() if L.ls is not None else None
        if prompt:
            where = prompt
        st = {"me": dict(self._who(me), status=players[0]["status"]), "lobby": L.view.lobby_state(), "players": players,
              "prompt": prompt,
              "mister": bool(self.H.launcher and self.H.launcher.available()),
              "where": where, "news": L.news.now()[1] or None, "out_of_date": [t for _, t, _ in L.view.out_of_date()],
              "rooms": rooms, "room": self._room(mine) if mine else None, "health": health,
              "todo": self.H.launch.manual_step(),
              "linktest": self.H.lt.view(), "house": {"mode": L.household.mode(), "forced": L.household.forced},
              "note": WEB_ERRORS.get(code, "Refused (error %d)." % code)
              if code not in (0, E_RESTARTED) and L.clock() < until else None}
        st.update(L.notes.view())
        self.cost_s += time.perf_counter() - t0
        self.builds += 1
        return st, {"age": None if age is None else round(age, 1),
                    "cost_ms": round(self.cost_s * 1000.0 / self.builds, 2), "builds": self.builds}

    def method(self, req):
        """The room's host, while its helper runs the game's lockstep: Adaptive or Fixed n from the next frame bundled,
        and the room's mode with it (Per player only through "delay", for the next game)."""
        L, R = self.L, self.L.rooms
        r, ls = R.room(), L.ls
        if r is None or r.host != L.hid:
            return 403, {"ok": False, "error": WEB_ERRORS[E_NOT_HOST]}
        mode, n = req.get("mode"), req.get("n")
        try:
            n = None if n is None else int(n)
        except (TypeError, ValueError):
            return 400, {"ok": False, "error": "Bad request."}
        if mode not in ("adaptive", "fixed") or (mode == "fixed") != (n is not None) or \
                (n is not None and not LS_DELAY_MIN <= n <= LIVE_FIXED_MAX):
            return 400, {"ok": False, "error": "Adaptive, or Fixed %d to %d." % (LS_DELAY_MIN, LIVE_FIXED_MAX)}
        if ls is None or not ls.host or ls.sid is None:
            return 409, {"ok": False, "error": "No game of yours is playing: pick the room's input delay instead."}
        m = DELAY_MODES.index(mode)
        err = ls.host_delay.method_refused(m, n)
        if not err:
            R.set_delay_mode(m, n if n in FIX_FRAMES else 0)     # the room shows it; it ends any method set before
            err = ls.host_delay.method(m, n)
        log.info("companion: method %s%s -> %s", mode, "" if n is None else " %d" % n, err or "OK")
        L.presence.touch()
        return (409, {"ok": False, "error": err, "method": ls.host_delay.method_view()}) if err else \
            (200, {"ok": True, "method": ls.host_delay.method_view()})

    def act(self, req):
        """(HTTP status, reply) for one action from the page."""
        L, R, me = self.L, self.L.rooms, self.L.hid
        op = req.get("op") if isinstance(req, dict) else None
        if op == "note":
            return self.L.notes.from_page(req)
        if op not in self.OPS:
            return 400, {"ok": False, "error": "Unknown action."}
        if op == "lt_set":
            return self.H.lt.set_from_page(req)
        if op == "method":
            return self.method(req)
        if op == "house":
            if req.get("value") not in list(HOUSE_MODES):
                return 400, {"ok": False, "error": "Bad request."}
            if L.household.forced:
                return 409, {"ok": False, "error": "This helper was started with --lan-addr, which decides it."}
            L.household.choose(req["value"])
            return 200, {"ok": True}
        try:
            kw = {}
            if op in ("invite", "seat", "grant", "kick"):
                kw["hid"] = bytes.fromhex(req["player"])
                if len(kw["hid"]) != 8:
                    raise ValueError("player")
            if op in ("join", "answer"):
                kw["rid"] = int(req["room"], 16)
            if op in ("seat", "request"):
                s = req.get("seat")
                kw["seat"] = None if s is None else int(s) - 1
                if kw["seat"] is not None and not 0 <= kw["seat"] < ROOM_SEATS_MAX:
                    raise ValueError("seat")
            if op in ("game", "switch"):
                kw["game"] = int(req["game"], 16)
            if op in ("create", "private"):
                kw["private"] = bool(req.get("private"))
            if op == "delay":
                kw["mode"] = DELAY_MODES.index(req["mode"])
            if op in ("grant", "answer"):
                kw["yes"] = bool(req.get("yes"))
            if op == "join":
                kw["watch"] = bool(req.get("watch"))
            if op == "decide":
                kw["what"] = self.DECIDE[req["what"]]
        except (KeyError, ValueError, TypeError, AttributeError):
            return 400, {"ok": False, "error": "Bad request."}
        r = R.room()
        hosting = r is not None and r.host == me
        if not hosting and (op in self.HOST_OPS or (op == "seat" and kw["hid"] != me) or
                            (op == "invite" and r is not None)):
            log.info("companion: %s refused: not the host", op)
            return 403, {"ok": False, "error": WEB_ERRORS[E_NOT_HOST]}
        err, arg = R.do("switch" if op == "restart" else op, **kw)
        L.presence.touch()
        log.info("companion: %s %s -> %s", op, " ".join("%s=%s" % (k, v.hex() if isinstance(v, bytes) else v)
                                                      for k, v in sorted(kw.items())), "error %d" % err if err else "OK")
        if err:
            lacks = err == E_NOT_IN_GAME and op in ("game", "start", "switch", "restart", "invite")   # the news names them
            why = L.news.now()[1] + "." if lacks else \
                R.refusal if err in (E_OLD_HELPER, E_NOT_LINKED, E_NOT_READY, E_TOO_MANY) else WEB_ERRORS.get(err, "Error %d." % err)
            return 403 if err == E_NOT_HOST else 409, {"ok": False, "error": why}
        return 200, {"ok": True, "arg": arg}


class Web:
    """The companion page and its JSON on one TCP port, in the Server's select loop. Connection: close throughout."""

    def __init__(self, companion, sel, host="auto", port=WEB_PORT, clock=time.monotonic, udp_host="0.0.0.0",
                 listen=True):
        self.C, self.sel, self.spec, self.port, self.clock = companion, sel, host, port, clock
        self.udp_host = udp_host
        self.lsock, self.addr, self.conns = None, None, {}
        self.next_bind = 0.0
        self.said = None
        self.next_check = 0.0
        self.theme = None               # --page-theme NAME; None: the theme named like our Saturn's menu, if there is one
        self.themes_dir = THEMES_DIR
        self.theme_said = set()         # the theme problems logged (once each)
        if listen:
            self.bind()
        else:
            self.next_bind = float("inf")

    def _want(self):
        if self.spec != "auto":
            return self.spec if web_host_ok(self.spec) else None
        if self.udp_host not in ("", "0.0.0.0"):
            return self.udp_host if web_host_ok(self.udp_host) else None
        return lan_address()

    def bind(self):
        now = self.clock()
        self.next_bind = now + WEB_BIND_S
        want = self._want()
        if self.lsock is not None and want == self.addr[0]:
            return
        if want is None:
            if self.said != "none":
                log.info("companion page off for now: no private address to serve it on (looking again every %.0f s)",
                         WEB_BIND_S)
                self.said = "none"
            return
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((want, self.port))
            s.listen(8)
        except OSError as e:
            s.close()
            if self.said != ("err", want, str(e)):
                log.warning("companion page: cannot listen on %s:%d: %s", want, self.port, e)
                self.said = ("err", want, str(e))
            return
        self.close_listen()
        s.setblocking(False)
        self.lsock, self.addr = s, s.getsockname()
        self.sel.register(s, selectors.EVENT_READ, ("web", None))
        self.said = None
        log.info("companion page on http://%s:%d/ (anyone on this home network can open it; it is not reachable from "
                 "the internet)", self.addr[0], self.addr[1])

    def close_listen(self):
        if self.lsock is not None:
            self.sel.unregister(self.lsock)
            self.lsock.close()
            self.lsock = None

    def close(self):
        for sock in list(self.conns):
            self._drop(sock)
        self.close_listen()

    def next_due(self):
        due = [self.next_bind] + [c["until"] for c in self.conns.values()]
        if any("parked" in c for c in self.conns.values()):
            due.append(self.next_check)
        return max(0.0, min(due) - self.clock())

    def on_event(self, key, mask):
        if key.fileobj is self.lsock:
            try:
                sock, peer = self.lsock.accept()
            except OSError:
                return
            if not web_client_ok(peer[0]) or len(self.conns) >= WEB_MAX_CONNS:
                sock.close()
                return
            sock.setblocking(False)
            self.conns[sock] = {"peer": peer, "buf": b"", "out": b"", "until": self.clock() + WEB_IDLE_S}
            self.sel.register(sock, selectors.EVENT_READ, ("web", sock))
            return
        sock = key.fileobj
        c = self.conns.get(sock)
        if c is None:
            return
        if mask & selectors.EVENT_WRITE and c["out"]:
            self._flush(sock, c)
            return
        if mask & selectors.EVENT_READ:
            try:
                data = sock.recv(4096)
            except OSError:
                data = b""
            if not data:
                self._drop(sock)
                return
            if c["out"] or "parked" in c:
                return
            c["buf"] += data
            if len(c["buf"]) > WEB_MAX_REQ:
                return self._reply(sock, 413, {"error": "too big"})
            req = self._parse(c["buf"])
            if req is not None:
                self._serve(sock, c, *req)

    @staticmethod
    def _parse(buf):
        """(method, path, query, headers, body) once a whole request is in, else None; a bad one is ("BAD", ...)."""
        end = buf.find(b"\r\n\r\n")
        if end < 0:
            return None
        try:
            lines = buf[:end].decode("latin-1").split("\r\n")
            method, target, _ = lines[0].split(" ", 2)
            headers = {}
            for ln in lines[1:]:
                k, _, v = ln.partition(":")
                headers[k.strip().lower()] = v.strip()
            n = int(headers.get("content-length", "0"))
        except ValueError:
            return "BAD", "", "", {}, b""
        if len(buf) < end + 4 + n:
            return None
        path, _, query = target.partition("?")
        return method, path, query, headers, buf[end + 4:end + 4 + n]

    def handle(self, method, path, query, headers, body, client):
        """(status, content type, body, park): park is the version a long-poll waits to change from, else None."""
        if not web_client_ok(client):
            return 403, "application/json", b'{"error":"not on this network"}', None
        if not web_hostname_ok(headers.get("host", "")):
            return 403, "application/json", b'{"error":"bad Host"}', None
        if method == "GET" and path in ("/", "/index.html"):
            return 200, "text/html; charset=utf-8", self.page_for(self.page_theme()), None
        if method == "GET" and path == "/api/state":
            q = dict(kv.partition("=")[::2] for kv in query.split("&") if kv)
            ver, data = self._state()
            if q.get("v") == ver:
                return 200, "application/json", None, ver
            return 200, "application/json", data, None
        if method == "POST" and path == "/api/do":
            # a custom header and a JSON type make a browser preflight any cross-site POST, which is never answered
            if headers.get("x-switchboard") != "1" or not headers.get("content-type", "").startswith(
                    "application/json"):
                return 403, "application/json", b'{"error":"missing X-Switchboard"}', None
            try:
                req = json.loads(body.decode("utf-8"))
            except ValueError:
                return 400, "application/json", b'{"error":"bad JSON"}', None
            status, reply = self.C.act(req)
            self.next_check = 0.0           # parked polls see the change at once
            return status, "application/json", json.dumps(reply).encode(), None
        if path == "/favicon.ico":
            return 204, "text/plain", b"", None
        return 404, "application/json", b'{"error":"not found"}', None

    @property
    def page(self):
        """The page in switchboard's own look."""
        return COMPANION_HTML.encode()

    def page_theme(self):
        """The theme the page is asked for: --page-theme when given, else the one named like our Saturn's menu (its HELLO
        title, e.g. AETHER: themes/aether.json), or None."""
        if self.theme:
            return self.theme
        H = self.C.H if self.C is not None else None
        title = H.menu_title if H is not None else None
        return theme_name(AETHER_TITLE if title == LOBBY_TITLE else title) if title else None

    def page_for(self, name):
        """The page in that theme's look; switchboard's own when it is None, missing or bad (a given one is logged)."""
        if not name:
            return self.page
        theme, why = load_theme(name, self.themes_dir)
        if theme is None:
            if self.theme and (name, why) not in self.theme_said:
                self.theme_said.add((name, why))
                log.warning("page theme %r: %s; the page keeps switchboard's look", name, why)
            return self.page
        return companion_html(theme).encode()

    def _state(self):
        st, live = self.C.state()
        raw = json.dumps(st, sort_keys=True)
        ver = hashlib.sha1(raw.encode()).hexdigest()[:16]
        return ver, ('{"v":"%s","live":%s,"state":%s}' % (ver, json.dumps(live), raw)).encode()

    def _serve(self, sock, c, method, path, query, headers, body):
        if method == "BAD":
            return self._reply(sock, 400, {"error": "bad request"})
        status, ctype, data, park = self.handle(method, path, query, headers, body, c["peer"][0])
        if park is not None:
            now = self.clock()
            c.update(parked=park, until=now + WEB_WAIT_S)
            if self.next_check < now:
                self.next_check = now + WEB_POLL_S
            return
        self._send(sock, c, status, ctype, data)

    def _reply(self, sock, status, obj):
        self._send(sock, self.conns[sock], status, "application/json", json.dumps(obj).encode())

    def _send(self, sock, c, status, ctype, data):
        reason = {200: "OK", 204: "No Content", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                  409: "Conflict", 413: "Payload Too Large"}.get(status, "OK")
        head = ("HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-store\r\n"
                "Connection: close\r\nX-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\n"
                "Content-Security-Policy: default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "frame-ancestors 'none'\r\n\r\n" % (status, reason, ctype, len(data)))
        c.pop("parked", None)
        c["out"] = head.encode() + data
        c["until"] = self.clock() + WEB_IDLE_S
        self.sel.modify(sock, selectors.EVENT_READ | selectors.EVENT_WRITE, ("web", sock))
        self._flush(sock, c)

    def _flush(self, sock, c):
        try:
            n = sock.send(c["out"])
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            return self._drop(sock)
        c["out"] = c["out"][n:]
        if not c["out"]:
            self._drop(sock)

    def _drop(self, sock):
        if self.conns.pop(sock, None) is not None:
            self.sel.unregister(sock)
        sock.close()

    def tick(self):
        now = self.clock()
        if now >= self.next_bind:
            self.bind()
        parked = [(s, c) for s, c in self.conns.items() if "parked" in c]
        if parked and now >= self.next_check:
            self.next_check = now + WEB_POLL_S
            ver, data = self._state()
            for s, c in parked:
                if c["parked"] != ver or now >= c["until"]:
                    self._send(s, c, 200, "application/json", data)
        for s, c in list(self.conns.items()):
            if "parked" not in c and now >= c["until"]:
                self._drop(s)


COMPANION_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@TITLE@@</title>
<style>
:root{--bg:#10131c;--card:#1b2030;--line:#2c3348;--fg:#e8ecf5;--dim:#8b93a8;--acc:#3d7eff;--ok:#2fb36b;--warn:#e0a526;--bad:#e0524c;
--hi:var(--acc);--grad:none;--pad-top:12px;--pad-right:12px;--pad-left:12px;--h1-spacing:.04em;--h1-height:1.35}
*{box-sizing:border-box}
body{margin:0;background:var(--grad) fixed,var(--bg);color:var(--fg);font:17px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:760px;margin:0 auto;padding:var(--pad-top) var(--pad-right) 40px var(--pad-left)}
header{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;margin:4px 0 12px}
header>div:first-child{flex:1 1 0;min-width:0}.me{flex:none;max-width:45%}
h1{font-size:22px;margin:0;letter-spacing:var(--h1-spacing);line-height:var(--h1-height)}
h1 small{display:block;font-size:12px;letter-spacing:.32em;color:var(--hi)}
h2{font-size:15px;text-transform:uppercase;letter-spacing:.08em;color:var(--dim);margin:0 0 10px}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin:0 0 12px}
.me{text-align:right}.me b{font-size:19px}
.chip{display:inline-block;font-size:12px;font-weight:600;letter-spacing:.04em;padding:3px 8px;border-radius:99px;background:#2a3147;color:#c9d0e3;margin:2px 4px 2px 0;white-space:nowrap}
.chip.ok{background:#173d2a;color:#7fe0a8}.chip.warn{background:#463710;color:#f3cd6c}.chip.bad{background:#4a1d1c;color:#f39a95}.chip.acc{background:#1c3166;color:#a9c4ff}
.row{display:flex;align-items:center;gap:10px;padding:10px 0;border-top:1px solid var(--line);min-height:64px;flex-wrap:wrap}
.row:first-of-type{border-top:0}
.row .main{flex:1 1 140px;min-width:0}.row .name{font-weight:600;font-size:18px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .sub{color:var(--dim);font-size:14px}
.seat{width:46px;height:46px;flex:none;border-radius:10px;background:#252c40;display:flex;align-items:center;justify-content:center;font-weight:700}
.row.sel{background:#1c3166;border-radius:10px;margin:0 -8px;padding:10px 8px}
.row.target{cursor:pointer}.row.target .seat{background:var(--acc);color:#fff}
.btns{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;margin-left:auto}
.chip{max-width:100%;overflow:hidden;text-overflow:ellipsis;vertical-align:middle}
.news{background:#1c3166;border:1px solid var(--acc);border-radius:12px;padding:12px 14px;margin:0 0 12px;font-weight:600}
.where{color:var(--dim);font-size:14px;margin-top:2px}
details summary{cursor:pointer;color:var(--dim);margin-top:8px;min-height:32px}
button{font:inherit;font-weight:600;min-height:48px;min-width:48px;padding:0 16px;border-radius:10px;border:1px solid #3a4360;background:#262d42;color:var(--fg);cursor:pointer;touch-action:manipulation}
button:active{transform:translateY(1px)}
button.pri{background:var(--acc);border-color:var(--acc);color:#fff}
button.go{background:var(--ok);border-color:var(--ok);color:#06210f;font-size:20px;width:100%;min-height:60px}
button.no{background:transparent}
button:disabled{opacity:.45;cursor:default}
button.go:disabled{background:#262d42;border-color:#3a4360;color:var(--dim);opacity:1}
.big{width:100%;margin-top:8px}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.bar button{flex:1}
.bar.delays{display:grid;grid-template-columns:1fr 1fr}.delays button.dflt::after{content:"default";display:block;font-size:12px;font-weight:400;opacity:.75}
.bar button.fit{flex:0 0 auto;white-space:nowrap}.bar .sub{flex:1 1 160px;align-self:center}
button.seat{padding:0;min-width:46px;min-height:46px;border:0;color:var(--fg)}
.prompt{background:#463710;border-color:var(--warn);color:#f3cd6c}
.hint{background:#1c3166;border-radius:10px;padding:10px 12px;margin:8px 0;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.hint span{flex:1;min-width:160px}
.empty{color:var(--dim);padding:6px 0}
.toast{position:sticky;top:0;z-index:5;background:var(--bad);color:#fff;border-radius:10px;padding:12px;margin-bottom:10px;font-weight:600}
.games button{display:block;width:100%;text-align:left;margin-top:8px;min-height:56px}
.games .sub{display:block;font-weight:400;font-size:13px;color:var(--dim)}
table{width:100%;border-collapse:collapse;font-size:15px}td,th{padding:8px 4px;text-align:left;border-top:1px solid var(--line)}th{color:var(--dim);font-weight:600;font-size:13px}
.meter{height:8px;background:#252c40;border-radius:4px;overflow:hidden;min-width:60px}.meter i{display:block;height:100%;background:var(--warn)}
footer{color:var(--dim);font-size:13px;margin-top:16px}
.off{opacity:.55}
#notes form{display:flex;gap:8px;margin-top:10px}#notes input{flex:1;min-width:0;font:inherit;padding:0 10px;border-radius:10px;border:1px solid #3a4360;background:#10131c;color:var(--fg)}
</style>@@THEME@@</head>
<body><main>
<header><div><h1>@@HEADER@@</h1><div class="where" id="where"></div></div><div class="me" id="me"></div></header>
<div id="toast" class="toast" hidden></div>
<div id="app"><section><div class="empty">Connecting to your helper...</div></section></div>
<section id="notes"><h2>Notes</h2><div id="notelist" class="sub"></div><form id="noteform"><input id="notetext" maxlength="80" placeholder="A note to your room, or the lobby" autocomplete="off"><button>Send</button></form></section>
<footer>This page comes from your own Saturn's helper and acts as you. Anyone on your home network can open it; it is not reachable from the internet.</footer>
</main>
<script>
"use strict";
let S = null, V = "", sel = null, picking = false, busy = false, toastT = 0, ask = null, showOpen = false, advanced = false;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const chip = (t, k) => `<span class="chip ${k || ""}">${esc(t)}</span>`;

function statusChip(s) {
  if (!s) return "";
  const k = /^(playing|watching)/i.test(s) ? "ok" : /^(loading|picked|returning)/i.test(s) ? "acc" : /^(idle|off|joining)/i.test(s) ? "" : /^(lost|gone)/i.test(s) ? "bad" : /^(left|game over)/i.test(s) ? "warn" : "ok";
  return chip(s, k);
}
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, 4000);
}
async function act(body) {
  if (busy) return;
  busy = true;
  try {
    const r = await fetch("/api/do", {method: "POST", headers: {"Content-Type": "application/json", "X-Switchboard": "1"}, body: JSON.stringify(body)});
    const j = await r.json();
    if (!j.ok) toast(j.error || "Refused.");
  } catch (e) { toast("Your helper did not answer."); }
  busy = false;
  sel = null; picking = false; ask = null;
  poll(true);
}
function confirmBtn(label, question, body, cls) {
  return `<button class="${cls || ""}" data-ask='${esc(JSON.stringify({q: question, yes: label, body: body}))}'>${esc(label)}</button>`;
}
function askBar() {
  if (!ask) return "";
  return `<div class="hint"><span>${esc(ask.q)}</span>` + btn(ask.yes, ask.body, "pri") + `<button data-ui="noask" class="no">Cancel</button></div>`;
}
function btn(label, body, cls) {
  return `<button class="${cls || ""}" data-act='${esc(JSON.stringify(body))}'>${esc(label)}</button>`;
}

function backHint() {
  return S.mister ? "To come back to this room: OSD > Reset on the MiSTer." : "To come back to this room: press Reset on the Saturn (on a MiSTer: OSD > Reset).";
}
function tags(x) {
  return x.tags.map((t) => chip(t, t === "HOST" || t === "READY" || t === "NEXT HOST" ? "acc" : "warn")).join("") + (x.disc ? `<div>${esc(x.disc)}</div>` : "");
}
function movable(r) { return r.phase === "idle" || r.live; }
function seatRow(r, s, host) {
  const me = S.me.id, mine = s.id === me, filled = !!s.id, out = s.seat > r.used || s.port === "out";
  let cls = "row", attrs = "";
  const target = host && sel && movable(r) && s.id !== sel && s.port !== "off";
  if (target) {
    cls += " target";
    const body = {op: "seat", player: sel, seat: s.seat};
    attrs = sel === me && out ? ` data-ask='${esc(JSON.stringify({q: "P" + s.seat + " sits out of " + (r.title || "this game") + ". Move there?", yes: "Move here", body: body}))}'`
                              : ` data-act='${esc(JSON.stringify(body))}'`;
  }
  if (sel && s.id === sel) cls += " sel";
  let label = "";
  if (target) label = attrs;
  else if (movable(r) && host && filled) label = ` data-sel="${esc(s.id)}"`;
  else if (r.phase === "idle" && !host && !filled) label = ` data-ask='${esc(JSON.stringify({q: "Take P" + s.seat + (out ? " (it sits out of " + (r.title || "this game") + ")" : "") + "?", yes: "Take", body: {op: "seat", player: me, seat: s.seat}}))}'`;
  let h = `<div class="${cls}">` + (label ? `<button class="seat"${label} aria-label="P${s.seat}">P${s.seat}</button>` : `<div class="seat">P${s.seat}</div>`) + `<div class="main">`;
  if (filled) {
    const t = s.tags.includes("NO GAME") ? "" : out ? chip("SITS OUT") : s.port === "off" ? chip("NO PAD") : "";
    h += `<div class="name">${esc(s.name)}${mine ? " (you)" : ""}</div><div class="sub">${statusChip(s.status)}${tags(s)}${t}${s.wants ? chip("ASKS FOR P" + s.wants, "acc") : ""}</div>`;
  } else h += `<div class="name off">${s.port === "off" ? "No pad (COM or OFF)" : "Open"}${out ? " (sits out)" : ""}</div>`;
  h += `</div><div class="btns">`;
  if (target) h += `<button class="pri"${attrs}>Here</button>`;
  else if (r.live && host && filled && !sel) h += `<button data-sel="${esc(s.id)}">Move</button>`;
  else if (r.can_ask && r.phase !== "idle" && !mine) {
    if (r.my_request === s.seat) h += btn("Withdraw ask", {op: "request", seat: null}, "no");
    else if (s.port !== "off" && !out) h += btn("Ask for P" + s.seat, {op: "request", seat: s.seat});
  }
  else if (r.phase === "idle" && !(sel && host)) {
    if (host && filled) h += `<button data-sel="${esc(s.id)}">Move</button>`;
    else if (host) h += "";
    else if (mine) h += btn("Watch", {op: "seat", player: me, seat: null}, "no");
    else if (!filled) h += confirmBtn("Take", "Take P" + s.seat + (out ? " (it sits out of " + (r.title || "this game") + ")" : "") + "?", {op: "seat", player: me, seat: s.seat}, "pri");
    else if (r.my_request === s.seat) h += btn("Withdraw ask", {op: "request", seat: null}, "no");
    else h += btn("Ask for P" + s.seat, {op: "request", seat: s.seat});
  }
  return h + `</div></div>`;
}

function renderSwitch(r) {
  if (r.switching) return `<div class="hint"><span>Every console is leaving <b>${esc(r.title)}</b> together...</span></div>`;
  const all = r.games.filter((g) => g.all && g.id !== r.game);
  let h = `<div class="row"><div class="main"><div class="sub">Switch everyone to</div></div></div><div class="games">`;
  h += all.length ? all.map((g) => confirmBtn(g.title, "Switch everyone in the room from " + r.title + " to " + g.title + "? Every console leaves " + r.title + " now.", {op: "switch", game: g.id})).join("")
    : `<div class="empty">No other game that everyone in the room has.</div>`;
  h += `</div><div class="bar">` + confirmBtn("Restart " + r.title, "Restart " + r.title + " for everyone? Every console goes back to its start.", {op: "restart"}, "no") + `</div>`;
  return h;
}

const DELAY_NAME = {adaptive: "Adaptive", fixed: "Fixed", breaks: "At breaks", edge: "Per player"};
const DELAY_HELP = {
  adaptive: "The delay goes up when the line slows down and comes back down after.",
  fixed: "Measured in the first minute of the game, then kept: on a slow line the game slows down instead.",
  breaks: "Like Adaptive, but it only changes in a pause: no pad changes for a second, or a loading wait.",
  edge: "Each player's own delay, from their own line, from the next game's start."};

function renderRoom(r) {
  const me = S.me.id, host = r.i_host, counting = r.phase === "idle" && r.secs != null;
  let h = `<section><h2>Your room</h2>` + askBar();
  h += `<div class="row"><div class="main"><div class="name">${esc(r.host.name)}'s room</div><div class="sub">`;
  h += chip(r.private ? "PRIVATE" : "PUBLIC") + (r.phase === "playing" ? chip("PLAYING", "ok") : r.playing || counting ? chip("STARTING", "acc") : "") + (host ? chip("YOU ARE THE HOST", "acc") : "");
  h += `</div></div></div>`;
  if (counting) {
    h += `<div class="hint"><span>Starting <b>${esc(r.title)}</b> in ${r.secs} s.</span></div>`;
    if (host) h += `<div class="bar">` + btn("Cancel the start", {op: "decide", what: "cancel"}, "no") + `</div>`;
  }
  if (r.phase === "loading" || r.phase === "waiting") {
    const n = r.not_loaded.length, secs = r.secs === null ? "" : ` (${r.secs} s)`;
    h += `<div class="hint"><span>Starting <b>${esc(r.title)}</b>${n ? `: waiting for ${n} to load: ${esc(r.not_loaded.join(", "))}` : ": everyone is in"}${secs}. ${backHint()}</span></div>`;
    if (host) h += `<div class="bar">` + (r.phase === "waiting" ? btn("Start without them", {op: "decide", what: "go"}, "go") + btn("Wait", {op: "decide", what: "wait"}) : "") + btn("Cancel the start", {op: "decide", what: "cancel"}, "no") + `</div>`;
  }
  if (r.phase === "playing") {
    const away = r.seats.filter((s) => s.id && /^Playing/.test(s.status || "")).map((s) => s.name).filter((n) => n !== S.me.name);
    const meIn = /^Playing/.test(S.me.status || "");
    h += `<div class="hint"><span>Playing <b>${esc(r.title)}</b>.${!meIn && away.length ? " Waiting for " + esc(away.join(", ")) + " to come back" + (r.secs != null ? ` (${r.secs} s)` : "") + "." : " " + backHint()}${r.live ? " Move a player to change ports now." : ""}</span></div>`;
    if (host) h += `<div class="bar">` + confirmBtn("End game - back to room", "End " + (r.title || "the game") + " for everyone and go back to the room?", {op: "end"}, "go") + `</div>`;
  }
  if (host && r.title && r.phase !== "idle") h += renderSwitch(r);
  h += `<div class="row"><div class="main"><div class="sub">Game</div><div class="name">${esc(r.title || "No game picked yet")}</div></div>`;
  if (host && !r.playing) h += `<div class="btns"><button data-ui="pick">${picking ? "Close" : "Pick a game"}</button></div>`;
  h += `</div>`;
  if (host && picking) {
    h += `<div class="games">` + (r.games.length ? r.games.map((g) => `<button data-act='${esc(JSON.stringify({op: "game", game: g.id}))}' class="${g.id === r.game ? "pri" : ""}">${esc(g.title)}<span class="sub">${g.all ? "Everyone in the room has it" : "Not on: " + esc(g.without.join(", "))}</span></button>`).join("") : `<div class="empty">${esc(r.no_games)}.</div>`) + `</div>`;
  }
  if (sel) {
    const who = [...r.seats, ...r.watching].find((x) => x.id === sel);
    const now = r.live ? " (it takes effect now, on every console)" : "";
    h += `<div class="hint"><span>Move <b>${esc(who ? who.name : "?")}</b>: tap a seat${r.watching.length ? " or a watcher to swap" : ""}${now}, or</span>` + btn("Watch", {op: "seat", player: sel, seat: null}) +
      (sel !== me && !r.live ? confirmBtn("Remove", "Remove " + (who ? who.name : "them") + " from the room?", {op: "kick", player: sel}, "no") : "") +
      `<button data-ui="cancel" class="no">Cancel</button></div>`;
  }
  const taken = r.seats.filter((s) => s.id).length;
  h += `<h2 style="margin-top:14px">Seats ${taken}/${r.seats.length}</h2>`;
  const expand = showOpen || (host && sel);
  let open = 0;
  for (const s of r.seats) {
    if (s.id || expand || (r.can_ask && r.phase !== "idle" && s.port === "now")) h += seatRow(r, s, host);
    else if (s.seat <= r.used) open++;
  }
  if (!expand && open) h += `<div class="bar"><button data-ui="open">+ ${open} open seat${open === 1 ? "" : "s"}</button></div>`;
  else if (showOpen) h += `<div class="bar"><button data-ui="open" class="no">Fewer rows</button></div>`;
  if (r.used < r.seats.length) h += `<div class="sub" style="margin-top:6px">P${r.used + 1}-P${r.seats.length} sit out in ${esc(r.title || "this game")}.</div>`;
  h += `<h2 style="margin-top:14px">Watching (${r.watching.length})</h2>`;
  if (!r.watching.length) h += `<div class="empty">Nobody. A player who watches sees the game but holds no seat.</div>`;
  const selSeat = sel ? r.seats.find((x) => x.id === sel) : null;
  for (const w of r.watching) {
    const mine = w.id === me;
    const swap = host && movable(r) && selSeat && (!r.live || r.in_game.includes(w.id));
    const body = swap ? {op: "seat", player: w.id, seat: selSeat.seat} : null;
    h += `<div class="row${sel === w.id ? " sel" : ""}${swap ? " target" : ""}"><div class="seat">&mdash;</div><div class="main"><div class="name">${esc(w.name)}${mine ? " (you)" : ""}</div><div class="sub">${statusChip(w.status)}${tags(w)}${w.wants ? chip("ASKS FOR P" + w.wants, "acc") : ""}</div></div><div class="btns">`;
    if (swap) h += btn("In for " + selSeat.name, body, "pri");
    else if (host && movable(r) && !sel) h += `<button data-sel="${esc(w.id)}">Move</button>`;
    h += `</div></div>`;
  }
  if (r.requests.length) {
    h += `<h2 style="margin-top:14px">Requests</h2>`;
    for (const q of r.requests) {
      h += `<div class="row"><div class="main"><div class="name">${esc(q.name)}</div><div class="sub">asks for P${q.seat}</div></div><div class="btns">`;
      if (host) h += btn("Give P" + q.seat, {op: "grant", player: q.id, yes: true}, "pri") + btn("Ignore", {op: "grant", player: q.id, yes: false}, "no");
      else if (q.me) h += btn("Withdraw", {op: "request", seat: null}, "no");
      h += `</div></div>`;
    }
  }
  if (r.invited.length) h += `<div class="sub" style="margin-top:8px">Invited: ${r.invited.map((x) => esc(x.name)).join(", ")}</div>`;
  if (r.delay_mode) {
    h += `<div class="row"><div class="main"><div class="sub">Input delay</div><div class="name">${DELAY_NAME[r.delay_mode]} ${r.delay_fix || ""}</div><div class="sub">${DELAY_HELP[r.delay_mode]}</div></div></div>`;
    if (host) h += `<div class="bar delays">` + ["adaptive", "fixed", "breaks", "edge"].map((m) => btn(DELAY_NAME[m], {op: "delay", mode: m}, (m === r.delay_mode ? "pri" : "") + (m === r.delay_default ? " dflt" : ""))).join("") + `</div>`;
  }
  if (host && !r.playing) {
    h += `<div class="bar">` + btn(r.private ? "Make it public" : "Make it private", {op: "private", private: !r.private}, "fit") + `<span class="sub">${r.private ? "Private: only players you invite can join." : "Public: anyone in the lobby can join."}</span></div>`;
    if (!counting) h += `<div class="bar">` + (r.title ? btn("Start " + r.title, {op: "start"}, "go") : `<button class="go" disabled>Start</button><span class="sub">Pick a game first.</span>`) + `</div>`;
  }
  h += `<div class="bar">` + (host && r.seats.concat(r.watching).filter((x) => x.id).length > 1 ?
    confirmBtn("Leave the room", "Leave your room? The next player becomes the host.", {op: "leave"}, "no") : btn("Leave the room", {op: "leave"}, "no")) + `</div></section>`;
  return h;
}

function renderHealth(x, live) {
  if (!x) return "";
  let h = `<section><h2>Connection</h2>`;
  if (x.kind === "relay") {
    h += `<div class="sub">${esc(x.title)} with ${esc(x.partner)}, through the relay (no input delay: the game paces itself).</div>`;
    h += `<details><summary>Details</summary><table><tr><th>Sent</th><th>Received</th><th>Lost payloads</th><th>Heard</th></tr><tr><td>${x.sent} B</td><td>${x.received} B</td><td>${x.lost}</td><td>${live.age == null ? "-" : live.age + " s ago"}</td></tr></table></details>`;
    return h + `</section>`;
  }
  h += `<div class="sub">${esc(x.title)}: ${x.seats} seats, input delay ${x.delay} frames, host ${esc(x.host)}${x.you_host ? " (you)" : ""}. You: ${x.you.seat ? "P" + x.you.seat : "watching"}.</div>`;
  const m = x.method;
  if (m) {
    const sw = m.switches && m.switches.length ? m.switches[m.switches.length - 1] : null;
    h += `<div class="sub" style="margin:6px 0">Method: <b>${esc(DELAY_NAME[m.mode] || m.mode)}${m.mode === "fixed" && m.n != null ? " " + m.n : ""}</b>, delay per seat ${(m.seat_delays || []).map((d) => d == null ? "-" : d).join(" / ")}${sw ? ", last switch " + esc(sw.when) + " at frame " + sw.frame : ""}.</div>`;
    const cur = (k, n) => m.mode === k && (n == null || m.n === n) ? "pri fit" : "fit";
    if (m.mode === "edge") h += `<div class="sub">Per player can't be switched while it plays: pick the room's Input delay for the next game.</div>`;
    else if (m.game_fixed != null) h += `<div class="sub">This game keeps its own delay.</div>`;
    else h += `<div class="bar">` + btn("Adaptive", {op: "method", mode: "adaptive"}, cur("adaptive")) + [6, 8, 10, 12, 14, 16, 20].map((n) => btn("Fixed " + n, {op: "method", mode: "fixed", n: n}, cur("fixed", n))).join("") + `</div>`;
  }
  if (x.checks) h += `<div class="sub" style="margin:6px 0">Game checks: ${esc(x.checks)}.</div>`;
  const rep = x.report;
  if (!rep) return h + `<div class="empty">No report from the host yet.</div></section>`;
  const tot = rep.rows.reduce((a, r) => a + (r.held || 0), 0) || 1;
  h += `<div class="sub" style="margin:6px 0">Frame ${rep.frame}, ${rep.fps == null ? "?" : rep.fps} frames/s. ${rep.waits_on ? "The host waits most on <b>" + esc(rep.waits_on) + "</b>." : ""} Report ${live.age == null ? "" : live.age + " s old"}.</div>`;
  h += `<details><summary>Details</summary><table><tr><th>Seat</th><th>Player</th><th>Waited on</th><th>Late</th></tr>`;
  for (const r of rep.rows) {
    const share = Math.round(100 * (r.held || 0) / tot);
    h += `<tr class="${r.gone ? "off" : ""}"><td>P${r.seat}</td><td>${r.name ? esc(r.name) + (r.gone ? " (gone)" : "") : "empty"}</td><td><div class="meter"><i style="width:${share}%"></i></div>${share}%</td><td>${r.late == null ? "?" : r.late + " ms"}</td></tr>`;
  }
  h += `</table><div class="sub" style="margin-top:6px">"Waited on": the share of frames the host held for that seat's pad last. "Late": how long after a frame's first pad that seat's pad came in, on the host's clock.</div></details>`;
  return h + `</section>`;
}

function ltRow(label, key, opts, cur) {
  return `<div class="bar"><span class="sub fit" style="flex:0 0 96px">${esc(label)}</span>` + opts.map((t, i) => {
    const v = Array.isArray(t) ? t[1] : i, name = Array.isArray(t) ? t[0] : t;
    return btn(name, {op: "lt_set", [key]: v}, (v === cur ? "pri " : "") + "fit");
  }).join("") + `</div>`;
}
const unk = (v, unit) => v == null ? "unknown" : (typeof v === "number" ? Math.round(v * 10) / 10 : v) + (unit || "");
function renderLinkTest(x) {
  if (!x) return "";
  const c = x.cfg, o = x.options, s = x.saturn, h = x.helper;
  let t = `<section><h2>Link test ${x.active ? "- on your Saturn now" : "- ended"}</h2>`;
  t += `<div class="sub">CONNECT <b>${esc(x.connect || "unknown")}</b> &middot; dial ${esc(x.dial || "unknown")} &middot; ${x.seconds} s &middot; ${esc(c.text)}</div>`;
  if (x.active) {
    t += `<div class="bar">` + btn(c.run ? "Stop traffic" : "Start traffic", {op: "lt_set", run: c.run ? 0 : 1}, c.run ? "no" : "pri") +
      btn("Sweep", {op: "lt_set", action: "sweep"}) + btn("Stop sweep", {op: "lt_set", action: "stop_sweep"}, "no") + `</div>`;
    t += ltRow("Size (B)", "size", o.sizes.map((v) => [String(v), v]), c.size);
    t += ltRow("Rate", "rate", o.rates, c.rate) + ltRow("Direction", "dir", o.dirs, c.dir) + ltRow("Mode", "mode", o.modes, c.mode);
    t += `<div class="bar"><span class="sub fit" style="flex:0 0 96px">Players</span>` + (x.players.length ? x.players.map((p) =>
      btn(p.name + (p.kind ? " (" + p.kind + ")" : "") + (p.linked ? "" : " lost"), {op: "lt_set", toggle: p.id}, (p.selected ? "pri " : "") + "fit")).join("") : `<span class="sub">Nobody linked.</span>`) + `</div>`;
    t += `<details><summary>Modem (applied by redialling)</summary>` + ltRow("Error corr.", "ec", o.ec, c.ec) + ltRow("Compression", "comp", o.comp, c.comp) +
      ltRow("Modulation", "mod", o.mod, c.mod) + ltRow("Report", "rep", o.rep, c.rep) + `<div class="bar">` + btn("Redial now", {op: "lt_set", action: "redial"}, "fit") +
      btn("Redial with the defaults", {op: "lt_set", action: "redial_defaults"}, "fit") + `</div></details>`;
  }
  const f = s ? s.ms_per_field : 16.7;
  const ms = (v) => v == null ? "" : " (" + Math.round(v * f) + " ms)";
  t += `<table><tr><th></th><th>Saturn</th><th>Helper</th></tr>`;
  if (s) {
    t += `<tr><td>Round trip</td><td>min ${unk(s.rtt_min)} / med ${unk(s.rtt_med)}${ms(s.rtt_med)} / p90 ${unk(s.rtt_p90)} fields, n ${s.rtt_n}</td><td>${h ? `min ${unk(h.rtt_min)} / med ${unk(h.rtt_med)} / p90 ${unk(h.rtt_p90)} ms, n ${h.rtt_n}` : "unknown"}</td></tr>`;
    t += `<tr><td>Up</td><td>${s.up_Bps} B/s, ${s.up_pps}/s</td><td>${h ? unk(h.up_Bps) + " B/s" : "unknown"}</td></tr>`;
    t += `<tr><td>Down</td><td>${s.down_Bps} B/s, ${s.down_pps}/s</td><td>${h ? unk(h.down_Bps) + " B/s" : "unknown"}</td></tr>`;
    t += `<tr><td>Loss</td><td>bad ${s.bad}, lost ${s.gaps}, resent ${s.resends}, not sent ${s.skipped}</td><td>${h ? `bad ${h.bad}, lost ${h.gaps}, resent ${h.resends}, not sent (line full) ${h.dropped}` : ""}</td></tr>`;
    t += `<tr><td>UART</td><td>overruns ${s.overruns}, framing ${s.framing}, CTS low ${unk(s.cts_low)} fields</td><td>Saturn fields/s ${unk(h && h.saturn_fps)}</td></tr>`;
    t += `<tr><td>Lockstep</td><td>${s.steps_per_s == null ? "free running" : s.steps_per_s + " steps/s, stalled " + s.stall_fields + " fields"}</td><td></td></tr>`;
    t += `<tr><td>Test's cost</td><td>UART unserviced up to ${unk(s.svc_gap_max_us, " us")}, drawing ${unk(s.draw_us_per_s, " us/s")}, control ${s.ctl_up_Bps}/${s.ctl_down_Bps} B/s</td><td>${h ? "control " + unk(h.ctl_up_Bps) + "/" + unk(h.ctl_down_Bps) + " B/s" : ""}</td></tr>`;
    t += `</table>`;
    if (s.peers.length) {
      t += `<table><tr><th>Player</th><th>Kind</th><th>Round trip</th><th>Offset (med/min)</th><th>Drift</th><th>Lost</th></tr>`;
      for (const r of s.peers) t += `<tr><td>${esc(r.name || "#" + r.idx)}</td><td>${["no packets yet", "Saturn", "helper echo"][r.kind] || "?"}</td><td>${r.rtt == null ? "unknown" : r.rtt + " fields" + ms(r.rtt)}</td><td>${unk(r.off_med)} / ${unk(r.off_min)}</td><td>${r.drift == null ? "unknown" : r.drift + " fields/min"}</td><td>${r.gaps}</td></tr>`;
      t += `</table>`;
    }
    t += `<div class="sub" style="margin-top:6px">Saturn: counted on the Saturn in video fields (${f} ms), report ${s.age} s old. Helper: its own clock; its round trip is echo sent to the Saturn's next packet, less the fields the Saturn held it. Log: ${esc(x.log || "none")}</div>`;
  } else t += `<tr><td colspan="3" class="empty">No report from the Saturn yet.</td></tr></table>`;
  if (x.sweep.length) {
    t += `<h2 style="margin-top:14px">Sweep</h2><table><tr><th>Step</th><th>Size</th><th>Players</th><th>Round trip med/p90</th><th>Up/Down B/s</th><th>Lost</th><th>Result</th></tr>`;
    for (const r of x.sweep) t += `<tr class="${r.verdict === "ok" ? "" : "off"}"><td>${esc(r.phase)}</td><td>${r.size}</td><td>${r.players}</td><td>${unk(r.rtt_med)} / ${unk(r.rtt_p90)}</td><td>${r.up_Bps}/${r.down_Bps}</td><td>${r.gaps}${r.skipped ? " +" + r.skipped + " unsent" : ""}</td><td>${esc(r.verdict)}</td></tr>`;
    t += `</table>`;
  }
  return t + `</section>`;
}

function outOfDate(st) { return (st.out_of_date || []).map((t) => `<div class="news prompt">${esc(t)}</div>`).join(""); }
function renderAdvanced(x) {
  const row = [["Automatic", "auto"], ["Internet only", "internet"], ["Home network only", "home"]];
  return `<section><details ontoggle="advanced=this.open"${advanced ? " open" : ""}><summary>Advanced</summary><div class="sub">Saturns in this house link over${x.forced ? " (set by --lan-addr)" : ""}</div>` +
    (x.forced ? "" : `<div class="bar">` + row.map(([t, v]) => btn(t, {op: "house", value: v}, (v === x.mode ? "pri " : "") + "fit")).join("") + `</div>`) + `</details></section>`;
}
function render(live) {
  const st = S;
  renderNotes(st);
  $("me").innerHTML = `<b>${esc(st.me.name || "PLAYER")}</b><br>${statusChip(st.me.status)}`;
  $("where").textContent = st.where || "";
  let h = "";
  if (st.prompt) h += `<div class="news prompt">${esc(st.prompt)}</div>`;
  if (st.news) h += `<div class="news">${esc(st.news)}</div>`;
  h += outOfDate(st);
  if (st.todo) h += `<div class="news prompt">${esc(st.todo)}</div>`;
  if (st.note) h += `<section style="border-color:var(--warn)">${esc(st.note)}</section>`;
  const inv = st.rooms.filter((r) => r.invited);
  for (const r of inv) {
    h += `<section style="border-color:var(--acc)"><div class="name">${esc(r.host.name)} invites you${r.title ? " to " + esc(r.title) : ""}</div>${st.room ? `<div class="sub">You'll leave ${esc(st.room.host.name)}'s room.</div>` : ""}<div class="bar">${btn("Accept", {op: "answer", room: r.id, yes: true}, "pri")}${btn("Decline", {op: "answer", room: r.id, yes: false}, "no")}</div></section>`;
  }
  h += renderLinkTest(st.linktest);
  if (st.room) h += renderRoom(st.room);
  h += renderHealth(st.health, live);
  if (st.lobby === 4) {
    $("app").innerHTML = h + `<section><div class="empty">You are offline. Choose Go online on your Saturn to see the players and rooms.</div></section>`;
    return;
  }
  h += `<section><h2>Rooms (${st.rooms.length})</h2>`;
  if (!st.rooms.length) h += `<div class="empty">No other rooms.</div>`;
  for (const r of st.rooms) {
    h += `<div class="row"><div class="main"><div class="name">${esc(r.host.name)}'s room</div><div class="sub">${esc(r.title || "no game yet")} &middot; ${r.taken}/${r.seats} seats ${r.private ? chip("PRIVATE") : ""}${r.playing ? chip("PLAYING", "ok") : ""}</div><div class="sub">${esc(r.who.join(", "))}</div></div><div class="btns">`;
    if (r.can_join) h += btn("Join", {op: "join", room: r.id}, "pri") + btn("Watch", {op: "join", room: r.id, watch: true});
    h += `</div></div>`;
  }
  if (!st.room) h += `<div class="bar">${btn("Create a room", {op: "create"}, "pri fit")}${btn("Private room", {op: "create", private: true}, "fit")}</div><div class="sub" style="margin-top:6px">A private room: only players you invite can join.</div>`;
  const others = st.players.length - 1;
  h += `</section><section><h2>Players here: ${others ? "you + " + others : "just you"}</h2>`;
  for (const p of st.players) {
    h += `<div class="row"><div class="main"><div class="name">${esc(p.name)}${p.me ? " (you)" : ""}</div><div class="sub">${statusChip(p.status)}${p.invited ? chip("INVITED", "acc") : ""}</div></div><div class="btns">${p.invite ? btn("Invite", {op: "invite", player: p.id}) : ""}</div></div>`;
  }
  h += `</section>` + renderAdvanced(st.house);
  $("app").innerHTML = h;
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act],[data-sel],[data-ui],[data-ask]");
  if (!b || (b.disabled)) return;
  if (b.dataset.ask) { ask = JSON.parse(b.dataset.ask); render(lastLive); window.scrollTo({top: 0}); return; }
  if (b.dataset.act) { act(JSON.parse(b.dataset.act)); return; }
  if (b.dataset.ui === "noask") { ask = null; render(lastLive); return; }
  if (b.dataset.ui === "open") { showOpen = !showOpen; render(lastLive); return; }
  if (b.dataset.sel) { sel = b.dataset.sel; picking = false; render(lastLive); return; }
  if (b.dataset.ui === "cancel") { sel = null; render(lastLive); }
  if (b.dataset.ui === "pick") { picking = !picking; render(lastLive); }
});

function renderNotes(st) {
  const n = st.notes || [];
  $("notelist").innerHTML = n.length ? n.slice().reverse().map((x) => `<div><b>${esc(x.me ? "You" : x.from)}</b>${x.room ? "" : " (lobby)"}: ${esc(x.text)}</div>`).join("") : `<div class="empty">No notes yet.</div>`;
}
$("noteform").addEventListener("submit", async (e) => {
  e.preventDefault();
  const t = $("notetext"), text = t.value.trim();
  if (!text) return;
  try {
    const r = await fetch("/api/do", {method: "POST", headers: {"Content-Type": "application/json", "X-Switchboard": "1"}, body: JSON.stringify({op: "note", text: text})});
    const j = await r.json();
    if (j.ok) t.value = ""; else toast(j.error || "Refused.");
  } catch (err) { toast("Your helper did not answer."); }
  poll(true);
});

let lastLive = {}, polling = 0, ctl = null;
async function poll(now) {
  const mine = ++polling;
  if (ctl) ctl.abort();
  ctl = new AbortController();
  try {
    const r = await fetch("/api/state" + (now || !V ? "" : "?v=" + V), {cache: "no-store", signal: ctl.signal});
    if (mine !== polling) return;
    if (r.ok) {
      const j = await r.json();
      if (mine !== polling) return;
      V = j.v; S = j.state; lastLive = j.live;
      if (sel && S.room && ![...S.room.seats, ...S.room.watching].some((x) => x.id === sel)) sel = null;
      render(j.live);
    }
  } catch (e) {
    if (mine !== polling) return;
    $("app").innerHTML = `<section><div class="empty">Your helper is not answering. Trying again...</div></section>`;
    await new Promise((res) => setTimeout(res, 3000));
  }
  if (mine === polling) setTimeout(poll, 50);
}
poll(true);
</script></body></html>
"""


THEME_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
THEME_VAR_RE = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
THEME_VALUE_RE = re.compile(r"^[^<>{};\\\"]{1,200}$")  # one CSS value: it cannot leave its declaration or the <style>
THEME_TEXT_MAX = 40


def theme_name(title):
    """The theme a program's title names: AETHER -> aether, SATIATOR MENU -> satiator-menu; None when it names none."""
    name = re.sub(r"[^a-z0-9_-]+", "-", title.strip().lower()).strip("-")
    return name if THEME_NAME_RE.match(name) else None


def load_theme(name, folder=THEMES_DIR):
    """(theme, None) from folder/NAME.json, or (None, why). A theme is only a look: {"title": the tab's title,
    "header": [the header's line, an optional small second line], "color": the browser's theme-color, "vars": {a CSS
    variable of the page, without its --: one value}}; every key is optional. Nothing in it can stop the helper."""
    if not isinstance(name, str) or not THEME_NAME_RE.match(name):
        return None, "not a theme name"
    try:
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        return None, "no %s.json in %s" % (name, folder)
    except (OSError, ValueError) as e:
        return None, "unreadable: %s" % e
    if not isinstance(raw, dict):
        return None, "not a JSON object"
    title, header, color, cvars = raw.get("title"), raw.get("header", []), raw.get("color"), raw.get("vars", {})
    if isinstance(header, str):
        header = [header]
    if not (isinstance(header, list) and len(header) <= 2 and
            all(isinstance(x, str) and 0 < len(x) <= THEME_TEXT_MAX for x in header)):
        return None, "header: one or two short lines"
    if title is not None and not (isinstance(title, str) and 0 < len(title) <= THEME_TEXT_MAX):
        return None, "title: one short line"
    if color is not None and not (isinstance(color, str) and THEME_VALUE_RE.match(color)):
        return None, "color: one CSS colour"
    if not isinstance(cvars, dict):
        return None, "vars: an object"
    for k, v in cvars.items():
        if not (THEME_VAR_RE.match(k) and isinstance(v, str) and THEME_VALUE_RE.match(v)):
            return None, "vars: %r is not a variable name with one CSS value" % (k,)
    return {"title": title, "header": header, "color": color, "vars": dict(cvars)}, None


def _html_text(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def companion_html(theme=None):
    """The page in a theme's look (load_theme), or switchboard's own (None)."""
    theme = theme or {}
    head, header = "", theme.get("header") or ["SATURN ONLINE"]
    if theme.get("color"):
        head += '\n<meta name="theme-color" content="%s">' % _html_text(theme["color"])
    if theme.get("vars"):
        head += "\n<style>:root{%s}</style>" % ";".join("--%s:%s" % kv for kv in sorted(theme["vars"].items()))
    h1 = _html_text(header[0]) + ("<small>%s</small>" % _html_text(header[1]) if len(header) > 1 else "")
    fill = {"TITLE": _html_text(theme.get("title") or "Saturn Online"), "THEME": head, "HEADER": h1}
    return re.sub(r"@@(TITLE|THEME|HEADER)@@", lambda m: fill[m.group(1)], COMPANION_PAGE)    # one pass: text stays text


COMPANION_HTML = companion_html()


LTC_PAD = 0x13              # PAD's body in the link test stream: an LT_CTRL (linktest/lt.h)
PAD_BITS = collections.OrderedDict((("B", 0x0001), ("C", 0x0002), ("A", 0x0004), ("START", 0x0008), ("UP", 0x0010),
                                    ("DOWN", 0x0020), ("LEFT", 0x0040), ("RIGHT", 0x0080), ("L", 0x0800), ("Z", 0x1000),
                                    ("Y", 0x2000), ("X", 0x4000), ("R", 0x8000)))     # smpcpad.h PAD_*: 1 = held
PAD_ABCS = 0x000F
PAD_FIELDS = 6              # a pad command's hold when it names none
PAD_COMBO_FIELDS = 20       # menu: A+B+C+Start held past the discs' PAD_COMBO_FRAMES (8)
CTL_SOCK = "sbhelper_ctl.sock"
CTL_WAIT_S = 15.0           # a pad or load not delivered by then is answered as failed
CTL_GAP_S = 0.1             # after a pad's hold (counted at 50 fields/s) before the next pad goes
CTL_DISCS = {"SBLINK": LT_MATCH}    # disc names whose title is not their name
CTL_LINE_MAX = 4096         # a ctl command line: a note's text and its UTF-8


def pad_body(seq, pad, fields):
    return struct.pack(">BHB", seq & 0xFF, pad & 0xFFFF, max(0, min(255, fields)))


def parse_pad(text):
    """'A+B+C+START' (or a number) -> the pad word; ValueError for an unknown button."""
    text = text.strip().upper()
    if re.fullmatch(r"0X[0-9A-F]{1,4}", text):
        return int(text, 16)
    pad = 0
    for name in re.split(r"[+,]", text):
        if name not in PAD_BITS:
            raise ValueError("unknown button %r (buttons: %s)" % (name, " ".join(PAD_BITS)))
        pad |= PAD_BITS[name]
    return pad


def pad_names(pad):
    return "+".join(n for n, b in PAD_BITS.items() if pad & b) or "none"


def ctl_path(state_file):
    return os.path.join(os.path.dirname(os.path.abspath(state_file)), CTL_SOCK)


class DebugRemote:
    """--debug-remote: `sbhelper.py ctl CMD` on a unix socket beside the state file (mode 0600). Pads go to a program
    whose HELLO said CAP_DEBUG: a T_PAD frame just before the reply to its next request, or an LT_CTRL in the link test
    stream; a load to a menu replaces the STATE answering its next POLL with a LOAD."""

    def __init__(self, server, path):
        self.srv, self.h = server, server.helper  # type: Server, Helper
        self.clock, self.path = server.clock, path
        self.seq = 0
        self.jobs = collections.deque()     # {"kind": "pad"/"load", "sock", "t", ...}, oldest first
        self.ready_t = 0.0                  # the next pad goes no earlier: the last one's hold, then CTL_GAP_S
        self.hello_t, self.hello_caps = None, 0
        self.clients = {}
        self.menu_up = self.lab_loaded = False  # lab: our menu has polled since its HELLO; SBLINK was sent it
        self.lab_loops, self.lab_loop_n, self.lab_looping = 0, 0, False    # --lab-loop: sessions still to run
        self.lab_attach = None                  # lab_mode.attach, for the next session's Lab
        if os.path.exists(path):
            probe = socket.socket(socket.AF_UNIX)
            try:
                probe.connect(path)
                raise OSError(errno.EADDRINUSE, "another helper answers on %s" % path)
            except (ConnectionRefusedError, FileNotFoundError):
                os.unlink(path)
            finally:
                probe.close()
        self.lsock = socket.socket(socket.AF_UNIX)
        self.lsock.bind(path)
        os.chmod(path, 0o600)
        self.lsock.listen(4)
        self.lsock.setblocking(False)
        server.sel.register(self.lsock, selectors.EVENT_READ, ("ctl", None))
        server.saturn.before_reply = self.wrap
        log.info("debug-remote: on; ctl socket %s", path)

    def close(self):
        for job in list(self.jobs):
            self._answer(job["sock"], "error: the helper is stopping")
        self.jobs.clear()
        for sock in list(self.clients):
            self._drop(sock)
        self.srv.sel.unregister(self.lsock)
        self.lsock.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass

    def _drop(self, sock):
        self.clients.pop(sock, None)
        try:
            self.srv.sel.unregister(sock)
        except (KeyError, ValueError):
            pass
        sock.close()

    def _answer(self, sock, text):
        if sock is None:
            return
        try:
            sock.setblocking(True)
            sock.settimeout(1.0)
            sock.sendall((text.rstrip("\n") + "\n").encode())
        except OSError:
            pass
        self._drop(sock)

    def on_event(self, key):
        if key.fileobj is self.lsock:
            try:
                sock, _ = self.lsock.accept()
            except OSError:
                return
            sock.setblocking(False)
            self.clients[sock] = bytearray()
            self.srv.sel.register(sock, selectors.EVENT_READ, ("ctl", sock))
            return
        sock = key.fileobj
        buf = self.clients.get(sock)
        if buf is None:
            return
        try:
            data = sock.recv(1024)
        except OSError:
            data = b""
        if not data or len(buf) + len(data) > CTL_LINE_MAX:
            self._drop(sock)
            return
        buf += data
        if b"\n" not in buf:
            return
        line = bytes(buf).split(b"\n", 1)[0].decode("utf-8", "replace")
        self.srv.sel.unregister(sock)
        del self.clients[sock]
        words = line.split()
        if words and words[0].lower() == "note":
            out = self.note(line.split(None, 1)[1] if len(words) > 1 else "")
        else:
            out = self.command(words, sock)
        if out is not None:
            log.info("ctl %s: %s", line.strip(), out.splitlines()[0])
            self._answer(sock, out)
        else:
            log.info("ctl %s: queued", line.strip())

    # -- commands --

    def _mode(self):
        c = self.srv.saturn.conn
        return c["mode"] if c else None

    def where(self):
        c, h = self.srv.saturn.conn, self.h
        if not c:
            return "no call"
        if c["mode"] in ("relay", "lockstep"):
            return "game %08X %s (%s)" % (h.game, h.title, c["mode"])
        if not c["call"].get("hello"):
            return "call up, no HELLO yet"
        if c["mode"] == "linktest":
            return "disc %08X %s (link test stream)" % (h.game, h.title)
        if c["call"].get("loading"):
            return "loading a disc (LOADING sent)"
        return "menu %s" % h.title if not h.game else "disc %08X %s" % (h.game, h.title)

    def status(self):
        c, h, now = self.srv.saturn.conn, self.h, self.clock()
        caps = h.saturn_caps if c and c["call"].get("hello") else 0
        lines = ["ok status",
                 "call: %s" % ("none" if not c else "%d up, %s mode" % (c["n"], c["mode"])),
                 "where: %s" % self.where(),
                 "last_hello: %s" % ("never" if self.hello_t is None else "%.1f s ago, caps %08X" %
                                     (now - self.hello_t, self.hello_caps)),
                 "remote_pad: %s" % ("yes" if caps & CAP_DEBUG else "no"),
                 "loads_discs: %s" % ("menu" if caps & CAP_LOADS_DISCS else "mister" if self._mister() else "no"),
                 "queued: %d" % len(self.jobs)]
        lines += ["game: %08X %s" % g for g in self.h.our_games.mine()[0]]
        return "\n".join(lines)

    def _lockstep(self):
        return self.h.links.ls if self.h.links is not None else None

    def _mister(self):
        return bool(self.h.launcher and self.h.launcher.available() and self.h.our_games.from_saturn is None)

    def resolve(self, name):
        """(game id, title) for a disc named by id, title or CTL_DISCS name, among the games our Saturn can load."""
        games = self.h.our_games.mine()[0]
        key = re.sub(r"[^0-9A-Z]", "", name.upper())
        want = CTL_DISCS.get(key)
        if want is None and re.fullmatch(r"[0-9A-F]{8}", key):
            want = int(key, 16)
        for gid, title in games:
            if gid == want or (want is None and re.sub(r"[^0-9A-Z]", "", title.upper()) == key):
                return gid, title
        if want is not None:
            return want, ""
        return None, None

    def note(self, text):
        notes = self.h.agent_notes
        if notes is None and self.h.links:
            return "error: agent notes are off: start this helper with --agent-notes (or SBHELPER_AGENT_NOTES=1)"
        if notes is None:
            return "error: this helper has no links: nobody to send a note to"
        ok, what = notes.send(text)
        return ("ok %s (resent until acked)" if ok else "error: %s") % what

    def command(self, words, sock=None):
        """The answer's text, or None: queued, answered when delivered (or not within CTL_WAIT_S)."""
        if not words:
            return "error: no command (status, active on|off, pad BUTTONS [FIELDS], load DISC, menu, note TEXT)"
        cmd, args, mode, h = words[0].lower(), words[1:], self._mode(), self.h
        if cmd == "status":
            return self.status()
        if cmd == "edge":
            ls = self._lockstep()
            if ls is None or ls.edge is None or ls.sid is None:
                return "error: no --sync edge game on this helper"
            return "ok edge %08X\n%s" % (ls.sid, ls.per_player.text(self.clock() if hasattr(self, "clock") else
                                                                time.monotonic()).replace("; ", "\n"))
        if cmd == "active":
            if args not in (["on"], ["off"]) or h.links is None:
                return "error: active on|off, on a helper with links"
            h.links.active_player = args == ["on"]
            return "ok active player %s: for the games this helper hosts, a running one too" % args[0]
        if cmd not in ("pad", "load", "menu"):
            return "error: unknown command %r (status, active on|off, pad BUTTONS [FIELDS], load DISC, menu, note TEXT)" % cmd
        if mode is None:
            return "error: no call: the Saturn is not on this helper's line"
        if mode == "relay" or mode == "lockstep" and cmd == "load":
            return "error: the Saturn is in a game (%s mode): the remote pad reaches switchboard discs only" % mode
        if mode == "lockstep":
            ls = self._lockstep()
            if ls is None:
                return "error: the Saturn is in a game (lockstep mode) with no session"
            if cmd == "menu":
                return ls.remote_pad.hold(PAD_ABCS, PAD_COMBO_FIELDS, "menu: A+B+C+START %d" % PAD_COMBO_FIELDS)
            if not args or len(args) > 2:
                return "error: pad BUTTONS [FIELDS], e.g. pad A, pad START 8, pad A+B+C+START 20"
            try:
                pad = parse_pad(args[0])
                fields = int(args[1]) if len(args) > 1 else PAD_FIELDS
            except ValueError as e:
                return "error: %s" % e
            if not 0 <= fields <= 255:
                return "error: fields is 0-255"
            return ls.remote_pad.hold(pad, fields, "pad %s %d" % (pad_names(pad), fields))
        caps = h.saturn_caps if self.srv.saturn.conn["call"].get("hello") else 0
        job = {"sock": sock, "t": self.clock()}
        if cmd == "pad":
            if not args or len(args) > 2:
                return "error: pad BUTTONS [FIELDS], e.g. pad A, pad START 8, pad A+B+C+START 20"
            try:
                pad = parse_pad(args[0])
                fields = int(args[1]) if len(args) > 1 else PAD_FIELDS
            except ValueError as e:
                return "error: %s" % e
            if not 0 <= fields <= 255:
                return "error: fields is 0-255"
            if not caps & CAP_DEBUG:
                return "error: %s does not take the remote pad (no CAP_DEBUG in its HELLO)" % self.where()
            job.update(kind="pad", pad=pad, fields=fields, what="pad %s %d" % (pad_names(pad), fields))
        elif cmd == "menu":
            if mode == "control" and not h.game and caps & CAP_LOADS_DISCS:
                return "ok already at the menu (%s)" % self.where()
            if caps & CAP_DEBUG:
                job.update(kind="pad", pad=PAD_ABCS, fields=PAD_COMBO_FIELDS, what="menu: A+B+C+START %d" %
                           PAD_COMBO_FIELDS)
            elif mode == "control" and caps & CAP_MENU_RETURN:
                job.update(kind="load", game=LOBBY_PICK, why=LOAD_RETURN, title="", what="menu: LOAD of the menu")
            else:
                return "error: %s takes neither the remote pad nor a LOAD back to its menu" % self.where()
        else:
            if len(args) != 1:
                return "error: load DISC (a title, an 8-digit match id, or SBLINK)"
            if mode != "control" or not self.srv.saturn.conn["call"].get("hello"):
                return "error: %s: load needs the menu on a control call" % self.where()
            game, title = self.resolve(args[0])
            if game is None:
                return "error: no game %r among the %d our Saturn can load" % (args[0], len(h.our_games.mine()[0]))
            if caps & CAP_LOADS_DISCS:
                job.update(kind="load", game=game, why=LOAD_OWN, title=title, what="load %08X %s" % (game, title))
            elif self._mister():
                g = h.shelf.find(game)
                if not (g and h.launch.load_here(g, game, "ctl load")):
                    return "error: cannot load %08X here" % game
                return "ok load %08X %s: load_core in %.0f s" % (game, title, LAUNCH_DELAY_S)
            else:
                return "error: %s does not load discs: send menu first" % self.where()
        self.jobs.append(job)
        self.pump()
        return None

    # -- delivery --

    def _done(self, job, how):
        self.jobs.remove(job)
        if job["kind"] == "pad":
            self.ready_t = self.clock() + job["fields"] / 50.0 + CTL_GAP_S
        text = "ok %s%s, %s %.1f s after the command" % (job["what"], " (seq %d)" % job["seq"] if "seq" in job else "",
                                                         how, self.clock() - job["t"])
        log.info("ctl %s", text[3:])
        self._answer(job["sock"], text)

    def _next_pad(self):
        self.seq = self.seq % 255 + 1
        return self.seq

    def wrap(self, c, ftype, seq, reply):
        """Control mode: the reply to one request, with a queued pad before it or a queued LOAD instead of STATE."""
        if ftype == T_HELLO:
            self.hello_t, self.hello_caps = self.clock(), c["call"].get("caps", 0)
            self.menu_up = self.lab_loaded = False
            return reply
        if ftype == T_POLL and not self.h.game and self.h.saturn_caps & CAP_LOADS_DISCS:
            self.menu_up = True
        if not reply or not self.jobs or ftype == T_BYE:
            return reply
        job = self.jobs[0]
        if job["kind"] == "load":
            if ftype == T_POLL and Decoder().feed(reply)[0][0] == T_STATE:
                body = struct.pack(">IB", job["game"], job["why"]) + _pack_str(job["title"], TITLE_MAX) + \
                    _pack_str("", 12)
                self._done(job, "LOAD sent with the reply to POLL")
                return encode(T_LOAD, seq, body)
            return reply
        if self.h.saturn_caps & CAP_DEBUG and self.clock() >= self.ready_t:
            if "seq" not in job:
                job["seq"] = self._next_pad()
            frame = encode(T_PAD, 0, pad_body(job["seq"], job["pad"], job["fields"]))
            self._done(job, "sent before the reply to %02X" % ftype)
            return frame + reply
        return reply

    def pump(self):
        """The link test stream takes a pad at any time; jobs left too long are answered as failed."""
        now = self.clock()
        while self.jobs and now - self.jobs[0]["t"] >= CTL_WAIT_S:
            job = self.jobs.popleft()
            self._answer(job["sock"], "error: %s not delivered in %.0f s: no request from %s" %
                         (job["what"], CTL_WAIT_S, self.where()))
        if getattr(self.h, "lab", None) is not None:  # lab mode hook (helper/lab_mode.py)
            self._lab(self.h.lab)
        if not self.jobs or self._mode() != "linktest" or now < self.ready_t:
            return
        job = self.jobs[0]
        if job["kind"] == "pad" and self.h.lt.active:
            if "seq" not in job:
                job["seq"] = self._next_pad()
            if self.h.lt._ctl_out(LTC_PAD, pad_body(job["seq"], job["pad"], job["fields"])):
                self._done(job, "sent in the link test stream")
            else:
                self.ready_t = now + CTL_GAP_S      # the stream holds what it is sent (a lab window): look again

    def _lab(self, lab):
        """--lab with --debug-remote: our menu, back online with the session not over and no game step loading its
        own disc (S6/S7's FRONT and GAME), is sent SBLINK; with --lab-loop, a session's END goes back to the menu and
        the next session begins when SBLINK is back."""
        s = lab.session
        mode = self._mode()
        if self.lab_looping:
            if mode != "linktest":
                self.lab_looping = False
                self._next_lab(lab, "when SBLINK is back")
            return
        over = s is not None and (s.ended or s.stopped)
        if over and s.ended and not s.stopped and self.lab_loops and self.lab_attach and mode == "linktest" and \
                not self.jobs:
            caps = self.h.saturn_caps if self.srv.saturn.conn["call"].get("hello") else 0
            if not caps & CAP_DEBUG:
                # no remote pad, so no way back to the menu: the disc takes the next session's IDENT on this call,
                # which drops whatever of the last one's record is still in its RAM
                if hasattr(s, "sd_quiet") and not s.sd_quiet():
                    return
                new = self._next_lab(lab, "now, on this call (SBLINK has no remote pad)")
                body = getattr(lab, "ltgo_body", None)
                if new is not None and body is not None and self.h.lt.active:
                    new.on_lt_go(body)
                return
            self.lab_looping = True
            self.jobs.append(dict(kind="pad", pad=PAD_ABCS, fields=PAD_COMBO_FIELDS, sock=None, t=self.clock(),
                                  what="lab loop: SBLINK back to the menu (A+B+C+START %d)" % PAD_COMBO_FIELDS))
            return
        if over or self.jobs or not self.menu_up or self.lab_loaded or self.h.loads.next_load is not None or \
                getattr(lab.games, "phase", None) in ("front", "game"):
            return
        game, title = self.resolve("SBLINK")
        self.lab_loaded = True
        self.jobs.append(dict(kind="load", game=game, why=LOAD_OWN, title=title, sock=None, t=self.clock(),
                              what="lab: load %08X %s" % (game, title)))

    def _next_lab(self, lab, when):
        """--lab-loop: the next session's Lab on this helper (None: the loop stopped, the disk is too full)."""
        low = lab.low_disk() if hasattr(lab, "low_disk") else None
        if low:
            log.warning("debug-remote lab: --lab-loop stops: %s (%d sessions not run)", low, self.lab_loops)
            self.lab_loops = 0
            return None
        self.lab_loops, self.lab_loop_n = self.lab_loops - 1, self.lab_loop_n + 1
        old = lab.sid
        lab.opts.session, lab.opts.loop = None, self.lab_loop_n
        try:
            lab.log.close()
        except (OSError, AttributeError):
            pass
        new = self.lab_attach(lab.sb, self.h, lab.opts)
        log.info("debug-remote lab: session %s over; loop %d begins %s (%d more after it)",
                 "?" if old is None else "%07X" % old, self.lab_loop_n, when, self.lab_loops)
        return new

    def next_due(self):
        if not self.jobs:
            return None
        now = self.clock()
        due = self.jobs[0]["t"] + CTL_WAIT_S
        if self._mode() == "linktest":
            due = min(due, self.ready_t)
        return max(0.0, due - now)


def ctl_request(path, words, timeout=CTL_WAIT_S + 5):
    """One ctl command to a running helper: (exit code, its answer)."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    try:
        s.connect(path)
        s.sendall((" ".join(words) + "\n").encode())
        out = bytearray()
        while True:
            got = s.recv(4096)
            if not got:
                break
            out += got
    except (OSError, socket.timeout) as e:
        return 2, "error: no helper with --debug-remote answers on %s (%s)" % (path, e)
    finally:
        s.close()
    text = out.decode("utf-8", "replace").rstrip("\n")
    return (0 if text.startswith("ok") else 1), text


def ctl_main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(prog="sbhelper.py ctl", description="drive a helper started with --debug-remote: "
                                 "status | pad BUTTONS [FIELDS] | load DISC | menu | note TEXT")
    ap.add_argument("--sock", default=os.environ.get("SBHELPER_CTL"), help="its socket (default: %s beside the state "
                    "file)" % CTL_SOCK)
    ap.add_argument("--player-file", default=os.environ.get("SBHELPER_PLAYER_FILE") or
                    os.path.join(here, "netlink_player.txt"))
    ap.add_argument("--state-file", default=os.environ.get("SBHELPER_STATE_FILE"))
    ap.add_argument("words", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    state = a.state_file or os.path.join(os.path.dirname(os.path.abspath(a.player_file)), "sbhelper_state.json")
    words = [re.sub(r"[\r\n]+", " ", w) for w in a.words]     # one command is one line
    code, text = ctl_request(a.sock or ctl_path(state), words)
    print(text)
    return code


# ---- live status: our own player on the Aether page's "who is playing" board. Optional, and off every play path:
# the loop compares and hands over; one daemon thread names, connects and waits. Nothing in the helper reads an answer
LIVE_STATUS = True          # the one switch. False: no thread, no socket, no import, nothing sent
LIVE_URL = "https://aetheronline.duckdns.org/aether/report"     # the one address
LIVE_LOOK_S = 1.0           # the loop looks for a change this often (one compare per pass in between)
LIVE_MIN_S = 5.0            # reports are at least this far apart, whatever changes
LIVE_KEEP_S = 60.0          # ... and this far apart while nothing does (the page drops a player after 90 s)
LIVE_TIMEOUT_S = 4.0        # the connect, the send and each read
LIVE_STOP_S = 0.5           # a stopping helper waits this much longer for its "gone" to leave
LIVE_UNLISTED = "Unlisted game"     # a game that is not in ROOM_GAMES: neither its title nor its number is sent


def live_report(L):
    """What the page is told of our player, or None outside the lobby: where (lobby, room, playing, watching), the
    lobby name and, in a room, its number, seats, host, private and the game's title from our own table. Nothing
    else: no address, no helper id, no other player, nothing of the modem or line. There is no hiding: a helper that
    reports says its player's name."""
    if not L.lobby.joined:
        return None
    d, name = {"v": 1, "state": "lobby"}, L.local["name"]
    if NAME_RE.fullmatch(name) and name == name.strip():
        d["name"] = name
    r = L.rooms.room()
    if r is not None:
        g = _room_game(r.title, r.game)     # the seats the game plays (the page's "used"); past them is the wait line
        seats = min(max(game_seats(r.title, r.game)[0] if r.game else len(r.seats), 1), 16)
        at = r.seat_of(L.hid)
        d.update(state="room" if r.phase != PH_PLAYING else "playing" if at is not None and at < seats else "watching",
                 room="%08x" % r.rid, seats=seats, taken=sum(1 for x in r.seats[:seats] if x), host=r.host == L.hid,
                 private=bool(r.private))
        if r.game or r.title:
            d["title"] = g[0] if g else LIVE_UNLISTED
    return d


class LiveStatus:
    """One report when our player's state changes, one every LIVE_KEEP_S while it does not, "gone" at the end. The
    loop's side (tick, close) never connects, waits, reads an answer or takes a lock; a report that fails is dropped
    and the next one is the retry."""

    def __init__(self, url=None, clock=time.monotonic):
        self.url, self.clock = url or LIVE_URL, clock
        self.key = os.urandom(16).hex()             # this run's, for the page to tell two reports apart: never saved,
        self.box = collections.deque(maxlen=1)      # not our helper id. The box: the newest report replaces an unsent one
        self.wake = threading.Lock()                # only ever released by the loop and acquired by the thread
        self.wake.acquire()
        self.thread, self.stopping = None, False
        self.sent, self.sent_t, self.look_t = None, float("-inf"), 0.0
        self.ok, self.failing, self.calls = None, False, 0      # ok and calls: written by the thread, read by the loop

    def tick(self, L):
        now = self.clock()
        if now < self.look_t:
            return
        self.look_t = now + LIVE_LOOK_S
        if self.ok is False and not self.failing:   # the two lines a failing page costs the log, said here
            self.failing = True
            log.info("live status: the Aether page did not take our report; nothing is retried, play is not touched")
        elif self.ok and self.failing:
            self.failing = False
            log.info("live status: the Aether page takes our reports again")
        d = live_report(L)
        if now - self.sent_t < LIVE_MIN_S or (d == self.sent and (d is None or now - self.sent_t < LIVE_KEEP_S)):
            return
        self.sent, self.sent_t = d, now
        self._offer(d or {"v": 1, "state": "gone"})

    def warm(self):
        """main, when the helper starts and before it serves anything: the thread, which loads what a report needs
        (the imports, the certificate store). The helper joins the lobby by itself the moment its Saturn is there,
        and a game can begin in that same second, so the first report would be too late for it."""
        if self.thread is None:
            t = threading.Thread(target=self._run, name="live status", daemon=True)
            try:
                t.start()
                self.thread = t                     # only a started one: a stop joins it
            except RuntimeError:                    # no thread to be had: nothing is reported, and it is not asked
                self.thread, self.ok = False, False     # for again (a later start could fall in a game)

    def _offer(self, d):
        self.warm()                                 # (a reporter main did not make)
        if not self.thread:
            return
        self.box.append(dict(d, key=self.key))
        if self.wake.locked():
            self.wake.release()

    def close(self, wait=False):
        """A clean stop: "gone" if the page was told of us. Server.close calls it first (nothing waits), and again
        with wait when all else is closed: at most LIVE_STOP_S for the "gone" to leave."""
        if not self.thread:
            return
        if wait:
            return self.thread.join(LIVE_STOP_S)
        self.stopping = True
        if self.sent is not None:
            self.sent = None
            self._offer({"v": 1, "state": "gone"})
        elif self.wake.locked():
            self.wake.release()

    def _run(self):
        """The thread. Of the helper it reads the box and nothing else; it takes none of the helper's locks and
        writes no log line. One short connection a report (no kept-open socket to look after), certificate checked,
        no redirect followed, and of the answer only the status: 13 bytes."""
        try:                        # once, at the helper's start (warm), and never again:
            import http.client      # the imports and the certificate store are the costly part, and no failed
            import ssl              # report, refusal or new connection repeats them in a game. Here, not at the
            import urllib.parse     # top: a helper that reports nothing loads none of it
            u = urllib.parse.urlsplit(self.url)
            ctx = ssl.create_default_context() if u.scheme == "https" else None
        except Exception:           # no TLS or no certificate store here: every report is dropped
            u = None
        while not (self.stopping and not self.box):
            self.wake.acquire()
            try:
                d = self.box.pop()
            except IndexError:
                continue
            conn = None
            try:
                body = json.dumps(d, separators=(",", ":")).encode("ascii")
                if u.scheme == "https":             # (u None: dropped here)
                    conn = http.client.HTTPSConnection(u.hostname, u.port, timeout=LIVE_TIMEOUT_S, context=ctx)
                else:                               # the tests' loopback listener
                    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=LIVE_TIMEOUT_S)
                conn.request("POST", u.path, body, {"Content-Type": "application/json", "Connection": "close"})
                head = b""
                while len(head) < 13:               # "HTTP/1.1 204 "
                    got = conn.sock.recv(13 - len(head))
                    if not got:
                        break
                    head += got
                self.ok = head[:5] == b"HTTP/" and head[8:] in (b" 204 ", b" 204\r")
            except Exception:                       # no name, no route, refused, a bad certificate, a timeout: dropped
                self.ok = False
            finally:
                if conn is not None:
                    conn.close()
            self.calls += 1


class KeepBytes:
    """--debug-keep-line-bytes: our Saturn's bytes during one keep-line wait; a log line per KEEP_BYTES_WIN_S."""

    def __init__(self, t0, returning, now):
        self.t0, self.pre = t0, "return: " if returning else ""
        self.n, self.first, self.last = 0, now, now
        self.tail, self.a5 = b"", False         # an A5 A5 run seen
        self.shown = 0
        self.line = None                        # [when, its bytes, those shown]

    def add(self, data, now):
        self.n += len(data)
        self.last = now
        if not self.a5:
            self.a5 = b"\xA5\xA5" in self.tail + data
            self.tail = data[-1:]
        if self.due(now) == 0.0:
            self.flush()
        if self.line is None:
            self.line = [now, 0, bytearray()]
        line = self.line
        line[1] += len(data)
        take = data[:max(0, min(KEEP_BYTES_LINE - len(line[2]), KEEP_BYTES_MAX - self.shown))]
        line[2] += take
        self.shown += len(take)

    def due(self, now):
        """How long until its line is to be written, or None."""
        return max(0.0, self.line[0] + KEEP_BYTES_WIN_S - now) if self.line else None

    def flush(self):
        line, self.line = self.line, None
        if line and line[2]:
            more = line[1] - len(line[2])
            log.info("keep-line bytes: %s+%.2f s: %d bytes: %s%s", self.pre, line[0] - self.t0, line[1],
                     " ".join("%02X" % b for b in line[2]), " ... (+%d)" % more if more else "")
            if self.shown >= KEEP_BYTES_MAX:
                log.info("keep-line bytes: %s%d bytes shown: the rest of this wait is counted, not shown", self.pre,
                         self.shown)

    def end(self, how):
        self.flush()
        log.info("keep-line bytes: %swait over (%s): %d bytes, first +%.2f s, last +%.2f s, %s%s", self.pre, how,
                 self.n, self.first - self.t0, self.last - self.t0,
                 "an A5 A5 run seen" if self.a5 else "no A5 A5 run",
                 "; ... %d more bytes not shown" % (self.n - self.shown) if self.n > self.shown else "")


class SaturnCall:
    """The call of our own Saturn, one at a time: a new connection is the same Saturn and replaces the old one. Its bytes go
    where its mode says: to the Helper ("control": the menu's requests), or to the game or test it is in ("relay": a classic
    game, "lockstep", "linktest"). It keeps the call over a disc's loading, holds bytes back for a slow line and hangs up."""

    def __init__(self, helper, host, port, sel, clock):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.line, self.sel, self.clock = helper.line, sel, clock
        self.lsock = socket.socket()
        self.lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.lsock.bind((host, port))
        self.lsock.listen(4)
        self.lsock.setblocking(False)
        self.sel.register(self.lsock, selectors.EVENT_READ)
        self.addr = self.lsock.getsockname()
        self.conn = None  # type: dict
        self.lingering = {}             # socket -> when it closes anyway
        self.ncall = 0
        self.keep_line_bytes = False    # --debug-keep-line-bytes: log our Saturn's bytes during a keep-line wait
        self.before_reply = None        # --debug-remote: the test rig's presses go out with a reply
        self.line.drain = self._drain_saturn
        self.line.deliver = self._to_saturn
        self.line.hangup = self._hangup
        self.line.drop = self._drop_line
        if self.links and self.links.ls:
            self.links.ls.deliver = self._ls_to_saturn
        helper.lt.deliver = self._lt_to_saturn
        helper.lt.close_call = self._lt_close

    # -- for the Server's loop --

    def next_due(self):
        """Seconds until the call needs a look (chores), or None."""
        c, now, due = self.conn, self.clock(), []
        if c and c["hold"] is not None:
            due.append(c["hold_until"] - now)
        if c and c["mode"] == "control" and c["call"].get("loading"):
            due.append(self._keep_line_due(c) if self.line.keep_s else c["last_rx"] + LOADING_DROP_S - now)
        if c and c.get("keep_return") and "keep_t" in c:
            due.append(c["keep_t"] + self.line.keep_s - now)
        if self._after_game(c):
            due.append(self.quiet_from(c) + LS_QUIET_S - now)
        if self.lingering:
            due.append(min(self.lingering.values()) - now)
        due.append(self._relay_due(c))
        due.append(c["kb"].due(now) if self.keep_line_bytes and c and c.get("kb") else None)
        due = [max(0.0, t) for t in due if t is not None]
        return min(due) if due else None

    def in_game(self, sock):
        """sock is our Saturn's, and its bytes are a lockstep game's."""
        return bool(self.conn and sock is self.conn["sock"] and self.conn["mode"] == "lockstep")

    def on_event(self, key):
        """An event of the loop's; whether it was one of our sockets."""
        if key.data and key.data[0] == "linger":
            self._linger_read(key.fileobj)
        elif key.fileobj is self.lsock:
            self._accept()
        elif self.conn and key.fileobj is self.conn["sock"]:
            self._read()
        else:
            return False
        return True

    def present(self):
        c = self.conn
        return bool(c and c["call"].get("hello") and (c["mode"] in ("relay", "lockstep", "linktest") or
                                                      self.clock() - c["last_frame"] < PRESENT_S))

    def chores(self):
        for sock in [k for k, t in self.lingering.items() if self.clock() >= t]:
            self._linger_end(sock)
        c = self.conn
        if self._relay_due(c) is not None:
            self._relay_flush(c)
        c = self.conn
        if c and c["hold"] is not None and self.clock() >= c["hold_until"]:
            self._release(c)
        c = self.conn
        if self.keep_line_bytes and c and c.get("kb") and c["kb"].due(self.clock()) == 0.0:
            c["kb"].flush()
        c = self.conn
        if c and c.get("keep_return") and "keep_t" in c:
            self._keep_return_check(c)
        c = self.conn
        if c and c["mode"] == "control" and c["call"].get("loading") and self.line.keep_s:
            self._keep_line(c)
        elif c and c["mode"] == "control" and c["call"].get("loading") and self.clock() - c["last_rx"] >= LOADING_DROP_S:
            self._close("our Saturn is booting the disc: its line is free for the disc's call")
        c = self.conn
        if self._after_game(c) and self.drop_due(c, self.clock()):
            self._drop_line("our Saturn, still in a game that ended, was reset: its line is free for its next call")

    def close(self):
        self._close("helper stopping")
        for sock in list(self.lingering):
            self._linger_end(sock)
        self.sel.unregister(self.lsock)
        self.lsock.close()

    # -- from our Saturn --

    def _accept(self):
        sock, peer = self.lsock.accept()
        if self.conn:
            self._close("replaced by a new call")
        sock.setblocking(True)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.ncall += 1
        self.line.new_call()
        call, mode, now = self.helper.new_call(), "control", self.clock()
        if self.links and self.links.relay.patch and self.links.relay.patch.active:
            call.update(resumed=True, relay_game=self.links.relay.resume())
            mode = "relay"              # a game's redial; a switchboard's HELLO still re-attaches (held bytes)
        self.conn = {"sock": sock, "dec": Decoder(), "call": call, "n": self.ncall, "mode": mode,
                     "last_rx": now - REATTACH_QUIET_S if mode == "relay" else now, "hold": None,
                     "go": (None, None), "go_until": 0.0, "last_frame": now}
        self.sel.register(sock, selectors.EVENT_READ)
        log.info("call %d open from %s:%d%s", self.ncall, peer[0], peer[1], "; relay mode" if mode == "relay" else "")
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py)
            self.helper.lab.call_accepted()

    def _read(self):
        c = self.conn
        try:
            data = c["sock"].recv(4096)
        except OSError as e:
            self._close(str(e))
            return
        if not data:
            self._close("hung up")
            return
        for line in c.setdefault("igr", IgrDiag()).feed(data):
            log.info("call %d: %s", c["n"], line)
        for line in c.setdefault("dte", DteDiag()).feed(data):
            log.info("call %d: %s", c["n"], line)
            self.line.heard(c["dte"])
        if c["mode"] == "relay":
            self._relay_in(c, data)
        elif c["mode"] == "lockstep":
            self._lockstep_in(c, data)
        elif c["mode"] == "linktest":
            self._linktest_in(c, data)
        else:
            now = self.clock()
            if self.keep_line_bytes and "keep_t" in c:
                self._kb_in(c, data, now)
            if c.get("keep_wait") and not c.get("keep_rx"):
                c["keep_rx"] = True
                log.info("keep-line: bytes from the Saturn again, %.1f s after LOADING (silent %.1f s)",
                         now - c["keep_t"], now - c["last_rx"])
            c["last_rx"] = now
            self._control_in(c, data)
            if self.conn is c and c.get("keep_return") and "keep_t" in c and self.links and self.links.ls:
                self.links.ls.leaving.leaver_in(data)   # no HELLO yet: a console counted as gone may be in its game still

    def _control_in(self, c, data):
        for i in range(len(data)):
            for ftype, seq, body in c["dec"].feed(data[i:i + 1]):
                c["last_frame"] = self.clock()
                reply = self.helper.handle(c["call"], ftype, seq, body)
                if self.before_reply:
                    reply = self.before_reply(c, ftype, seq, reply)
                if self.line.keep_s:
                    self._keep_line_frame(c, ftype)
                if reply and not self._send(c, reply):
                    return
                why = c["call"].pop("close", None)
                if why and c["call"].pop("keep", False) and self.line.keep_s:
                    self._keep_return(c, why)
                    continue
                if why:
                    self._close(why, linger=c["call"].pop("linger", False))
                    return
                if c["call"].pop("go", False):
                    c.update(mode="relay", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, rq=bytearray())
                    log.info("call %d: relay mode", c["n"])
                    self.links.relay.flush_early()
                    if self.conn is c and i + 1 < len(data):
                        self._relay_in(c, data[i + 1:])
                    return
                if c["call"].pop("lt_go", False):
                    c.update(mode="linktest", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, lt_dec=Decoder())
                    log.info("call %d: link test mode", c["n"])
                    if self.conn is c and i + 1 < len(data):
                        self._linktest_in(c, data[i + 1:])
                    return
                if c["call"].pop("ls_go", False):
                    c.update(mode="lockstep", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, ls_dec=Decoder())
                    log.info("call %d: lockstep mode", c["n"])
                    if self.conn is c and i + 1 < len(data):
                        self._lockstep_in(c, data[i + 1:])
                    return

    def _relay_in(self, c, data):
        now = self.clock()
        if now < c["go_until"] and any(t == T_GO and q == c["go"][0] for t, q, _ in Decoder().feed(data)):
            self._send(c, c["go"][1])                   # our GO_ACK was lost; this is not game data
            return
        if c["hold"] is None and now - c["last_rx"] >= REATTACH_QUIET_S:
            c.update(hold=bytearray(), hold_until=now + HOLD_S, hold_dec=Decoder(), quiet=now - c["last_rx"])
        c["last_rx"] = now
        if c["hold"] is None:
            self.links.relay.send(data)
            return
        c["hold"] += data
        if any(t == T_HELLO for t, _, _ in c["hold_dec"].feed(data)):
            held, c["hold"] = bytes(c["hold"]), None
            log.info("call %d: re-attach (HELLO after %.1fs of silence); control mode", c["n"], c["quiet"])
            c.update(mode="control", dec=Decoder())
            self._control_in(c, held)
        elif len(c["hold"]) > HOLD_MAX:
            self._release(c)

    def _release(self, c):
        held, c["hold"] = bytes(c["hold"]), None
        self.links.relay.send(held)

    def _lockstep_in(self, c, data):
        """Game frames for the session; a switchboard's HELLO (reset, disc swap) re-attaches."""
        now = self.clock()
        frames = c["ls_dec"].feed(data)
        if now < c["go_until"] and any(t == T_GO and q == c["go"][0] for t, q, _ in frames):
            self._send(c, c["go"][1])
            return
        c["last_rx"] = now
        if any(t == T_HELLO for t, _, _ in frames):
            log.info("call %d: re-attach (HELLO in the lockstep stream); control mode", c["n"])
            self.links.chores_t = 0.0
            c.update(mode="control", dec=Decoder())
            self._control_in(c, data)
            return
        self.links.ls.from_saturn(data)

    def _linktest_in(self, c, data):
        """The link test disc's packets; its LT_GO again (our GO_ACK was lost) or a switchboard's HELLO."""
        now = self.clock()
        frames = c["lt_dec"].feed(data)
        if now < c["go_until"] and any(t == T_LT_GO and q == c["go"][0] for t, q, _ in frames):
            self._send(c, c["go"][1])
            return
        c["last_rx"] = now
        if any(t == T_HELLO for t, _, _ in frames):
            log.info("call %d: re-attach (HELLO in the link test stream); control mode", c["n"])
            self.helper.lt.end("our Saturn re-attached")
            c.update(mode="control", dec=Decoder())
            self._control_in(c, data)
            return
        self.helper.lt.from_saturn(data)

    def _drain_saturn(self):
        """Read what our Saturn sent that this process has not read yet (it was held up), before calling it quiet."""
        for _ in range(16):
            c = self.conn
            if not c or c["mode"] != "lockstep":
                return
            try:
                ready = select.select([c["sock"]], [], [], 0)[0]
            except (OSError, ValueError):
                return
            if not ready:
                return
            self._read()

    # -- to our Saturn --

    def _send(self, c, data):
        try:
            c["sock"].sendall(data)
            return True
        except OSError as e:
            self._close(str(e))
            return False

    def _to_saturn(self, data):
        c = self.conn
        if not (c and c["mode"] == "relay"):
            return False
        c.setdefault("rq", bytearray()).extend(data)
        return self._relay_flush(c)

    def _relay_flush(self, c):
        """The relay into our Saturn under the lockstep hooks' FIFO rule (LS_FIFO bytes in any LS_FIFO_WIN_S)."""
        q, win, now = c.get("rq"), c.setdefault("rwin", collections.deque()), self.clock()
        while win and win[0][0] <= now - LS_FIFO_WIN_S:
            win.popleft()
        room = LS_FIFO - sum(n for _, n in win)
        if not q or room <= 0:
            return True
        out = bytes(q[:room])
        del q[:room]
        win.append((now, len(out)))
        return self._send(c, out)

    def _relay_due(self, c):
        if not (c and c["mode"] == "relay" and c.get("rq")):
            return None
        win = c.get("rwin")
        return max(0.001, win[0][0] + LS_FIFO_WIN_S - self.clock()) if win else 0.0

    def _ls_to_saturn(self, data):
        c = self.conn
        if c and c["mode"] == "lockstep" and data == ls_reset():
            c["reset_t"] = self.clock()
        if c and "keep_t" in c and c.get("keep_return") and data == ls_reset():     # counted as gone, it was loading
            c["keep_t"] = self.clock()          # it goes back to its menu only now
            return self._send(c, data)
        return bool(c and c["mode"] == "lockstep" and self._send(c, data))

    def _lt_to_saturn(self, data):
        c = self.conn
        return bool(c and c["mode"] == "linktest" and self._send(c, data))

    # -- its end --

    def _close(self, why, linger=False):
        """linger: the Saturn said BYE and hangs up next; its bytes are read and dropped until the far end closes."""
        c, self.conn = self.conn, None
        if c is None:
            return
        sock, dec = c["sock"], c["dec"]
        if "keep_t" in c:
            what = "the return" if c.get("keep_return") else "LOADING"
            last = c["last_rx"] - c["keep_t"]
            n = self._kb_end(c, why) if self.keep_line_bytes else None
            log.info("keep-line: %sthe call ended %.1f s after %s, before a reattach (%s; %s%s)",
                     "return: " if c.get("keep_return") else "", self.clock() - c["keep_t"], what, why,
                     "last byte from the Saturn %.1f s after %s" % (last, what) if last > 0 else
                     "no byte from the Saturn since %s" % what,
                     "" if n is None else "; %d bytes during the wait" % n)
        self.sel.unregister(sock)
        if linger:
            self.sel.register(sock, selectors.EVENT_READ, ("linger",))
            self.lingering[sock] = self.clock() + BYE_LINGER_S
        else:
            sock.close()
        self.helper.call_ended(c["call"])
        if self.helper.lab and not linger:  # lab mode hook (helper/lab_mode.py): the line is down now (L8)
            self.helper.lab.line_down()
        log.info("call %d closed (%s): %s", c["n"], why,
                 " ".join("%s %d" % kv for kv in sorted(dec.stats.items())))

    def _hangup(self):
        if self.conn and self.conn["mode"] == "relay":
            self._close("hung up: the game's partner is gone")

    def _lt_close(self, why, linger=True):
        if self.conn and self.conn["mode"] == "linktest":
            self._close(why, linger=linger)

    def _linger_read(self, sock):
        try:
            data = sock.recv(4096)
        except OSError:
            data = b""
        if not data:
            self._linger_end(sock)

    def _linger_end(self, sock):
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py): after a BYE, the line is down when the far end closes (L8)
            self.helper.lab.line_down()
        self.lingering.pop(sock, None)
        self.sel.unregister(sock)
        sock.close()

    def _after_game(self, c):
        """A lockstep call whose session is over, on a line a reset drops: the game waits on, alive, until reset. Without
        --keep-line that is a hang-up, on which a waiting hook resets its console: not while the combo may be held."""
        if not self.line.keep_s and self.links and self.links.ls and self.links.ls.leaving.leaver_may_hold():
            return False
        return bool(c and c["mode"] == "lockstep" and not (self.links and self.links.ls and self.links.ls.active) and
                    not self.line.survives_reset())

    def _drop_line(self, why):
        """Our Saturn was reset: a modem line (a DreamPi's) is gone with it, so end ours now and the line is free
        for its redial. One that survives a reset is kept. A RESET we just sent holds it until drop_due: step() drops
        it then (the session is over)."""
        c = self.conn
        if not c or self.line.survives_reset():
            return
        if not self.drop_due(c, self.clock()):
            log.info("call %d: the line is dropped once the RESET we sent has had %.1f s", c["n"], LS_QUIET_S)
            return
        if self.line.keep_s:
            self._keep_return(c, why)
            return
        self._close(why)

    @staticmethod
    def quiet_from(c):
        """When our Saturn's silence counts from: its last byte, or a RESET we sent it after that."""
        return max(c["last_rx"], c.get("reset_t", float("-inf")))

    @staticmethod
    def drop_due(c, now):
        """Our Saturn silent LS_QUIET_S, and no RESET sent it within LS_QUIET_S: the DreamPi passes those bytes on
        before it hangs up."""
        return now - SaturnCall.quiet_from(c) >= LS_QUIET_S

    # -- --keep-line: the call stays up while a disc loads, and on the way back to the menu --

    def _keep_line_frame(self, c, ftype):
        now = self.clock()
        if ftype == T_HELLO and "keep_t" in c:
            if self.keep_line_bytes:
                self._kb_end(c, "reattached")
            log.info("keep-line: %sreattached after %.1f s (HELLO)", "return: " if c.get("keep_return") else "",
                     now - c.pop("keep_t"))
            c["call"]["loading"] = False
            for k in ("keep_wait", "keep_rx", "keep_return"):
                c.pop(k, None)
        elif c["call"].get("loading") and "keep_t" not in c:
            c["keep_t"] = now
            log.info("keep-line: LOADING; the call is kept up to %.0f s for the disc to reattach", self.line.keep_s)

    def _keep_line(self, c):
        """--keep-line: a quiet LOADING call stays up until the disc's HELLO, or line.keep_s after LOADING."""
        now = self.clock()
        t = c.setdefault("keep_t", now)
        if not c.get("keep_wait") and now - c["last_rx"] >= LOADING_DROP_S:
            c["keep_wait"] = True
            log.info("keep-line: waiting for reattach (LOADING %.1f s ago; last byte from the Saturn %.1f s after it)",
                     now - t, c["last_rx"] - t)
        if now - t >= self.line.keep_s:
            log.info("keep-line: no reattach after %.1f s: hanging up (last byte from the Saturn %.1f s after LOADING)",
                     now - t, c["last_rx"] - t)
            if self.keep_line_bytes:
                self._kb_end(c, "no reattach")
            del c["keep_t"]
            self._close("keep-line: no reattach")

    def _keep_line_due(self, c):
        now, t = self.clock(), c.get("keep_t", self.clock())
        due = t + self.line.keep_s
        if not c.get("keep_wait"):
            due = min(due, c["last_rx"] + LOADING_DROP_S)
        return max(0.0, due - now)

    def _keep_return(self, c, why):
        """--keep-line: our Saturn goes back to its menu (BYE_KEEP, or a reset): its call ends for the helper as on a
        hang-up, but the line stays up line.keep_s for the menu's HELLO on it."""
        log.info("keep-line: return (%s); the call is kept up to %.0f s for the menu to reattach", why, self.line.keep_s)
        if self.keep_line_bytes and "keep_t" in c:
            self._kb_end(c, "another return")
        self.helper.call_ended(c["call"])
        now = self.clock()
        c.update(call=dict(self.helper.new_call(), kept_line=True), mode="control", dec=Decoder(), hold=None,
                 last_rx=now, keep_t=now, keep_return=True)

    def _keep_return_check(self, c):
        now = self.clock()
        if now - c["keep_t"] >= self.line.keep_s:
            log.info("keep-line: return: no reattach after %.1f s: hanging up (last byte from the Saturn %.1f s after "
                     "the return)", now - c["keep_t"], c["last_rx"] - c["keep_t"])
            if self.keep_line_bytes:
                self._kb_end(c, "no reattach")
            del c["keep_t"]
            self._close("keep-line: no reattach after the return")

    def _kb_in(self, c, data, now):
        if c.get("kb") is None:
            c["kb"] = KeepBytes(c["keep_t"], c.get("keep_return"), now)
        c["kb"].add(data, now)

    def _kb_end(self, c, how):
        """The keep-line wait is over: its summary. Returns the bytes counted."""
        kb = c.pop("kb", None)
        if kb is None:
            log.info("keep-line bytes: %swait over (%s): no bytes from the Saturn",
                     "return: " if c.get("keep_return") else "", how)
            return 0
        kb.end(how)
        return kb.n


class LoopWatch:
    """How late the helper's own loop runs in a game: a wait that ends past its timeout (the computer did not run us),
    or a turn's own work that takes long. It only reads the clock; one line per LOOP_LATE_LOG_S, none when clean."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.woke, self.since = clock, None, None
        self.n, self.most = [0, 0], 0.0         # late waits and long turns since the last line; the longest

    def wait(self, select, timeout, sid):
        """select(timeout)'s answer, timed. sid: the game our Saturn plays, or None (nothing is counted)."""
        t = self.clock()
        work = t - self.woke if self.woke is not None else 0.0
        got = select(timeout)
        self.woke = self.clock()
        if sid is not None:
            over = self.woke - t - max(timeout, 0.0) if timeout is not None else 0.0
            for i, x in ((0, over), (1, work)):
                if x > LOOP_LATE_S:
                    self.n[i] += 1
                    self.most = max(self.most, x)
                    self.since = t if self.since is None else self.since
        if self.since is not None and (sid is None or self.woke - self.since >= LOOP_LATE_LOG_S):
            log.info("%sthis helper ran late, %d time(s) in %.0f s, at most %.0f ms (late waits: %d, long turns: %d)",
                     "" if sid is None else "lockstep %08X: " % sid, sum(self.n), max(self.woke - self.since, 1.0),
                     self.most * 1000, self.n[0], self.n[1])
            self.n, self.most, self.since = [0, 0], 0.0, None
        return got


class Server:
    """The helper's one loop: waits for the call of our Saturn, the other helpers, the page and the test rig, and gives
    each its turn."""

    def __init__(self, helper, host, port, clock=None, web=None):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.clock = clock or (self.links.clock if self.links else time.monotonic)
        self.sel = selectors.DefaultSelector()
        self.loop = LoopWatch()
        self.saturn = SaturnCall(helper, host, port, self.sel, self.clock)
        if self.links:
            self.sel.register(self.links.udp, selectors.EVENT_READ)
            self.sel.register(self.links.wake_r, selectors.EVENT_READ)
        self.status_file, self.status = None, None     # STATUS_FILE's path (main), what it says
        self.stopping = False           # stop_soon: serve_forever returns after this step
        self.keep_running = False       # main: a tick that raises is logged, not the end of the process
        self.tick_errors = {}           # part -> (logged again from, failures since the last log)
        self.debug = None  # type: DebugRemote  # --debug-remote
        self.live = None  # type: LiveStatus  # main: when LIVE_STATUS is on and this player is not a rig's
        self.web = None  # type: Web
        if web is not None and self.links:      # (host, port, udp host)
            self.web = Web(Companion(helper), self.sel, web[0], web[1], self.clock, web[2])

    def step(self, timeout=None):
        self._write_status()            # before a select that may wait long: the first step says idle
        for due in (self.links.next_due() if self.links else None, self.helper.next_due(),
                    self.web.next_due() if self.web else None, self.saturn.next_due(),
                    self.debug.next_due() if self.debug else None):
            if due is not None and (timeout is None or due < timeout):
                timeout = due
        ls = self.links.ls if self.links else None
        for key, mask in self.loop.wait(self.sel.select, timeout, ls.sid if ls is not None and ls.active else None):
            self._tick("handler", self._handle, key, mask)
        self._tick("line upkeep", self._line_chores)
        if self.links:
            self._tick("links tick", self.links.tick)
        self._tick("helper tick", self.helper.tick)
        if self.web:
            self._tick("web tick", self.web.tick)
        if self.live:
            self._tick("live status", self.live.tick, self.links)
        if self.debug:
            self.debug.pump()

    def _handle(self, key, mask):
        sock = key.fileobj
        if self.links and sock is not self.links.udp and not self.saturn.in_game(sock):
            self.links.chores_t = 0.0       # the page, ctl, a call or our Saturn's menu: answered in this pass
        if key.data and key.data[0] == "web":
            self.web.on_event(key, mask)
        elif key.data and key.data[0] == "ctl":
            self.debug.on_event(key)
        elif not self.saturn.on_event(key) and self.links and sock in (self.links.udp, self.links.wake_r):
            self.links.on_readable(sock)

    def _line_chores(self):
        self.saturn.chores()
        self.helper.set_presence(self.saturn.present())
        self._write_status()

    def _tick(self, name, fn, *args):
        """One part's tick or handler. Only the running helper (main sets keep_running) outlives one that raises."""
        try:
            fn(*args)
        except Exception:
            if not self.keep_running:
                raise
            until, more = self.tick_errors.get(name, (0.0, 0))
            if self.clock() < until:
                self.tick_errors[name] = (until, more + 1)
                return
            self.tick_errors[name] = (self.clock() + TICK_ERROR_LOG_S, 0)
            log.exception("the %s failed%s; the helper runs on", name, " (and %d more times)" % more if more else "")

    def _write_status(self):
        """STATUS_FILE says idle, in call or in game when that changes: a service that updates the helper restarts it
        only while it says idle."""
        L, c = self.links, self.saturn.conn
        if (L and ((L.ls and L.ls.sid is not None) or L.relay.patch is not None)) or (
                c and c["mode"] in ("relay", "lockstep")):
            s = "in game"
        else:
            s = "in call" if c or self.saturn.lingering else "idle"
        if not self.status_file or s == self.status:
            return
        tmp = self.status_file + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump({"state": s, "version": VERSION, "pid": os.getpid(), "t": time.time()}, f)
            os.replace(tmp, self.status_file)
            self.status = s
        except OSError as e:
            log.warning("status file %s: %s", self.status_file, e)

    def serve_forever(self):
        while not self.stopping:
            self.step()
        log.info("SIGTERM: stopping")

    def stop_soon(self, *_):
        """SIGTERM: a flag and a wake-up, not a SystemExit, which Python drops in a weakref callback or a __del__. A step
        blocked in a send would sit through the flag, so main's SIGALRM breaks into one still going STOP_STUCK_S later."""
        self.stopping = True
        try:
            self.links.wake_w.send(b"x")
        except OSError:                 # full: the select has bytes to wake on
            pass
        if hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, STOP_STUCK_S, STOP_STUCK_S)

    def close(self):
        self.saturn.close()
        if self.live:
            self.live.close()
        if self.debug:
            self.debug.close()
        if self.web:
            self.web.close()
        if self.links:
            self.links.shutdown()
            self.links.close()
        if self.live:
            self.live.close(wait=True)


def build_parser():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="switchboard helper")
    ap.add_argument("--host", default=os.environ.get("SBHELPER_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("SBHELPER_PORT", "20011")))
    ap.add_argument("--player-file", default=os.environ.get("SBHELPER_PLAYER_FILE") or
                    os.path.join(here, "netlink_player.txt"))
    ap.add_argument("--state-file", default=os.environ.get("SBHELPER_STATE_FILE"),
                    help="identity and recent peers (default: sbhelper_state.json beside the player file)")
    ap.add_argument("--udp-port", type=int, default=int(os.environ.get("SBHELPER_UDP_PORT", DEFAULT_UDP_PORT)),
                    help="peer link port (0 = any)")
    ap.add_argument("--udp-host", default=os.environ.get("SBHELPER_UDP_HOST", "0.0.0.0"), help="peer link address")
    ap.add_argument("--lan-ports", default=os.environ.get("SBHELPER_LAN_PORTS", "%d-%d" % (LAN_PORTS[0], LAN_PORTS[-1])),
                    help="UDP ports a lobby announce is broadcast to on the LAN (A-B or a,b,c)")
    ap.add_argument("--lan-addr", default=os.environ.get("SBHELPER_LAN_ADDR"),
                    help="where LAN announces are sent (default 255.255.255.255; 127.0.0.1: helpers on this host "
                         "only); given, it overrides the page's \"Saturns in this house link over\"")
    ap.add_argument("--lobby", choices=("on", "off"), default=os.environ.get("SBHELPER_LOBBY", "on"),
                    help="on: join the lobby while the Saturn is online; off: only FIND makes links")
    ap.add_argument("--room", default=DEFAULT_ROOM, help="matchmaker room: -1, or two digits (rooms games use)")
    ap.add_argument("--matchmaker", help="match_service.php URL (default: the installed netlink.py's, else %s)" % MATCH_URL)
    ap.add_argument("--stun", default="%s:%d" % DEFAULT_STUN, help="STUN server host:port")
    ap.add_argument("--games", action="append", default=None,
                    help="folder holding switchboard discs (repeatable; default: the Saturn games folders found)")
    ap.add_argument("--mister-cmd", default=MISTER_CMD, help="MiSTer command FIFO; picking a disc loads it if present")
    ap.add_argument("--mgl-dir", default=MGL_DIR, help="where the MGL for a picked disc is written (as %s)" % MGL_NAME)
    ap.add_argument("--rbf", default=MISTER_RBF, help="core the MGL names")
    ap.add_argument("--game-delay", action="store_true", default=os.environ.get("SBHELPER_GAME_DELAY") == "1",
                    help="games with their own fixed input delay (Winter Heat 7) keep it whatever the room's mode")
    ap.add_argument("--no-game-delay", action="store_true", default=os.environ.get("SBHELPER_NO_GAME_DELAY") == "1",
                    help="the default: every game follows the room's delay mode (kept so older command lines run)")
    ap.add_argument("--sync", choices=("host", "edge"), default=os.environ.get("SBHELPER_SYNC", "host"),
                    help="lockstep: host (the lockstep host bundles every frame) or edge (#20: each helper decides "
                         "its own seat's pads; only when every helper in the session takes it)")
    ap.add_argument("--session", default=os.environ.get("SBHELPER_SESSION"),
                    help="lockstep test session (JSON: game, seats, delay, pin: never move it; default %s beside the "
                         "state file, read when present)" % LS_SESSION_FILE)
    ap.add_argument("--lobby-return", choices=("on", "off"), default=os.environ.get("SBHELPER_LOBBY_RETURN", "on"),
                    help="after a game (MiSTer), load the lobby disc from the online folders")
    ap.add_argument("--web-port", type=int, default=int(os.environ.get("SBHELPER_WEB_PORT", WEB_PORT)),
                    help="the browser companion page's TCP port (0: no page)")
    ap.add_argument("--web-host", default=os.environ.get("SBHELPER_WEB_HOST", "auto"),
                    help="its address: auto (--udp-host if one is set, else this host's private LAN address), or a "
                         "private address; never 0.0.0.0 or a public address")
    ap.add_argument("--page-theme", metavar="NAME", default=os.environ.get("SBHELPER_PAGE_THEME") or None,
                    help="the companion page's look: themes/NAME.json beside this script (default: the theme named "
                         "like this Saturn's menu, e.g. AETHER: aether.json, when there is one; else switchboard's)")
    ap.add_argument("--connection", choices=sorted(CONN_NAMES), default=os.environ.get("SBHELPER_CONNECTION") or None,
                    help="how this helper's Saturn is connected, shown to the other players (default: from its modem's name)")
    ap.add_argument("--keep-line", type=float, metavar="SECS", default=float(os.environ.get("SBHELPER_KEEP_LINE", "0")),
                    help="hardware probe: after LOADING keep the call up to SECS for the booted disc to reattach, "
                         "instead of hanging up after %.0f s of silence; likewise for the menu after a disc's return "
                         "or a game's reset (default 0: off)" % LOADING_DROP_S)
    ap.add_argument("--debug-keep-line-bytes", action="store_true",
                    default=os.environ.get("SBHELPER_DEBUG_KEEP_LINE_BYTES") == "1",
                    help="debug, with --keep-line: during a keep-line wait (after LOADING or a return) log every byte "
                         "from our Saturn in hex, a line per %.0f ms (%d bytes shown per line, %d per wait), and a "
                         "summary when the wait ends" % (KEEP_BYTES_WIN_S * 1000, KEEP_BYTES_LINE, KEEP_BYTES_MAX))
    ap.add_argument("--debug-remote", action="store_true", default=os.environ.get("SBHELPER_DEBUG_REMOTE") == "1",
                    help="unattended testing: `sbhelper.py ctl status|pad|load|menu` on %s beside the state file "
                         "drives the Saturn (pads to switchboard discs, loads to its menu)" % CTL_SOCK)
    ap.add_argument("--silence-log", choices=("on", "off"), default=os.environ.get("SBHELPER_SILENCE_LOG", "on"),
                    help="log what our Saturn last sent when it goes silent for %.0f s in a game (default on; it only "
                         "logs)" % LS_SILENT_LOG_S)
    ap.add_argument("--active-player", choices=("on", "off"), default=os.environ.get("SBHELPER_ACTIVE_PLAYER", "on"),
                    help="as a room's lockstep host: the one player competing plays its own pad at once, in "
                         "a game whose disc says who that is (default on). off: every pad waits for the room's delay")
    ap.add_argument("--agent-notes", action="store_true", default=os.environ.get("SBHELPER_AGENT_NOTES") == "1",
                    help="developers: text between the agents driving two helpers (`sbhelper.py ctl note TEXT`, or a "
                         "line appended to %s beside the state file; what a linked helper sends is appended to %s). "
                         "Off by default: a helper without it drops such notes" % (AGENT_NOTE_OUT, AGENT_NOTE_IN))
    ap.add_argument("--lag-probe", metavar="GAME[,KEY=VALUE...]", default=os.environ.get("SBHELPER_LAG_PROBE"),
                    help="lag benchmark (a PROBE=1 hook build; every helper in the session gives the same): presses "
                         "at set runs in our seat's pad, our console's reaction run per press, R-F and pauses/min "
                         "logged; GAME: %s" % ", ".join(sorted(LP_PRESETS)))
    ap.add_argument("--allow-unknown-disc", action="store_true",
                    help="developers, a rig with no card: a player whose disc's version is not known may take a seat (logged "
                         "at each use). Never two known discs that differ; the check when they have loaded stays on")
    ap.add_argument("--log-level", default="info")
    # lab mode hook (helper/lab_mode.py): the #20 measurement session; off unless --lab or SBHELPER_LAB=1
    ap.add_argument("--lab", action="store_true", default=os.environ.get("SBHELPER_LAB") == "1",
                    help="lab mode: run the #20 measurement session with a lab linktest disc (off by default)")
    ap.add_argument("--lab-role", choices=("A", "B"), default=os.environ.get("SBHELPER_LAB_ROLE", "A"),
                    help="console A leads (picks the session), B follows")
    ap.add_argument("--lab-dir", default=os.environ.get("SBHELPER_LAB_DIR"),
                    help="where the session's logs are written as it runs (default: sbhelper-lab in the system's "
                         "temp folder, /tmp: tmpfs on a MiSTer, whose SD is mounted sync); END copies them to "
                         "--lab-keep")
    ap.add_argument("--lab-keep", default=os.environ.get("SBHELPER_LAB_KEEP"),
                    help="where END copies the session's logs, and where recordings/ is (default: lab/ beside the "
                         "state file)")
    ap.add_argument("--lab-plan", default=os.environ.get("SBHELPER_LAB_PLAN", "full"),
                    help="full, short, modem (the 14400 question: the NetLink's own answers, then dials), xband or netlink "
                         "(every modem setting, one console; netlink adds the V.34 rows), or a JSON "
                         "list of step names to keep")
    ap.add_argument("--lab-games-json", default=os.environ.get("SBHELPER_LAB_GAMES_JSON"),
                    help="the pinned games.json the S0 gate checks against (default: games.json beside this script, "
                         "else the checkout's at the repo root)")
    ap.add_argument("--lab-commit", default=os.environ.get("SBHELPER_LAB_COMMIT"),
                    help="the switchboard commit this helper is pinned to (default: the games.json's)")
    ap.add_argument("--lab-ctl", default=os.environ.get("SB_LAB_CTL", "/run/sb-lab/ctl.json"),
                    help="the answer wrapper's control file (helper/dreampi_lab.py)")
    ap.add_argument("--lab-wrapper-out", default=os.environ.get("SB_LAB_OUT", "/run/sb-lab/out.jsonl"),
                    help="the answer wrapper's results file")
    ap.add_argument("--lab-peer", default=os.environ.get("SBHELPER_LAB_PEER"),
                    help="the other console's player name or its helper's id (16 hex digits; default: the one "
                         "linked peer)")
    ap.add_argument("--lab-traces", default=os.environ.get("SBHELPER_LAB_TRACES"),
                    help="S5's line traces folder (missing traces are made there from the profiles)")
    ap.add_argument("--lab-service-cmd", default=os.environ.get("SBHELPER_LAB_SERVICE_CMD"),
                    help="switches DreamPi between its own service and the lab wrapper: a command with {action} "
                         "(start or stop), e.g. 'sudo -n sh lab/dreampi_lab.sh {action}'")
    ap.add_argument("--lab-recordings", default=os.environ.get("SBHELPER_LAB_RECORDINGS"),
                    help="S6/S7's recorded inputs: <id>.lsrec files (default: recordings/ in --lab-dir)")
    ap.add_argument("--lab-capture", default=os.environ.get("SBHELPER_LAB_CAPTURE", "auto"),
                    help="a packet capture for the session: auto (tcpdump if present), off, or an interface")
    ap.add_argument("--lab-loop", type=int, metavar="N", default=int(os.environ.get("SBHELPER_LAB_LOOP", "0")),
                    help="with --debug-remote: after END, run N more sessions (both helpers need the same N)")
    return ap


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["ctl"]:
        return ctl_main(argv[1:])
    here = os.path.dirname(os.path.abspath(__file__))
    a = build_parser().parse_args(argv)
    env_games = [g for g in os.environ.get("SBHELPER_GAMES", "").split(":") if g]
    logging.basicConfig(stream=sys.stdout, level=a.log_level.upper(),
                        format="%(asctime)s sbhelper %(levelname)s %(message)s")
    if not re.fullmatch(r"-1|\d\d", a.room):
        log.error("--room must be -1 or two digits")
        return 2
    if a.game_delay and not a.no_game_delay:
        game_delay()
    sh, _, sp = a.stun.rpartition(":")
    nl_dir = os.environ.get("SBHELPER_NETLINK")
    mm = (lambda: HttpMatchmaker(a.matchmaker)) if a.matchmaker else (lambda: default_matchmaker(nl_dir))
    state = a.state_file or os.path.join(os.path.dirname(os.path.abspath(a.player_file)), "sbhelper_state.json")
    shelf = GameShelf(folders=a.games or env_games or None,
                      cache=os.path.join(os.path.dirname(os.path.abspath(state)), "sbhelper_games.json"))
    launcher = Launcher(a.mister_cmd, a.mgl_dir, a.rbf)
    try:
        links = Links(port=a.udp_port, host=a.udp_host, room=a.room, matchmaker=mm, stun=(sh, int(sp)),
                      state_file=state, lobby=a.lobby == "on")
        links.lobby.lan_ports = parse_ports(a.lan_ports)
        links.silence_log = a.silence_log == "on"
        links.active_player = a.active_player == "on"
        if a.lag_probe:
            try:
                LagProbe(a.lag_probe, 2)
            except ValueError as e:
                log.error("%s", e)
                return 2
            links.lag_probe = a.lag_probe
            log.info("lag probe: %s", a.lag_probe)
        links.household.forced = bool(a.lan_addr)
        links.lobby.lan_addr = a.lan_addr or links.lobby.lan_addr
        if links.household.choice != "auto":
            log.info("Saturns in this house link over: %s%s", HOUSE_MODES[links.household.choice],
                     " (not used: --lan-addr is given)" if links.household.forced else "")
        links.sync = a.sync
        links.line.told_kind = CONN_NAMES.get(a.connection, CONN_UNKNOWN)
        if a.allow_unknown_disc:
            links.versions.allow_unknown = True
            log.warning("--allow-unknown-disc: on: a player whose disc is not known may take a seat")
        links.ls = Lockstep(links, a.session or os.path.join(os.path.dirname(os.path.abspath(state)),
                                                             LS_SESSION_FILE))
        srv = Server(Helper(a.player_file, links, shelf, launcher, lobby_return=a.lobby_return == "on",
                            lt_log=os.path.join(os.path.dirname(os.path.abspath(state)), LT_LOG)), a.host, a.port,
                     web=(a.web_host, a.web_port, a.udp_host) if a.web_port else None)
    except OSError as e:
        log.error("cannot listen on %s:%d / UDP %d: %s", a.host, a.port, a.udp_port, e)
        return 1
    srv.status_file = os.path.join(os.path.dirname(os.path.abspath(state)), STATUS_FILE)
    if LIVE_STATUS and not (a.matchmaker or a.lab):   # a rig's players are never shown
        srv.live = LiveStatus(clock=srv.clock)
        srv.live.warm()
    srv.keep_running = True
    links.line.keep_s = max(0.0, a.keep_line)
    if links.line.keep_s:
        log.info("keep-line: on, %.0f s: after LOADING the call waits for the disc to reattach, after a return to the "
                 "menu for the menu", links.line.keep_s)
    if a.debug_keep_line_bytes and links.line.keep_s:
        srv.saturn.keep_line_bytes = True
        log.info("keep-line bytes: on (debug): our Saturn's bytes during a keep-line wait are logged in hex")
    elif a.debug_keep_line_bytes:
        log.warning("--debug-keep-line-bytes needs --keep-line (there is no keep-line wait without it): ignored")
    if a.agent_notes:
        srv.helper.attach_agent_notes(os.path.dirname(os.path.abspath(state)))
        log.info("agent notes: on: a linked helper's notes are appended to %s beside the state file", AGENT_NOTE_IN)
    if a.lab:  # lab mode hook (helper/lab_mode.py)
        sys.path.insert(0, here)
        import lab_mode
        lab_mode.attach(sys.modules[__name__], srv.helper, lab_mode.options_from_args(a, here, state))
    if a.debug_remote:
        try:
            srv.debug = DebugRemote(srv, ctl_path(state))
        except OSError as e:
            log.error("debug-remote: cannot listen on %s: %s", ctl_path(state), e)
            srv.close()
            return 1
        srv.helper.debug_caps = CAP_DEBUG
        links.debug_remote = True
        if a.lab:  # lab mode hook (helper/lab_mode.py)
            srv.debug.lab_attach, srv.debug.lab_loops = lab_mode.attach, max(0, a.lab_loop)
    elif a.lab_loop:
        log.warning("--lab-loop needs --debug-remote (the console goes back to its menu by the remote pad): ignored")
    if srv.web:
        srv.web.theme = a.page_theme
    log.info("version %d listening on %s:%d pid %d; player file %s; links on UDP %d id %s room %s; lobby %s", VERSION,
             a.host, srv.saturn.addr[1], os.getpid(), a.player_file, links.port, links.hid.hex(), a.room, a.lobby)
    log.info("games from %s; %s", ", ".join(shelf.searched()) or "(no games folder)",
             "discs load through %s" % a.mister_cmd if launcher.available() else "no %s: the player swaps discs" %
             a.mister_cmd)
    shelf.scan_async()
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, lambda *_: sys.exit(0))
    signal.signal(signal.SIGTERM, srv.stop_soon)
    try:
        srv.serve_forever()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)   # a second one is normal (systemd's to the group, the service's
        if hasattr(signal, "setitimer"):                # terminate()): it must not arm the alarm again in the close
            signal.setitimer(signal.ITIMER_REAL, STOP_CLOSE_S)
        try:
            srv.close()
        finally:
            if hasattr(signal, "setitimer"):
                signal.setitimer(signal.ITIMER_REAL, 0)     # closed: a main() called in a process that lives on
    return 0                                                # (a test's) must leave no alarm to go off in it later


if __name__ == "__main__":
    sys.exit(main())
