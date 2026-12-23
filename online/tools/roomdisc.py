"""Another room program in an online disc a player already has, without the retail image (mkdisc.py --room).

  mkdisc.py --room NEW.BIN DISC.cue OUTDIR

NEW.BIN is a bare room program (sb/build/switchboard.bin). DISC.cue is a finished lockstep disc on our own boot chain.
OUTDIR gets the same disc under the same file names, equal to one built with NEW.BIN from the start; the source is never
written. The audio tracks are linked or copied, and out.desc copied when there is one (no file moves on the disc).

AETHER/SB.BIN on such a disc is the room program, zero-filled to a multiple of 4, then the game's own data (mkdisc.py's
payload: FDP3-FDP5, its mailbox and save, and the 28-byte AOF1 block, which ends the file). The room area runs from
SB.BIN's first sector to COVER.BIN's; past SB.BIN's end it is zeros. The update writes the area and SB.BIN's size in its
folder record, nothing else.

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

Room = namedtuple("Room", "lba area rec_sector rec_off program data")


def pad4(b):
    return b + bytes(-len(b) % 4)


def _payload(blob, own):
    """The offset of mkdisc.py's payload when exactly one reaches the end of blob, else None; own: only one whose last
    block is AOF1 and that carries no copies."""
    found = []
    for magic in (b"FDP2", b"FDP3", b"FDP4", b"FDP5"):
        at = blob.find(magic)
        while at >= 0:
            if at % 4 == 0 and at + HEAD <= len(blob):
                extra = mkdisc.payload_extra(blob, at + HEAD)
                match_id = struct.unpack_from(">I", blob, at + 8)[0]
                sizes = struct.unpack_from(">3I", blob, at + HEAD - 12)      # library, IP, launcher or AOF1
                ends = extra is not None and at + HEAD + extra + sum(-(-n // 4) * 4 for n in sizes) == len(blob)
                ours = sizes == (0, 0, mkdisc.FILES_SIZE) and blob[-mkdisc.FILES_SIZE:][:4] == b"AOF1"
                if match_id and ends and (ours or not own):
                    found.append(at)
            at = blob.find(magic, at + 1)
    return found[0] if len(found) == 1 else None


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
         that record's 8 bytes of data length, offset 10 (little then big endian), as zeros).
    lba counts from Track 01's first sector. mode1_sector is the whole sector: sync, header (MSF of lba + 150, mode 1),
    data, EDC, 8 zero bytes, ECC; so nothing stored in those sectors counts but the folder sector's other user data.
    The game's data lies in the area: it is not in this sum, nor in room_id (data_md5 is its own)."""
    room, h, at = read_room(track), hashlib.md5(), 0
    masked = {room.lba + k: mode1_sector(room.lba + k, bytes(USER)) for k in range((room.area + COVER_SIZE) // USER)}
    masked[room.rec_sector] = mode1_sector(room.rec_sector, _size_field(track.user(room.rec_sector), room.rec_off, 0))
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


def put_program(track, program):
    """program in place of the disc's, in track's memory; SystemExit, with track as it was, when it cannot be."""
    room, blob = read_room(track), pad4(program)
    blob += room.data
    if len(blob) > room.area:
        raise SystemExit("the room program is too big for this disc: %d bytes with the game's data, room for %d" % (
            len(blob), room.area))
    for lba in [room.rec_sector] + list(range(room.lba, room.lba + room.area // USER)):
        if mode1_sector(lba, track.user(lba)) != track.data[lba * SECTOR:(lba + 1) * SECTOR]:
            raise SystemExit("sector %d is damaged (its EDC/ECC does not match its data); nothing changed" % lba)
    size, blob = len(blob), blob + bytes(room.area - len(blob))
    for k in range(room.area // USER):
        track.write_user(room.lba + k, blob[k * USER:(k + 1) * USER])
    track.write_user(room.rec_sector, _size_field(track.user(room.rec_sector), room.rec_off, size))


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
    if pad4(program) == old.program:
        print("same     the disc already has this room program (%08X); nothing written" % room_id(track))
        return SAME
    body = body_md5(track)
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
    assert new.program == pad4(program) and new.data == old.data and body_md5(check) == body, "verify failed"
    print("room     %08X %d bytes -> %08X %d bytes, %d of %d free" % (
        program_id(old.program), len(old.program), room_id(check), len(new.program),
        new.area - len(new.program) - len(new.data), new.area))
    print("data     %d bytes kept, md5 %s" % (len(new.data), data_md5(check)))
    print("body     md5 %s" % body)
    print("wrote    %s" % (out / cue.name))
    print("track01  md5 %s" % hashlib.md5(check.data).hexdigest())
    return 0
