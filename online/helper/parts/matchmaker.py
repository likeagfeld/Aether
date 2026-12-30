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


