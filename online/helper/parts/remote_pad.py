class RemotePad:
    """--debug-remote: buttons our test rigs hold on our Saturn's own pad, so every console plays them."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.held = None                # --debug-remote: dict(bits, first, last, what, done) ORed into our pad's runs

    def hold(self, pad, fields, what):
        """--debug-remote in a game: `pad` (smpcpad.h bits) ORed into our Saturn's own pad for its next `fields` runs
        before the pad leaves this helper, so every console plays it; A+B+C+Start is our player's leave, as the hook's
        LEAD bit. The ctl answer."""
        f = self.ls.feed
        if not getattr(self.L, "debug_remote", False):
            return "error: the remote pad in a game needs --debug-remote"
        if f is None or not self.ls.active or self.ls.sid is None or self.ls.leaving.stop is not None or \
                self.ls.leaving.left:
            return "error: no lockstep game running for our Saturn"
        if self.ls.width == LS_TRANSPORT:
            return "error: this game's slot is its own protocol, not a pad"
        if self.ls.seat is None:
            return "error: our Saturn plays no seat (a watcher)"
        bits = pad & 0xFF if self.ls.width == 1 else (pad & 0xFF) << 8 | pad >> 8 & 0xFF     # R L D U St A C B first
        if self.ls.width == 4:
            bits <<= 16                 # the button word, then the stick (none)
        first = f.run + 1
        if fields <= 0:
            self.held = None
            return "ok %s: nothing held" % what
        self.held = dict(bits=bits, first=first, last=first + fields - 1, what=what, done=[])
        log.info("lockstep %08X: ctl %s: our seat %d's pad ORs %0*X on runs %d-%d", self.ls.sid, what, self.ls.seat + 1,
                 2 * self.ls.width, bits, first, first + fields - 1)
        return "ok %s: our seat %d, runs %d-%d" % (what, self.ls.seat + 1, first, first + fields - 1)

    def add_to(self, new):
        c, f, now = self.held, self.ls.feed, self.L.clock()
        leave = LS_LEAVE_PAD[self.ls.width]
        sync = LS_SYNC[self.ls.width]
        out = []
        for fr, pad in new:
            r = fr - f.delay
            if c["first"] <= r <= c["last"] and pad != sync:
                if c["bits"] & leave == leave:
                    if not f.leaving:
                        f.leaving, f.leave_t = True, now
                        log.info("lockstep: our player pressed A+B+C+Start at run %d: leaving the game (ctl)", r)
                    pad = 0
                else:
                    pad |= c["bits"]
                c["done"].append(r)
            out.append((fr, pad))
        if c["bits"] & leave == leave and f.leaving:
            f.leave_down = f.run < c["last"]
        if f.run >= c["last"]:
            d = c["done"]
            log.info("lockstep %08X: ctl %s: done, on runs %s", self.ls.sid, c["what"],
                     "%d-%d (%d)" % (d[0], d[-1], len(d)) if d else "none")
            self.held = None
        return out


