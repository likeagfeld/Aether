"""Room for a WiFi adapter's file on the discs with a HOOK.BIN: right behind it, as big as it is, and no record names it (tools/mkdisc.py
--adapter fills it). A module of its own: a disc's patch step without a HOOK.BIN has nothing to do with it (tools/pins.py)."""


def args(ap):
    ap.add_argument("--adapter", action="store_true", help="leave room behind HOOK.BIN for the WiFi adapter's (mkdisc.py --adapter)")


def leave(a, disc, hook_file):
    """With --adapter: from here on disc.append puts zeros behind hook_file, as many as it has. Without: nothing."""
    append = disc.append

    def with_room(data):
        lba = append(data)
        if data is hook_file:
            append(bytes(len(hook_file)))
        return lba

    if a.adapter:
        disc.append = with_room
