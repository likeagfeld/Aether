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


