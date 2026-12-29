"""Another room program in an online disc a player already has, without the retail image (mkdisc.py --room).

  mkdisc.py --room NEW.BIN DISC.cue OUTDIR

NEW.BIN is a bare room program (sb/build/switchboard.bin). DISC.cue is a finished lockstep disc on our own boot chain.
OUTDIR gets the same disc under the same file names, equal to one built with NEW.BIN from the start; the source is never
written. The audio tracks are linked or copied, and out.desc copied when there is one (no file moves on the disc).

AETHER/SB.BIN on such a disc is the room program, zero-filled to a multiple of 4, then the game's own data (mkdisc.py's
payload: FDP3-FDP5, its mailbox and save, the blocks of a disc that has some, and the 28-byte AOF1 block, which ends
the file). The room area runs from
SB.BIN's first sector to COVER.BIN's; past SB.BIN's end it is zeros. The update writes the area, SB.BIN's size in its
folder record and, on a disc that has one, the stamp; nothing else.

The blocks: lib_size (the first of the payload's three lengths) bytes before AOF1, one behind the other, each big-endian
with a head of 16 bytes: its mark, the disc's match id, its length in bytes with the head (a multiple of 4), and a check
for the room program that reads it. An update keeps them unread: here only the lengths and the match ids must be right. A
room program that knows such blocks says so with READER; no other is put on a disc that has some.

The build id: the payload's last direct-call slot (bytes 168-191 from its FDPn magic) holds "BODY", the 16 bytes of
body_md5 as the disc was built, and 4 zeros (reserved). A lockstep disc has no direct calls and the room program reads
only the slots n_direct counts, so it passes the field by; the CRC a disc sends of its game data differs per build. The
id goes through an update as it is, and a disc that no longer matches it is refused; one with no id is not checked.

The stamp: 64 bytes at user-data byte 1024 of sector 16 (the volume descriptor's application use area; byte 38672 of
Track 01's file), the disc's ids for one sector read. Big-endian:
   0  4  "AOID"                      16  4  the second CRC the disc sends: all of SB.BIN
   4  2  version, 1                  20  4  room_id
   6  2  60, the bytes byte 60 sums  24 16  body_md5, raw
   8  4  the match id                40 20  zeros
  12  4  the first CRC the disc      60  4  zlib's CRC-32 of bytes 0-59
         sends: SB.BIN's game data
Both CRCs are sbc.c sbc_disc_id's: zlib's CRC-32, with 0 sent as 1 (room_id and byte 60 have no such rule). An update
writes it anew; parse_stamp says how to read one. A disc whose stamp is not its own ids is refused, and one with 64
zeros there gets none.

Exit codes: 0 written; 1 refused, with one line why and nothing written; 3 (SAME) the disc already has this program,
nothing written."""

import hashlib
import shutil
import struct
import zlib
from collections import namedtuple
from pathlib import Path

import mkdisc
from mkdisc import COVER_SIZE, SECTOR, USER, Track, link_or_copy, mode1_sector, parse_cue

SAME = 3
BSS_AT, BSS = 0x2C, 0x06080000          # crt0.S's __bss_start word, and switchboard.ld's: the other programs' differ
HEAD = struct.calcsize(mkdisc.PAYLOAD_FMT)

READER = b"ADBLKRD1"                    # in a room program that walks the blocks
NEWER = "this disc was made by a newer version: update the Aether Card Manager, then update the disc"

ID_AT, ID_TAG, ID_SIZE = 168, b"BODY", 24
STAMP_LBA, STAMP_AT, STAMP_SIZE, STAMP_FMT = 16, 1024, 64, ">4sHHIIII16s20x"
STAMP_NAMES = ("tag", "version", "length", "match id", "game data CRC", "whole CRC", "room program id", "body md5")

Ids = namedtuple("Ids", "match_id data_crc whole_crc room_id body_md5")
Room = namedtuple("Room", "lba area rec_sector rec_off program data")


def pad4(b):
    return b + bytes(-len(b) % 4)


