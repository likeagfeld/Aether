#!/usr/bin/env python3
"""A linked helper that misbehaves, against ONE live helper of ours (never anyone else's: every datagram to another
address is dropped here). It links through sbhelper's own Links (a real key exchange and session), then sends rooms
its Rooms would never send. Prints one JSON line per case: the victim's page before and after, and whether it answers.

  python3 hostile_peer.py --victim 10.0.0.22:21003 --page 10.0.0.22:21004 [--pid N] [--room 96] a b c d

  a  a room that names us host and the victim a member, with a loading start
  b  the victim's own room id, us as host, a far higher version
  c  300 rooms with different ids
  d  a room the victim joined from its page (we host it for real), then sent with phase byte 0x7F
"""

import argparse
import importlib.util
import json
import os
import select
import struct
import sys
import tempfile
import time
import urllib.request

TYPE_CHECKING = False
if TYPE_CHECKING:                   # helper/check_names.py
    import sbhelper

HERE = os.path.dirname(os.path.abspath(__file__))
BOMBERMAN = 0x3C247F6C


class OnlyTo:
    """The UDP socket, sending to one address only."""

    def __init__(self, sock, addr):
        self.sock, self.addr, self.dropped = sock, addr, 0

    def sendto(self, data, addr):
        if (addr[0], addr[1]) != self.addr:
            self.dropped += 1
            return len(data)
        return self.sock.sendto(data, addr)

    def __getattr__(self, k):
        return getattr(self.sock, k)


class NoMatchmaker:
    def __getattr__(self, k):
        def off(*_):
            raise OSError("no matchmaker in this test")
        return off


