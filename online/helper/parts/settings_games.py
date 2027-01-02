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

