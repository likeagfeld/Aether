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