class Hostile:
    def __init__(self, a):
        spec = importlib.util.spec_from_file_location("sbhelper", a.helper)
        self.sb = sb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sb)
        ip, port = a.victim.rsplit(":", 1)
        self.victim, self.page, self.pid = (ip, int(port)), a.page, a.pid
        self.dir = tempfile.mkdtemp(prefix="hostile-")
        L = sb.Links(port=0, room=a.room, matchmaker=NoMatchmaker(), stun=("127.0.0.1", 9),
                              state_file=os.path.join(self.dir, "state.json"), lobby=True)
        self.L = L  # type: sbhelper.Links
        L.udp = OnlyTo(L.udp, self.victim)
        L.lobby.lan_addr, L.lobby.lan_ports = ip, [int(port)]
        L.presence.here = L.presence.ever_here = True
        L.presence.touch_counts, L.presence.absent_since = False, None
        L.set_local(name="HOSTILE", where=sb.W_SWITCHBOARD)
        L.lobby.join()
        self.p = None
        self.used = []

    def pump(self, secs):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            r, _, _ = select.select([self.L.udp.sock, self.L.wake_r], [], [], 0.05)
            for s in r:
                self.L.on_readable(self.L.wake_r if s is self.L.wake_r else self.L.udp)
            self.L.tick()

    def link(self, wait=40):
        end = time.monotonic() + wait
        while time.monotonic() < end:
            self.pump(0.5)
            for p in self.L.peers.values():
                if p.addr == self.victim and p.state == "linked" and p.sess is not None:
                    self.p = p
                    return True
        return False

    def state(self):
        """The victim's page, as its player's browser reads it."""
        out = dict(alive=None, page=None)
        if self.pid:
            try:
                os.kill(self.pid, 0)
                out["alive"] = True
            except OSError:
                out["alive"] = False
        t0 = time.monotonic()
        try:
            req = urllib.request.Request("http://%s/api/state" % self.page, headers={"X-Switchboard": "1"})
            s = json.loads(urllib.request.urlopen(req, timeout=5).read())["state"]
        except Exception as e:
            out["page"] = "no answer in %.1f s (%s)" % (time.monotonic() - t0, type(e).__name__)
            return out
        r = s.get("room")
        out.update(page="ok", ms=round((time.monotonic() - t0) * 1000), where=s.get("where"),
                   status=s["me"].get("status"), rooms_listed=len(s.get("rooms") or []),
                   room=r and dict(id=r["id"], host=r["host"]["name"], phase=r["phase"],
                                   members=[x["name"] for x in r["seats"] if "name" in x]))
        return out

    def do(self, body):
        req = urllib.request.Request("http://%s/api/do" % self.page, data=json.dumps(body).encode(),
                                     headers={"X-Switchboard": "1", "Content-Type": "application/json"})
        try:
            return json.loads(urllib.request.urlopen(req, timeout=5).read())
        except Exception as e:
            return dict(ok=False, error=str(e))

    def room(self, rid, ver=1, members=None, phase=0, start=False, closed=False):
        sb, me, now = self.sb, self.L.hid, self.L.clock()
        r = sb.Room(rid, me, now)
        r.ver, r.phase, r.closed = ver, phase, closed
        r.members = members or [me]
        r.names = {h: ("HOSTILE" if h == me else "VICTIM") for h in r.members}
        r.seats = [(h, 0) for h in r.members] + [None] * (sb.ROOM_SEATS_MAX - len(r.members))
        if start:
            r.game, r.title, r.stamp, r.playing = BOMBERMAN, "SATURN BOMBERMAN", 1, True
            r.start = dict(stamp=1, sid=rid, game=BOMBERMAN, kind=sb.K_LOCKSTEP, delay=6, pad=0, lshost=me,
                           plays=list(r.members), watchers=[], go=False)
        return sb.room_pack(r, now)

    def send(self, body, secs=0.0, every=1.0):
        end = time.monotonic() + secs
        while True:
            self.L._send(self.sb.D_ROOM, body, self.p)
            if time.monotonic() >= end:
                return
            self.pump(every)

    def release(self):
        """Close what we sent, so the next case starts from the victim's own state."""
        for rid, ver in self.used:
            self.send(self.room(rid, ver=ver + 50, closed=True))
        self.used = []
        self.pump(2)

    def case_a(self):
        rid = struct.unpack(">I", os.urandom(4))[0] | 1
        self.used.append((rid, 1))
        self.send(self.room(rid, members=[self.L.hid, self.p.hid], phase=self.sb.PH_LOADING, start=True), secs=8)
        return dict(sent="room %08x, host us, member the victim, loading start" % rid)

    def case_b(self, before):
        if not before.get("room"):
            return dict(skipped="the victim is in no room")
        rid = int(before["room"]["id"], 16)
        old = self.L.rooms.by_id.get(rid)
        ver = (old.ver if old else 0) + 1000
        self.used.append((rid, ver))
        self.send(self.room(rid, ver=ver, members=[self.L.hid, self.p.hid]), secs=6)
        return dict(sent="room %08x (the victim's), host us, version %d" % (rid, ver))

    def case_c(self):
        for i in range(300):
            rid = 0x50000001 + 2 * i
            self.used.append((rid, 1))
            self.send(self.room(rid))
            if i % 20 == 19:
                self.pump(0.1)
        self.pump(3)
        slow = []
        for _ in range(10):
            s = self.state()
            slow.append(s.get("ms") if s["page"] == "ok" else None)
            self.pump(1)
        return dict(sent="300 rooms", page_ms=slow)

    def case_d(self):
        R = self.L.rooms
        R.create()
        rid = R.mine
        self.pump(3)
        joined = self.do(dict(op="join", room="%08x" % rid))
        end = time.monotonic() + 15
        while time.monotonic() < end and self.p.hid not in R.by_id[rid].members:
            self.pump(0.5)
        r = R.by_id[rid]
        if self.p.hid not in r.members:
            return dict(skipped="the victim did not join our room", join=joined)
        polls = []
        body = self.room(rid, ver=r.ver + 9, members=list(r.members), phase=0x7F)
        for _ in range(10):
            self.L._send(self.sb.D_ROOM, body, self.p)
            self.pump(1)
            polls.append(self.state()["page"])
        R.leave()
        self.pump(2)
        return dict(sent="room %08x (joined from the victim's page), phase 0x7F" % rid, page_polls=polls)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--victim", required=True, help="our helper's UDP address, ip:port")
    ap.add_argument("--page", required=True, help="its page, ip:port")
    ap.add_argument("--pid", type=int, help="its process, when it runs on this machine")
    ap.add_argument("--room", default="96", help="the matchmaker room both are in (never used: no matchmaker here)")
    ap.add_argument("--helper", default=os.path.join(HERE, "..", "helper", "sbhelper.py"), help="our own link code")
    ap.add_argument("cases", nargs="+", choices=("a", "b", "c", "d"))
    a = ap.parse_args()
    h = Hostile(a)
    if not h.link():
        print(json.dumps(dict(error="no link to %s" % a.victim)))
        return 1
    print(json.dumps(dict(linked=h.p.label(), us=h.L.hid.hex())), flush=True)
    for c in a.cases:
        before = h.state()
        did = h.case_b(before) if c == "b" else getattr(h, "case_" + c)()
        after = h.state()
        h.release()
        print(json.dumps(dict(case=c, did=did, before=before, after=after, settled=h.state())), flush=True)
    h.L._bye(h.p)
    print(json.dumps(dict(dropped_to_other_addresses=h.L.udp.dropped)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
