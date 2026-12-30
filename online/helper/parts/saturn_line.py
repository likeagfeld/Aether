class SaturnLine:
    """The line to our own Saturn: a DreamPi's modem, a MiSTer, an emulator or an adapter. Only this part and SaturnCall
    know which; the rest asks here for its speed, round trip and kind, and hands over bytes. Who loads a disc is another
    matter: DiscLaunch, SaturnLoads."""

    def __init__(self):
        self.told_kind = CONN_UNKNOWN   # --connection: this helper's own word on how its Saturn is connected
        self.modem = ""                 # its modem's ATI0 text, as last said
        self.said_bps = 0               # its serial line, as our Saturn said it on this call (0: it did not)
        self.ms = 0                     # there and back, as it said on this call (0: it did not)
        self.keep_s = 0.0               # --keep-line: after LOADING or a return the call is kept this long (0: off)
        self.survives_reset = lambda: False     # the call stays up when our Saturn is reset (a MiSTer's does)
        # the Server's, while it runs:
        self.deliver = lambda data: False       # a classic game's bytes to our Saturn; whether they went out
        self.hangup = lambda: None              # its game sees carrier loss and redials
        self.drop = lambda why: None            # our Saturn was reset: end the call
        self.drain = lambda: None               # read what our Saturn sent that is still unread

    @property
    def bps(self):
        return self.said_bps or DTE_BPS

    @property
    def kind(self):
        """CONN_*, with CONN_FAST: --connection's word, else what its modem said."""
        kind = self.told_kind
        if not kind and self.modem:
            kind = (CONN_MODEM if self.modem != MISTER_MODEM else
                    CONN_MISTER if os.path.isdir(MISTER_CARD) else CONN_EMULATOR)
        return kind | (CONN_FAST if kind == CONN_MODEM and self.said_bps == 28800 else 0)

    def new_call(self):
        self.said_bps = self.ms = 0

    def heard(self, diag):
        """What our Saturn has said about its line on this call (a DteDiag)."""
        self.said_bps, self.modem, self.ms = diag.bps, diag.modem or self.modem, diag.rtt


