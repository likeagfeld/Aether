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


