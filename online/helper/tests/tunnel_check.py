#!/usr/bin/env python
"""DreamPi's own tunnel (netlink.py's two servers) between a made-up modem port and a local helper, with
dreampi_answer.py's queues: how long packets wait, that calls end and leave nothing behind, a burst, an idle call's load.
  python tests/tunnel_check.py NETLINK_PY [--control] [--calls N] [--secs S]        (py27_dreampi.sh runs it on 2.7)
--control: DreamPi's own queues (SB_TUNNEL_QUEUE=0): on Python 2 they must be slow, or the test shows nothing.
--own: a netlink.py with its own fix, our queues off: it must be quick by itself. On Python 3 the queues stay Python's."""
from __future__ import print_function

import gc
import logging
import os
import random
import select
import socket
import sys
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PY2 = sys.version_info[0] == 2
clock = getattr(time, "monotonic", time.time)
NET = sys.argv[1]


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


CONTROL, OWN = "--control" in sys.argv, "--own" in sys.argv
CALLS, SECS = opt("--calls", 60), opt("--secs", 10.0)
os.environ["SB_TUNNEL_QUEUE"] = "0" if CONTROL or OWN else "1"
for name in ("serial", "requests", "configparser", "sh", "ipaddress", "stun", "dreampi"):
    if name not in sys.modules:
        sys.modules[name] = types.ModuleType(name)
sys.path.insert(0, os.path.dirname(HERE))
import dreampi_answer as shim  # noqa: E402

netlink = types.ModuleType("netlink")
netlink.__file__ = NET
exec(compile(open(NET).read(), NET, "exec"), netlink.__dict__)
own = netlink.queue
assert shim.patch(netlink) is True, "netlink.py was not patched"
assert (netlink.queue is not own) == (PY2 and not CONTROL and not OWN), "queues replaced on the wrong Python"
if PY2:
    import Queue
    assert own is Queue and Queue.Queue.__module__ == "Queue"      # every other module keeps Python's own


class Lines(logging.Handler):
    def __init__(self):
        logging.Handler.__init__(self)
        self.got = []

    def emit(self, r):
        self.got.append(r.getMessage())


lines = Lines()
logging.getLogger("dreampi").addHandler(lines)
logging.getLogger("dreampi").setLevel(logging.INFO)


class Port(object):
    """pyserial's port on a pipe: what the Saturn sends goes into w; out: (time, bytes) of each write to it."""
    timeout = 0.05

    def __init__(self):
        self.r, self.w = os.pipe()
        self.out, self.broken = [], False

    def read(self, n=1):
        if self.broken:
            raise IOError("the port is gone")
        return os.read(self.r, n) if select.select([self.r], [], [], self.timeout)[0] else b""

    @property
    def in_waiting(self):
        import fcntl
        import struct
        import termios
        return struct.unpack("i", fcntl.ioctl(self.r, termios.FIONREAD, b"\0\0\0\0"))[0]

    def write(self, d):
        self.out.append((clock(), d))

    def close(self):
        os.close(self.r)
        os.close(self.w)


class Bare(netlink.Netlink):
    logger, osName = logging.getLogger("dreampi"), "linux"

    def __init__(self):
        pass


class Call(object):
    def __init__(self, kind):
        ls = socket.socket()
        ls.bind(("127.0.0.1", 0))
        ls.listen(1)
        self.port, me = Port(), Bare()
        cfg = dict(host="127.0.0.1", port=str(ls.getsockname()[1]), name=kind)
        fn = me.netlink_transparent_server if kind == "transparent" else me.netlink_standard_server
        self.t = threading.Thread(target=fn, args=(cfg, self.port))
        self.t.daemon = True
        self.t.start()
        self.c, _ = ls.accept()
        ls.close()
        self.c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def over(self, why, limit=2.0):
        t0 = clock()
        self.t.join(limit)
        assert not self.t.is_alive(), "%s: the tunnel still runs after %.0f s" % (why, limit)
        self.c.close()
        self.port.close()
        return clock() - t0

    def recv(self, n, limit=3.0):
        self.c.settimeout(limit)
        got = b""
        while len(got) < n:
            d = self.c.recv(65536)
            if not d:
                break
            got += d
        return got

    def out(self, n, limit=3.0):
        end = clock() + limit
        while sum(len(d) for _, d in self.port.out) < n and clock() < end:
            time.sleep(0.005)
        return b"".join(d for _, d in self.port.out)


def fds():
    return len(os.listdir("/proc/self/fd" if os.path.isdir("/proc/self/fd") else "/dev/fd"))


