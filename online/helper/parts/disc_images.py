# ---- games: switchboard discs in the games folder, and loading one on a MiSTer ----

def _cue_track1(cue):
    """Track 01's file beside the cue if it is MODE1/2352, else None."""
    try:
        with open(cue, errors="replace") as f:
            text = f.read(65536)
    except OSError:
        return None
    m = re.search(r'FILE\s+"([^"]+)"[^\n]*\n\s*TRACK\s+0?1\s+MODE1/2352', text, re.I)
    return os.path.join(os.path.dirname(cue), m.group(1)) if m else None


def _iso_records(read, lba, size):
    raw = b"".join(read(lba + k) for k in range((size + SECTOR_USER - 1) // SECTOR_USER))[:size]
    i = 0
    while i < len(raw):
        n = raw[i]
        if n == 0:
            i = (i // SECTOR_USER + 1) * SECTOR_USER
            continue
        e = raw[i:i + n]
        if n < 34 or 33 + e[32] > n:
            return
        name = e[33:33 + e[32]].decode("ascii", "replace").split(";")[0].upper()
        yield name, struct.unpack("<I", e[2:6])[0], struct.unpack("<I", e[10:14])[0], bool(e[25] & 2)
        i += n


# The switchboard image on a disc: ours, then the old names (mkdisc.py FRONT, OLD_FRONT)
IMAGE_PATHS = (("AETHER", "SB.BIN"), ("XBAND", "XBAND.BIN"))


def image_blob(cue):
    """AETHER/SB.BIN's (else XBAND/XBAND.BIN's) bytes from a disc's Track 01, or None."""
    bin_path = _cue_track1(cue)
    if bin_path is None:
        return None
    try:
        with open(bin_path, "rb") as f:
            def read(lba):
                f.seek(lba * SECTOR + 16)
                return f.read(SECTOR_USER)
            pvd = read(16)
            if pvd[1:6] != b"CD001":
                return None
            root = (struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0])
            dirs = {r[0]: r for r in _iso_records(read, *root) if r[3]}
            fb = next((f for d, n in IMAGE_PATHS if d in dirs
                       for f in _iso_records(read, dirs[d][1], dirs[d][2]) if f[0] == n and not f[3]), None)
            if fb is None or fb[2] > 4 << 20:
                return None
            blob = b"".join(read(fb[1] + k) for k in range((fb[2] + SECTOR_USER - 1) // SECTOR_USER))[:fb[2]]
    except (OSError, struct.error, IndexError):
        return None
    return blob


def disc_id(data):
    """sbc_disc_id: zlib's CRC-32, 0 taken as 1 (0 is "unknown" on the wire)."""
    return zlib.crc32(data) & 0xFFFFFFFF or 1


def read_disc_ids(cue):
    """(match id, disc title, files id, whole id) from the image's payload (mkdisc.py), or None if it has none.
    The ids are the switchboard's own (main.c disc_ids): from the payload on, and the whole file."""
    blob = image_blob(cue)
    if blob is None:
        return None
    size = struct.calcsize(PAYLOAD_FMT)
    for magic in (b"FDP2", b"FDP3", b"FDP4", b"FDP5"):
        at = blob.find(magic)
        while at >= 0:
            extra = payload_extra(blob, at + size)
            if extra is not None and at + size + extra <= len(blob):
                v = struct.unpack(PAYLOAD_FMT, blob[at:at + size])
                match_id, lib, ip, fld = v[2], v[-3], v[-2], v[-1]
                if match_id and at + size + extra + sum(-(-n // 4) * 4 for n in (lib, ip, fld)) == len(blob):
                    return (match_id, v[6].split(b"\0", 1)[0].decode("ascii", "replace"), disc_id(blob[at:]),
                            disc_id(blob))
            at = blob.find(magic, at + 1)
    return None


def payload_extra(blob, end):
    """Bytes of mkdisc.py's payload past PAYLOAD_FMT (which ends at end): FDP3 a mailbox, FDP4 then the save, FDP5
    then the save's default (mkdisc.py's payload_extra is the same); None if it runs past the blob."""
    magic = blob[end - struct.calcsize(PAYLOAD_FMT):][:4]
    if magic == b"FDP5":
        if end + 24 > len(blob):
            return None
        return 24 + -(-struct.unpack(">H", blob[end + 22:end + 24])[0] // 4) * 4
    return {b"FDP2": 0, b"FDP3": 4, b"FDP4": 24}.get(magic)


def read_disc(cue):
    """(match id, disc title) from the payload mkdisc.py put in the image, or None if it has none."""
    got = read_disc_ids(cue)
    return got[:2] if got else None


def lobby_disc(cue):
    """The disc a game goes back to, by its IP.BIN's product number: 2 Aether's own, 1 the lobby disc (lobby/mkdisc.py),
    0 neither."""
    bin_path = _cue_track1(cue)
    try:
        with open(bin_path, "rb") as f:
            f.seek(16)
            ip = f.read(0x30)
    except (OSError, TypeError):
        return 0
    if ip[:16] != b"SEGA SEGASATURN ":
        return 0
    return 2 if ip[0x20:].startswith(AETHER_PRODUCT) else 1 if ip[0x20:].startswith(LOBBY_PRODUCT) else 0


