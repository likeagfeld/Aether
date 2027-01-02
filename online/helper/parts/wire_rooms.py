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