def spread(v):
    v = sorted(v)
    return v[len(v) // 2], v[int(.995 * len(v))], v[-1]


def timing(kind, hz):
    """ms each way added up, a round trip at a time: (median, 99.5%, most)."""
    call = Call(kind)
    time.sleep(0.5)
    up_t, down_t, up_got = [], [], []

    def reader():
        while True:
            try:
                d = call.c.recv(64)
            except (OSError, IOError, socket.error):
                return
            if not d:
                return
            up_got.extend([clock()] * len(d))
    th = threading.Thread(target=reader)
    th.daemon = True
    th.start()
    r, t0, n = random.Random(1), clock(), int(hz * SECS)
    ev = sorted([(i / float(hz) + r.gauss(0, .002) + .01, 0) for i in range(n)] +
                [(i / float(hz) + r.gauss(0, .002) + .017, 1) for i in range(n)])
    for at, down in ev:
        w = t0 + at - clock()
        if w > 0:
            time.sleep(w)
        if down:
            down_t.append(clock())
            call.c.sendall(b"x" * 5)
        else:
            up_t.append(clock())
            os.write(call.port.w, b"y" * 7)
    time.sleep(0.3)
    got = [t for t, d in call.port.out for _ in range(len(d))]
    assert len(up_got) == 7 * n and len(got) == 5 * n, (len(up_got), len(got), n)
    both = [(up_got[7 * i + 6] - up_t[i] + got[5 * i + 4] - down_t[i]) * 1000 for i in range(n)]
    call.c.shutdown(socket.SHUT_RDWR)
    call.over("timing")
    th.join(1)
    return spread(both)


ENDS = {
    "the helper hangs up": lambda c: c.c.shutdown(socket.SHUT_RDWR),
    "NO CARRIER": lambda c: os.write(c.port.w, b"\r\nNO CARRIER\r\n"),
    "+++ then ATH0": lambda c: (os.write(c.port.w, b"+++"), time.sleep(0.05), os.write(c.port.w, b"ATH0\r")),
    "the port fails": lambda c: setattr(c.port, "broken", True),
}


def ends():
    """Call after call, each way a call ends, some with packets still on their way: threads and files as before."""
    slowest = {}
    Call_ = [("transparent", w) for w in sorted(ENDS)] + [("standard", w) for w in sorted(ENDS)]
    base = None
    for i in range(CALLS):
        kind, why = Call_[i % len(Call_)]
        call = Call(kind)
        time.sleep(0.35 if kind == "standard" else 0.05)     # its flush takes 0.2 s
        for k in range(i % 4):
            os.write(call.port.w, b"u%d" % k if not PY2 else "u%d" % k)
            call.c.sendall(b"d")
        ENDS[why](call)
        slowest[why] = max(slowest.get(why, 0), call.over(why))
        del call
        if i == 7:
            gc.collect()
            base = threading.active_count(), fds()
    assert (threading.active_count(), fds()) == base, "left over: threads, files %s, were %s" % (
        (threading.active_count(), fds()), base)
    return base, slowest


def burst(kind):
    call = Call(kind)
    time.sleep(0.5)
    up = bytes(bytearray((i * 7 + (i >> 8)) & 0x7F | 0x80 for i in range(4096)))
    down = bytes(bytearray((i * 13 + (i >> 6)) & 0xFF for i in range(4096)))
    os.write(call.port.w, up)
    for i in range(0, 4096, 11):                # 373 packets: more than the queue's 128
        call.c.sendall(down[i:i + 11])
    assert call.recv(4096) == up, "%s: a 4 KB burst from the Saturn came out changed" % kind
    assert call.out(4096) == down, "%s: a 4 KB burst to the Saturn came out changed" % kind
    ENDS["NO CARRIER"](call)
    call.over("burst")


def idle(secs=5.0):
    call = Call("transparent")
    time.sleep(0.3)
    a = os.times()
    time.sleep(secs)
    b = os.times()
    ENDS["the helper hangs up"](call)
    call.over("idle")
    return (b[0] + b[1] - a[0] - a[1]) / secs * 100


who = "python %d.%d%s" % (sys.version_info[0], sys.version_info[1], ", DreamPi's own queues" if CONTROL else ", netlink.py's own fix" if OWN else "")
for hz in (60, 30, 20):
    for kind in ("transparent", "standard"):
        m, p, most = timing(kind, hz)
        print("%s: %s, %d/s each way: a round trip waits %.1f ms (median), %.1f (99.5%%), %.1f (most)" % (who, kind, hz, m, p, most))
        sys.stdout.flush()
        if not CONTROL:
            assert m < 2 and p < 15, "packets still wait"
        elif PY2:
            assert m > 5, "the control is quick: this machine cannot tell the two apart"
base, slowest = ends()
print("%s: %d calls, threads %d and files %d as after the first eight; the slowest end: %s" % (
    who, CALLS, base[0], base[1], ", ".join("%s %.2f s" % (k, slowest[k]) for k in sorted(slowest))))
for kind in ("transparent", "standard"):
    burst(kind)
print("%s: 4 KB each way at once, whole, both servers" % who)
print("%s: an idle call takes %.2f%% of a processor" % (who, idle()))
said = [s for s in lines.got if s.startswith("sbhelper: tunnel queues")]
assert bool(said) == (PY2 and not CONTROL and not OWN), said
print("OK")
