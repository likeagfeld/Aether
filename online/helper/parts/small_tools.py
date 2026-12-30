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


