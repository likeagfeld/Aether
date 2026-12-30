class KeepBytes:
    """--debug-keep-line-bytes: our Saturn's bytes during one keep-line wait; a log line per KEEP_BYTES_WIN_S."""

    def __init__(self, t0, returning, now):
        self.t0, self.pre = t0, "return: " if returning else ""
        self.n, self.first, self.last = 0, now, now
        self.tail, self.a5 = b"", False         # an A5 A5 run seen
        self.shown = 0
        self.line = None                        # [when, its bytes, those shown]

    def add(self, data, now):
        self.n += len(data)
        self.last = now
        if not self.a5:
            self.a5 = b"\xA5\xA5" in self.tail + data
            self.tail = data[-1:]
        if self.due(now) == 0.0:
            self.flush()
        if self.line is None:
            self.line = [now, 0, bytearray()]
        line = self.line
        line[1] += len(data)
        take = data[:max(0, min(KEEP_BYTES_LINE - len(line[2]), KEEP_BYTES_MAX - self.shown))]
        line[2] += take
        self.shown += len(take)

    def due(self, now):
        """How long until its line is to be written, or None."""
        return max(0.0, self.line[0] + KEEP_BYTES_WIN_S - now) if self.line else None

    def flush(self):
        line, self.line = self.line, None
        if line and line[2]:
            more = line[1] - len(line[2])
            log.info("keep-line bytes: %s+%.2f s: %d bytes: %s%s", self.pre, line[0] - self.t0, line[1],
                     " ".join("%02X" % b for b in line[2]), " ... (+%d)" % more if more else "")
            if self.shown >= KEEP_BYTES_MAX:
                log.info("keep-line bytes: %s%d bytes shown: the rest of this wait is counted, not shown", self.pre,
                         self.shown)

    def end(self, how):
        self.flush()
        log.info("keep-line bytes: %swait over (%s): %d bytes, first +%.2f s, last +%.2f s, %s%s", self.pre, how,
                 self.n, self.first - self.t0, self.last - self.t0,
                 "an A5 A5 run seen" if self.a5 else "no A5 A5 run",
                 "; ... %d more bytes not shown" % (self.n - self.shown) if self.n > self.shown else "")