def _payload(blob, own):
    """The offset of mkdisc.py's payload when exactly one reaches the end of blob, else None; own: only one whose last
    block is AOF1 and that carries no copies (what stands in the library's place: read_room looks)."""
    found = []
    for magic in (b"FDP2", b"FDP3", b"FDP4", b"FDP5"):
        at = blob.find(magic)
        while at >= 0:
            if at % 4 == 0 and at + HEAD <= len(blob):
                extra = mkdisc.payload_extra(blob, at + HEAD)
                match_id = struct.unpack_from(">I", blob, at + 8)[0]
                sizes = struct.unpack_from(">3I", blob, at + HEAD - 12)      # library, IP, launcher or AOF1
                ends = extra is not None and at + HEAD + extra + sum(-(-n // 4) * 4 for n in sizes) == len(blob)
                ours = sizes[1:] == (0, mkdisc.FILES_SIZE) and blob[-mkdisc.FILES_SIZE:][:4] == b"AOF1"
                if match_id and ends and (ours or not own):
                    found.append(at)
            at = blob.find(magic, at + 1)
    return found[0] if len(found) == 1 else None


def blocks(data):
    """The marks of the blocks in a disc's game data (Room.data), [] for none; SystemExit when their lengths do not add up
    or one is for another match id."""
    size, match_id = struct.unpack_from(">I", data, HEAD - 12)[0], data[8:12]
    at, end, marks = len(data) - mkdisc.FILES_SIZE - size, len(data) - mkdisc.FILES_SIZE, []
    if size % 4:
        raise SystemExit(NEWER)
    while at < end:
        n = struct.unpack_from(">I", data, at + 8)[0] if at + 16 <= end else 0
        if n < 16 or n % 4 or n > end - at:
            raise SystemExit(NEWER)
        if data[at + 4:at + 8] != match_id:
            raise SystemExit("a part of the disc's own game data is another game's: make it again from the game's own disc")
        marks.append(bytes(data[at:at + 4]))
        at += n
    return marks


def _entries(track, lba, size):
    """{name: record} of a directory that lies inside the track."""
    if not 0 < size <= len(track.data) or (lba + -(-size // USER)) * SECTOR > len(track.data):
        raise ValueError("a directory lies outside Track 01")
    return {r[1].upper(): r for r in mkdisc.records(track, lba, size)}


def _bytes(track, rec):
    if (rec[2] + -(-rec[3] // USER)) * SECTOR > len(track.data):
        raise ValueError("%s lies outside Track 01" % rec[1])
    return track.extent(rec[2], rec[3])


def _old_kind(track, root):
    """Why a disc with no AETHER.DSC is refused: what the image it does have says."""
    for folder, name in ((mkdisc.FRONT, mkdisc.IMAGE), (mkdisc.OLD_FRONT, mkdisc.OLD_IMAGE)):
        image = _entries(track, *root[folder][2:4]).get(name) if folder in root and root[folder][4] else None
        blob = _bytes(track, image) if image else b""
        at = _payload(blob, False)
        if at is not None:
            return "a relay disc: only lockstep discs can take a new room program" if blob[at:at + 4] == b"FDP2" else \
                "on the old boot chain: make it again from the game's own disc"
    return "not one of our online discs: no %s" % mkdisc.DESC_NAME


def read_room(track):
    """The room program and game data of a finished lockstep disc of ours; SystemExit saying why it is not one."""
    try:
        if track.user(16)[:6] != b"\x01CD001":
            raise ValueError("Track 01 is not ISO 9660 in 2352-byte sectors")
        root = _entries(track, *mkdisc.root_of(track))
        if mkdisc.DESC_NAME not in root:
            raise SystemExit(_old_kind(track, root))
        desc = mkdisc.desc_parse(_bytes(track, root[mkdisc.DESC_NAME]))
        folder, cover = root.get(mkdisc.FRONT), root.get("COVER.BIN")
        image = _entries(track, *folder[2:4]).get(mkdisc.IMAGE) if folder and folder[4] else None
        if image is None or cover is None or cover[3] != COVER_SIZE:
            raise ValueError("no %s/%s or no COVER.BIN" % (mkdisc.FRONT, mkdisc.IMAGE))
        lba, area = image[2], (cover[2] - image[2]) * USER
        if not 0 < image[3] <= area or (cover[2] + COVER_SIZE // USER) * SECTOR > len(track.data):
            raise ValueError("%s is not in the space before COVER.BIN" % mkdisc.IMAGE)
        for path, (at, size) in mkdisc.iso_extents(track.data)[0].items():
            if path not in (mkdisc.FRONT + "/" + mkdisc.IMAGE, "COVER.BIN") and \
                    at < cover[2] + COVER_SIZE // USER and at + max(1, -(-size // USER)) > lba:
                raise ValueError("%s shares the room program's space" % path)
        blob = _bytes(track, image)
    except (ValueError, IndexError, TypeError, struct.error) as e:
        raise SystemExit("not one of our online discs: %s" % e)
    at = _payload(blob, True)
    ip = root.get(desc["ip"].upper())
    if at is None or ip is None or struct.unpack(">6I", blob[-24:]) != (ip[2], ip[3], 0, 0, 0, 0):
        raise SystemExit("the disc's own game data cannot be read at the end of %s/%s" % (mkdisc.FRONT, mkdisc.IMAGE))
    if blob[at:at + 4] == b"FDP2":
        raise SystemExit("the disc's own game data has no mailbox: not a lockstep disc")
    blocks(blob[at:])
    return Room(lba, area, image[5], image[6], blob[:at], blob[at:])


def check_program(blob):
    """SystemExit unless blob looks like a bare room program: crt0's bss word is the switchboard's (the lobby's, the
    link test's and the loader's differ), it holds the names of the game data it reads (FDP5, AOF1), and no disc's data
    follows it. No version or signature is in the file: whether it is a released one needs the feed's list."""
    if _payload(blob, False) is not None:
        raise SystemExit("not a bare room program: a disc's game data follows it (take sb/build/switchboard.bin)")
    if blob[BSS_AT:BSS_AT + 4] != struct.pack(">I", BSS) or b"FDP5" not in blob or b"AOF1" not in blob:
        raise SystemExit("not a room program (sb/build/switchboard.bin)")


def _size_field(sector, off, size):
    sec = bytearray(sector)
    sec[off + 10:off + 18] = struct.pack("<I", size) + struct.pack(">I", size)
    return bytes(sec)


def _with_stamp(sector, field):
    return sector[:STAMP_AT] + field + sector[STAMP_AT + STAMP_SIZE:]


def program_id(program):
    """zlib's CRC-32 of a room program, zero-filled to a multiple of 4 as mkdisc.py puts it on a disc (switchboard.ld
    makes that length itself, so for a built program this is the file's own CRC-32)."""
    return zlib.crc32(pad4(program))


def room_id(track):
    """Which room program a disc has: CRC-32 (zlib: polynomial EDB88320, start and final XOR FFFFFFFF) of the bytes of
    AETHER/SB.BIN from the first up to, not including, the magic (FDP3, FDP4 or FDP5) of the game's data. That data is
    the one payload that starts at a multiple of 4 and whose lengths end it, AOF1 block included, at SB.BIN's end."""
    return program_id(read_room(track).program)


def body_md5(track):
    """MD5, lower-case hex, of the disc but for its room program: all of Track 01's raw 2352-byte sectors in order, with
      1. every sector from AETHER/SB.BIN's first up to COVER.BIN's last (the room area and the 26-sector cover slot
         after it) replaced by mode1_sector(lba, 2048 zeros);
      2. the sector of the AETHER folder that holds SB.BIN's record replaced by mode1_sector(lba, its user data with
         that record's 8 bytes of data length, offset 10 (little then big endian), as zeros);
      3. sector 16 replaced by mode1_sector(16, its user data with bytes 1024-1087, the stamp's place, as zeros), on
         every disc, stamped or not.
    lba counts from Track 01's first sector. mode1_sector is the whole sector: sync, header (MSF of lba + 150, mode 1),
    data, EDC, 8 zero bytes, ECC; so nothing stored in those sectors counts but the other user data of 2 and 3.
    The game's data lies in the area: it is not in this sum, nor in room_id (data_md5 is its own)."""
    room, h, at = read_room(track), hashlib.md5(), 0
    masked = {room.lba + k: mode1_sector(room.lba + k, bytes(USER)) for k in range((room.area + COVER_SIZE) // USER)}
    masked[room.rec_sector] = mode1_sector(room.rec_sector, _size_field(track.user(room.rec_sector), room.rec_off, 0))
    masked[STAMP_LBA] = mode1_sector(STAMP_LBA, _with_stamp(track.user(STAMP_LBA), bytes(STAMP_SIZE)))
    data = memoryview(track.data)
    for lba in sorted(masked):
        h.update(data[at * SECTOR:lba * SECTOR])
        h.update(masked[lba])
        at = lba + 1
    h.update(data[at * SECTOR:])
    return h.hexdigest()


def data_md5(track):
    """MD5, lower-case hex, of the game's own data: SB.BIN's bytes from where room_id's end to the file's end."""
    return hashlib.md5(read_room(track).data).hexdigest()


def build_id(data):
    """The body_md5 a disc's game data says it was built with, or None."""
    field = data[ID_AT:ID_AT + ID_SIZE]
    return field[4:20].hex() if field[:4] == ID_TAG else None


def read_stamp(track):
    """The 64 bytes at the stamp's place, or None when they are zeros."""
    field = track.user(STAMP_LBA)[STAMP_AT:STAMP_AT + STAMP_SIZE]
    return field if any(field) else None


def parse_stamp(field):
    """The Ids in a stamp's 64 bytes (body_md5 as lower-case hex), or None: what the ids are is unknown. None for each of
      - fewer than 64 bytes, or no stamp (64 zeros);
      - bytes 0-3 other than "AOID"; a version other than 1; a length other than 60;
      - bytes 60-63 other than zlib's CRC-32 of bytes 0-59;
      - a match id or a sent CRC of 0, which no disc has.
    Every reader (the menu, the Card Manager) must take all of these the same way, as a disc whose ids it does not know:
    never as ids of 0, never some of the fields. Bytes 40-59 are not looked at (zeros today). A good stamp is what the
    disc said of itself when it was written; only check_disc compares it with the disc."""
    if len(field) != STAMP_SIZE or struct.unpack_from(">4sHH", field) != (b"AOID", 1, 60) or \
            struct.unpack_from(">I", field, 60)[0] != zlib.crc32(field[:60]):
        return None
    ids = struct.unpack_from(">4I16s", field, 8)
    return Ids(*ids[:4], ids[4].hex()) if all(ids[:3]) else None


def make_stamp(room, body):
    """The stamp of a disc with this Room and body_md5."""
    crc = [zlib.crc32(b) or 1 for b in (room.data, room.program + room.data)]
    field = struct.pack(STAMP_FMT, b"AOID", 1, 60, struct.unpack_from(">I", room.data, 8)[0], *crc,
                        program_id(room.program), bytes.fromhex(body))
    return field + struct.pack(">I", zlib.crc32(field))


def write_ids(track):
    """The build id and the stamp of a newly built disc, in track's memory; its body_md5. After the last other write to
    Track 01. SystemExit when the stamp's place is not empty."""
    if read_stamp(track):
        raise SystemExit("sector 16 has data at bytes 1024-1087, the ids' place: nothing written")
    room, body = read_room(track), body_md5(track)
    field = ID_TAG + bytes.fromhex(body)
    at = len(room.program) + ID_AT
    blob = bytearray(room.program + room.data)
    blob[at:at + ID_SIZE] = field.ljust(ID_SIZE, b"\0")
    blob += bytes(-len(blob) % USER)
    for k in range(at // USER, (at + ID_SIZE - 1) // USER + 1):
        track.write_user(room.lba + k, bytes(blob[k * USER:(k + 1) * USER]))
    track.write_user(STAMP_LBA, _with_stamp(track.user(STAMP_LBA), make_stamp(read_room(track), body)))
    return body


def check_disc(track):
    """(body_md5, whether a build id was there to check it with); SystemExit when the build id or the stamp is not the
    disc's own."""
    room, body, field = read_room(track), body_md5(track), read_stamp(track)
    want = build_id(room.data)
    if want not in (None, body):
        raise SystemExit("this disc was changed outside its room program since it was built (body md5 %s, built as "
                         "%s): make it again from the game's own disc" % (body, want))
    own = make_stamp(room, body)
    if field not in (None, own):
        got, now = (struct.unpack_from(STAMP_FMT, f) for f in (field, own))
        wrong = [n for n, a, b in zip(STAMP_NAMES, got, now) if a != b]
        raise SystemExit("the ids in sector 16 are not this disc's (%s): it was changed by hand, or an update was cut "
                         "off; make it again from the game's own disc" % (
                             ", ".join(wrong) or "reserved bytes or checksum"))
    return body, want is not None


def put_program(track, program):
    """program in place of the disc's, in track's memory, and the stamp of a disc that has one, with the body_md5 in it:
    check_disc first. SystemExit, with track as it was, when it cannot be."""
    room, blob = read_room(track), pad4(program)
    if blocks(room.data) and READER not in program:             # it would find no game data
        raise SystemExit("this disc needs a newer room program: this one does not read all of its game data")
    blob += room.data
    if len(blob) > room.area:
        raise SystemExit("the room program is too big for this disc: %d bytes with the game's data, room for %d" % (
            len(blob), room.area))
    stamp = read_stamp(track)
    for lba in [STAMP_LBA] * bool(stamp) + [room.rec_sector] + list(range(room.lba, room.lba + room.area // USER)):
        if mode1_sector(lba, track.user(lba)) != track.data[lba * SECTOR:(lba + 1) * SECTOR]:
            raise SystemExit("sector %d is damaged (its EDC/ECC does not match its data); nothing changed" % lba)
    size, blob = len(blob), blob + bytes(room.area - len(blob))
    for k in range(room.area // USER):
        track.write_user(room.lba + k, blob[k * USER:(k + 1) * USER])
    track.write_user(room.rec_sector, _size_field(track.user(room.rec_sector), room.rec_off, size))
    if stamp:
        new = make_stamp(read_room(track), stamp[24:40].hex())
        track.write_user(STAMP_LBA, _with_stamp(track.user(STAMP_LBA), new))


def update(program_file, cue, outdir):
    """The command (see above); returns its exit code."""
    program = Path(program_file).read_bytes()
    check_program(program)
    cue, out = Path(cue).resolve(), Path(outdir)
    if mkdisc.needs_split(cue):
        raise SystemExit("%s keeps every track in one file; split it first (one .bin per track)" % cue.name)
    files = parse_cue(cue)
    track = Track(cue.parent / files[0])
    old = read_room(track)
    body, checked = check_disc(track)
    if pad4(program) == old.program:
        print("same     the disc already has this room program (%08X); nothing written" % room_id(track))
        return SAME
    put_program(track, program)
    for name in (files[0], cue.name):
        if (out / name).exists():
            raise SystemExit("%s already exists; pick another OUTDIR" % (out / name))

    out.mkdir(parents=True, exist_ok=True)
    (out / files[0]).write_bytes(track.data)
    for f in files[1:]:
        if not (out / f).exists():
            link_or_copy(cue.parent / f, out / f)
    if (cue.parent / "out.desc").is_file():
        shutil.copyfile(str(cue.parent / "out.desc"), str(out / "out.desc"))
    shutil.copyfile(str(cue), str(out / cue.name))
    check = Track(out / files[0])
    new = read_room(check)
    assert (new.program, new.data) == (pad4(program), old.data), "verify failed"
    assert check_disc(check) == (body, checked), "verify failed (ids)"
    print("room     %08X %d bytes -> %08X %d bytes, %d of %d free" % (
        program_id(old.program), len(old.program), room_id(check), len(new.program),
        new.area - len(new.program) - len(new.data), new.area))
    print("data     %d bytes kept, md5 %s" % (len(new.data), data_md5(check)))
    print("body     md5 %s, %s" % (body, "as the disc was built" if checked else
                                   "not checked: the disc has no build id"))
    print("ids      %s" % ("written anew in sector 16" if read_stamp(check) else "none in sector 16, none written"))
    print("wrote    %s" % (out / cue.name))
    print("track01  md5 %s" % hashlib.md5(check.data).hexdigest())
    return 0
