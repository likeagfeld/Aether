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

    A local stretch (loc; ROOM_ACTIVE): frames [x, y) are one source's own pad as its console played it at that run,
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


