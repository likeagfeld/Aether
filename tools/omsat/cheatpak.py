"""`CHEATS.PAK` (contract/SPEC.md §5.15): every game's cheats, the user's on/off choices and user-added cheats in one
file, `/aether/CHEATS.PAK`. Big-endian, the §5.1 common header (magic `OMSATCHT`), a sorted index,
then one record per game -- the base, written whole by a card build or update. The menu's reader is
menu/src/cheatpak.c; the Card Manager mirrors `merge`.

Version 2 (Aether 0.2): no total size cap, and the console never rewrites the file. After the base's data come zero or
more tail entries, each the new state of one game's record, appended by the console's editors:
  "OMCT", key[16], u32 len, u32 crc32(record), record (len bytes, a record as in the base; len 0 = no record)
padded with zeros to 4 bytes. The last good entry for a key wins over the base; the scan stops at the first entry that
does not check (a power cut during an append: that entry and anything after it are ignored). A version 1 file (0.1)
is a version 2 file with no tail. `write_pak` writes the effective records as a fresh base (a compaction: done only by
an explicit write -- a card build, update or Card Manager cheat edit).

Version 3 (variant cheats, omsat.cheatvar): a family of public cheats that differ only in which character, item or
value they set is one cheat with a list of variants, one chosen; its row (C_VAR) carries the chosen one after its name,
its codes are the chosen one's, and the record (G_VAR) ends with a pool -- encode_pool -- of every variant cheat's
variants. Versions 1 and 2 still read; a record with no variants is as version 2 had it. Version 3 files from before
2026-11-29 (commit 5960014 added the variant block's kind byte without a version bump) have blocks with no kind byte:
decode_record reads them when the current layout does not parse (no current record parses the old way); writes are
always current, so a card update or Card Manager edit converts the file. The console refuses such records.

The repo's copy, `tools/data/cheats/CHEATS.PAK`, is built from kaicheats.PAK_LAYERS (the 2024 Kai set, then 0.1's 2016
set for the products the 2024 one lacks) by `build_from_layers` (`python -m omsat.kaicheats pak`); `install` puts it on
a card, merged with the card's own copy.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .binfmt import FormatError, Header, crc32, key_bytes, key_str, pack_header, unpack_header

MAGIC = b"OMSATCHT"
NAME = "CHEATS.PAK"
ROW = 24                         # key[16], u32 record offset, u32 record length
REC_HDR = 20
MAX_CHEATS = 255                 # menu/src/cheatpak.h OM_CH_MAX_CHEATS (0.2: 64 -> 128 -> 255, the u8 count's most)
MAX_CODES = 512                  # OM_CH_MAX_CODES (0.2: 256 -> 512)
MAX_NAME = 30                    # OM_CH_MAX_NAME
MAX_REC = 16384                  # menu/src/cheatpak.h OM_CP_MAX_REC (version 3; 2: 8,340 B); the editors stop there
MAX_POOL = 12288                 # version 3: a record's variants pool, at most (OM_CH_MAX_POOL)
MAX_FILE = 0x01000000            # 16 MB: a sanity limit only (OM_CP_MAX_FILE); nothing holds the whole file
VERSION = 3                      # 3: variant cheats (G_VAR); 2 (0.2 before them) and 1 (0.1, no tail) still read
TAIL_MAGIC = b"OMCT"
TAIL_HDR = 28                    # magic, key[16], len, crc
PAK_DATE = 20261124              # the build date written into the repo's copy, so it rebuilds byte-exact

G_MASTER, G_CWX, G_JHL, G_VAR = 0x01, 0x02, 0x04, 0x08   # record flags (G_VAR: version 3, the variants' pool)
G_LOCJHL = 0x10                 # 0.2: location verified under JHL too (an emulator sweep); the JHL boot places it there
G_JNOCH = 0x20                  # 0.2: JHL cannot arm this game's cheats (no room in its IP, or it resets the vectors)
G_JONE = 0x40                   # 0.2: under JHL the in-game reset and the cheats do not both fit: cheats on -> IGR off
G_NOCWX = 0x80                  # 0.2: measured: the cheats do not arm under CWX, or the game does not run under it
G_JNOIGR = G_JNOCH | G_JONE     # 0.2: the in-game reset never fits under JHL, the cheats do (no spare bit: the pair)
C_ON, C_USER, C_HEADER, C_VAR = 0x01, 0x02, 0x04, 0x08    # cheat flags (C_VAR: version 3, a variant cheat)
C_REQ = 0x10                    # 0.2: required (required.json): armed first with any other cheat, never alone or switched
V_A16, V_A32, V_VAL = 0x01, 0x02, 0x04             # a variant code's varying fields (the pool's per-code mask)
MAX_VARIANTS = 255
AMOUNTS = (None, 1, 10, 50, 99)     # a variant's amount: 0 the source's value, else this many (the console's x 50)
K_AMOUNTS = 0x01                    # a variant block's kind: the amounts nibbles follow the ticks


def amount_value(c: Cheat, k: int) -> int:
    """the value variant k's code writes: its amount, clamped to the code's width (03: 8-bit, else 16-bit)"""
    v = c.variants[k][1][0][1]
    a = (c.amounts or [0] * len(c.variants))[k]
    if not a:
        return v
    return min(AMOUNTS[a], 0xFF if c.codes[0][2] == 0x03 else 0xFFFF)


def amount_ok(c: Cheat) -> bool:
    """may c offer amounts: one code a variant, command 01 or 03"""
    return bool(c.variants) and len(c.codes) == 1 and c.codes[0][2] in (0x01, 0x03)


@dataclass
class Cheat:
    name: str
    flags: int = 0
    codes: list[tuple[int, int, int]] = field(default_factory=list)    # (addr, value, cmd); a variant cheat's: its
    # first variant's (the template: the commands, an address's high half)
    # version 3: a variant cheat's variants, (label or None, [(addr, value) per code]), and which are ticked (on: any
    # is; the launcher arms every ticked one)
    variants: list | None = None
    ticks: list | None = None
    # and, for a cheat that offers amounts (one code, a count, command 01 or 03), each variant's amount: an index into
    # AMOUNTS (0: the source's own value); None: no amounts
    amounts: list | None = None
    # a card build's working note, never written: the source's whole name (name is cut to MAX_NAME), what
    # omsat.cheatvar groups and labels by
    full: str = field(default="", compare=False, repr=False)
    src: str = field(default="", compare=False, repr=False)  # and which public list it came from (item lists group
    # within one list only)


@dataclass
class Record:
    master_addr: int = 0
    master_value: int = 0
    flags: int = 0
    location: int = 0
    cache4: int = 0
    cheats: list[Cheat] = field(default_factory=list)
    # a card build's working note, never written: other sources' names for the same codes (omsat.cheatvar's labels)
    aliases: dict = field(default_factory=dict, compare=False, repr=False)


def _masks(c: Cheat) -> list[int]:
    """a variant cheat's per-code mask: which of address (its low half, or all of it) and value vary"""
    out = []
    for j, (a, v, cmd) in enumerate(c.codes):
        aa = {var[1][j][0] for var in c.variants}
        vv = {var[1][j][1] for var in c.variants}
        m = 0
        if len(aa) > 1:
            m |= V_A16 if len({x >> 16 for x in aa}) == 1 else V_A32
        if len(vv) > 1:
            m |= V_VAL
        out.append(m)
    return out


def encode_pool(cheats: list[Cheat]) -> bytes:
    """version 3's variants pool: u16 nlabels, the labels (u8 len, ASCII); then per variant cheat, in order: u8 nvar,
    a u8 mask per code (V_*), the ticks (ceil(nvar / 8) bytes, variant k in byte k // 8, bit k % 8), and per variant
    its label's index -- a u8 (0xFF: none, the editors number it), a u16 (0xFFFF: none) when there are over 255 labels
    -- and its varying fields per code (address: u16 low half or u32, value: u16)"""
    labels: list[str] = []
    for c in cheats:
        if c.variants:
            for lb, _ in c.variants:
                if lb is not None and lb not in labels:
                    labels.append(lb)
    if len(labels) > 0xFFFE:
        raise FormatError(f"{len(labels)} variant labels")
    wide = len(labels) > 255
    out = bytearray(struct.pack(">H", len(labels)))
    for lb in labels:
        b = lb.encode("ascii")
        if not 1 <= len(b) <= MAX_NAME or any(x < 0x20 or x > 0x7E for x in b):
            raise FormatError(f"variant label {lb!r}: 1-{MAX_NAME} printable ASCII bytes")
        out += bytes([len(b)]) + b
    for c in cheats:
        if not c.variants:
            continue
        n = len(c.variants)
        ticks = list(c.ticks or [False] * n)
        if not 2 <= n <= MAX_VARIANTS or len(ticks) != n:
            raise FormatError(f"cheat {c.name!r}: {n} variants, {len(ticks)} ticks")
        if any(len(fs) != len(c.codes) for _, fs in c.variants):
            raise FormatError(f"cheat {c.name!r}: a variant with another code count")
        if [(a, v) for a, v, _ in c.codes] != [tuple(x) for x in c.variants[0][1]]:
            raise FormatError(f"cheat {c.name!r}: its codes are not its first variant's")
        if bool(c.flags & C_ON) != any(ticks):
            raise FormatError(f"cheat {c.name!r}: on is not 'a variant ticked'")
        ms = _masks(c)
        amts = c.amounts
        if amts is not None and (not amount_ok(c) or len(amts) != n or any(not 0 <= a < len(AMOUNTS) for a in amts)):
            raise FormatError(f"cheat {c.name!r}: amounts")
        out += bytes([n, K_AMOUNTS if amts is not None else 0]) + bytes(ms)
        bm = bytearray((n + 7) // 8)
        for k, t in enumerate(ticks):
            if t:
                bm[k >> 3] |= 1 << (k & 7)
        out += bm
        if amts is not None:                            # a nibble a variant: variant k in byte k // 2, low nibble even
            ab = bytearray((n + 1) // 2)
            for k, a in enumerate(amts):
                ab[k >> 1] |= a << (4 * (k & 1))
            out += ab
        for lb, fs in c.variants:
            li = (0xFFFF if wide else 0xFF) if lb is None else labels.index(lb)
            out += struct.pack(">H", li) if wide else bytes([li])
            for m, (a, v) in zip(ms, fs):
                if m & V_A16:
                    out += struct.pack(">H", a & 0xFFFF)
                elif m & V_A32:
                    out += struct.pack(">I", a)
                if m & V_VAL:
                    out += struct.pack(">H", v)
    return bytes(out)


def decode_pool(b: bytes, cheats: list[Cheat], legacy: bool = False) -> None:
    """encode_pool's inverse, into the variant cheats of cheats (their codes already the first variant's). legacy: the
    block as version 3 had it before 2026-11-29 (no kind byte, so no amounts) -- cards built then carry it, and their
    consoles appended records in it; only the readers take it (decode_record's fallback), a write is always current"""
    p = 2
    labels = []
    nl = struct.unpack_from(">H", b, 0)[0]
    wide = nl > 255
    none = 0xFFFF if wide else 0xFF
    for _ in range(nl):
        ln = b[p]
        lb = b[p + 1:p + 1 + ln]
        if not 1 <= ln <= MAX_NAME or len(lb) != ln or any(x < 0x20 or x > 0x7E for x in lb):
            raise FormatError("variant label")
        labels.append(lb.decode("ascii"))
        p += 1 + ln
    for c in cheats:
        if not c.flags & C_VAR:
            continue
        n, kind = (b[p], 0) if legacy else (b[p], b[p + 1])
        p += 1 if legacy else 2
        ms = b[p:p + len(c.codes)]
        p += len(c.codes)
        if n < 2 or len(ms) != len(c.codes) or any(m & ~7 or (m & 3) == 3 for m in ms) or kind & ~K_AMOUNTS:
            raise FormatError("variant cheat")
        if kind & K_AMOUNTS and (len(c.codes) != 1 or c.codes[0][2] not in (0x01, 0x03)):
            raise FormatError("variant amounts on a cheat that cannot have them")
        bm = b[p:p + (n + 7) // 8]
        p += (n + 7) // 8
        if len(bm) != (n + 7) // 8 or (n & 7 and bm[-1] >> (n & 7)):
            raise FormatError("variant ticks")
        c.ticks = [bool(bm[k >> 3] >> (k & 7) & 1) for k in range(n)]
        if kind & K_AMOUNTS:
            ab = b[p:p + (n + 1) // 2]
            p += (n + 1) // 2
            if len(ab) != (n + 1) // 2 or (n & 1 and ab[-1] >> 4):
                raise FormatError("variant amounts")
            c.amounts = [ab[k >> 1] >> (4 * (k & 1)) & 15 for k in range(n)]
            if any(a >= len(AMOUNTS) for a in c.amounts):
                raise FormatError("variant amount")
        else:
            c.amounts = None
        if bool(c.flags & C_ON) != any(c.ticks):
            raise FormatError("variant cheat: on is not 'a variant ticked'")
        c.variants = []
        for _ in range(n):
            li = struct.unpack_from(">H", b, p)[0] if wide else b[p]
            p += 2 if wide else 1
            if li != none and li >= len(labels):
                raise FormatError("variant label index")
            fs = []
            for m, (a, v, cmd) in zip(ms, c.codes):
                if m & V_A16:
                    a = (a & 0xFFFF0000) | struct.unpack_from(">H", b, p)[0]
                    p += 2
                elif m & V_A32:
                    a = struct.unpack_from(">I", b, p)[0]
                    p += 4
                if m & V_VAL:
                    v = struct.unpack_from(">H", b, p)[0]
                    p += 2
                fs.append((a, v))
            c.variants.append((None if li == none else labels[li], fs))
        if [(a, v) for a, v, _ in c.codes] != c.variants[0][1]:
            raise FormatError("variant cheat: its codes are not its first variant's")
    if p != len(b):
        raise FormatError("variants pool length")


def encode_record(r: Record) -> bytes:
    if len(r.cheats) > MAX_CHEATS:
        raise FormatError(f"{len(r.cheats)} cheats, over {MAX_CHEATS}")
    ncodes = sum(len(c.codes) for c in r.cheats)
    if ncodes > MAX_CODES:
        raise FormatError(f"{ncodes} codes, over {MAX_CODES}")
    var = any(c.variants for c in r.cheats)
    flags = (r.flags | G_VAR) if var else (r.flags & ~G_VAR)
    body = bytearray(struct.pack(">IHBBIHH", r.master_addr, r.master_value, flags, len(r.cheats), r.location,
                                 ncodes, r.cache4))
    for c in r.cheats:
        nm = c.name.encode("ascii")
        if not 1 <= len(nm) <= MAX_NAME or any(b < 0x20 or b > 0x7E for b in nm):
            raise FormatError(f"cheat name {c.name!r}: 1-{MAX_NAME} printable ASCII bytes")
        if (c.flags & C_HEADER) and (c.codes or c.flags & C_ON or c.variants):
            raise FormatError(f"header row {c.name!r} has codes or is on")
        if not (c.flags & C_HEADER) and not 1 <= len(c.codes) <= 255:
            raise FormatError(f"cheat {c.name!r}: 1-255 codes")
        if c.variants and c.flags & C_USER:
            raise FormatError(f"user cheat {c.name!r} with variants")
        if c.flags & C_REQ and (c.flags & (C_USER | C_HEADER) or c.variants):
            raise FormatError(f"required cheat {c.name!r}: a user row, a heading or a variant cheat")
        cf = (c.flags | C_VAR) if c.variants else (c.flags & ~C_VAR)
        body += bytes((cf, len(c.codes), len(nm))) + nm
    for c in r.cheats:
        for a, v, cmd in c.codes:
            body += struct.pack(">IHBB", a, v, cmd, 0)
    if var:
        pool = encode_pool(r.cheats)
        if len(pool) > MAX_POOL:
            raise FormatError(f"variants pool {len(pool)} B, over {MAX_POOL}")
        body += struct.pack(">H", len(pool)) + pool
    body += bytes(-(len(body) + 4) % 4)
    if len(body) + 4 > MAX_REC:
        raise FormatError(f"record {len(body) + 4} B, over {MAX_REC}")
    return struct.pack(">I", crc32(bytes(body))) + bytes(body)


def decode_record(b: bytes) -> Record:
    if len(b) < REC_HDR or len(b) % 4 or len(b) > MAX_REC:
        raise FormatError(f"record length {len(b)}")
    if crc32(b[4:]) != struct.unpack_from(">I", b, 0)[0]:
        raise FormatError("record CRC")
    ma, mv, fl, nch, loc, ncodes, cache4 = struct.unpack_from(">IHBBIHH", b, 4)
    if nch > MAX_CHEATS or ncodes > MAX_CODES:
        raise FormatError("record counts")
    r = Record(ma, mv, fl & ~G_VAR, loc, cache4)
    p, counts = REC_HDR, []
    for _ in range(nch):
        if p + 3 > len(b):
            raise FormatError("cheat row past the record")
        cf, cn, ln = b[p], b[p + 1], b[p + 2]
        nm = b[p + 3:p + 3 + ln]
        if not 1 <= ln <= MAX_NAME or len(nm) != ln or any(x < 0x20 or x > 0x7E for x in nm):
            raise FormatError("cheat name")
        if (cn and cf & C_HEADER) or (not cn and cf & (C_HEADER | C_ON) != C_HEADER):
            raise FormatError("cheat code count / header flag")
        if cf & C_VAR and (not fl & G_VAR or cf & (C_HEADER | C_USER)):
            raise FormatError("variant cheat flags")
        c = Cheat(nm.decode("ascii"), cf)
        p += 3 + ln
        r.cheats.append(c)
        counts.append(cn)
    if sum(counts) != ncodes or p + 8 * ncodes > len(b):
        raise FormatError("code table")
    for c, n in zip(r.cheats, counts):
        for _ in range(n):
            a, v, cmd, z = struct.unpack_from(">IHBB", b, p)
            c.codes.append((a, v, cmd))
            p += 8
    if fl & G_VAR:
        if p + 2 > len(b):
            raise FormatError("variants pool past the record")
        n = struct.unpack_from(">H", b, p)[0]
        if n < 1 or n > MAX_POOL or p + 2 + n > len(b) or not any(c.flags & C_VAR for c in r.cheats):
            raise FormatError("variants pool length")
        try:
            decode_pool(b[p + 2:p + 2 + n], r.cheats)
        except (FormatError, IndexError, struct.error) as e:   # a pool cut short: a bad record, as any other --
            try:                                    # unless it reads as the legacy block (no kind byte, pre-11-29)
                decode_pool(b[p + 2:p + 2 + n], r.cheats, legacy=True)
            except (FormatError, IndexError, struct.error):
                raise (e if isinstance(e, FormatError) else FormatError(f"variants pool: {e}")) from None
        p += 2 + n
    for c in r.cheats:
        c.flags &= ~C_VAR
    if len(b) - p > 3 or any(b[p:]):
        raise FormatError("non-zero padding")
    return r


def var_codes(c: Cheat, k: int) -> list[tuple[int, int, int]]:
    """variant k's codes (the template's commands)"""
    return [(a, v, cmd) for (a, v), (_, _, cmd) in zip(c.variants[k][1], c.codes)]


def tick(c: Cheat, k: int, on: bool) -> None:
    """variant k ticked or not; the cheat is on while any is"""
    if not c.variants or not 0 <= k < len(c.variants):
        raise ValueError(f"cheat {c.name!r}: no variant {k}")
    c.ticks = list(c.ticks or [False] * len(c.variants))
    c.ticks[k] = bool(on)
    c.flags = (c.flags | C_ON) if any(c.ticks) else (c.flags & ~C_ON)


def armed_codes(c: Cheat) -> list[tuple[int, int, int]]:
    """the codes a launch arms for c: an on cheat's codes, every ticked variant's in order for a variant cheat"""
    if c.variants:
        out = []
        for k, t in enumerate(c.ticks or []):
            if t:
                cs = var_codes(c, k)
                if c.amounts is not None:
                    cs = [(cs[0][0], amount_value(c, k), cs[0][2])]
                out += cs
        return out
    return list(c.codes) if c.flags & C_ON else []


def write_pak(records: dict[str, Record], date: int = PAK_DATE) -> bytes:
    keys = sorted(records, key=key_bytes)
    blobs = [encode_record(records[k]) for k in keys]
    table_off = 64
    data_off = table_off + ROW * len(keys)
    # identical records (one Kai game serving several product keys, until the user changes one) are stored once
    rows, at, data = bytearray(), {}, bytearray()
    for k, blob in zip(keys, blobs):
        if blob not in at:
            at[blob] = data_off + len(data)
            data += blob
        rows += key_bytes(k) + struct.pack(">II", at[blob], len(blob))
    data = bytes(data)
    hdr = Header(MAGIC, len(keys), table_off, len(rows), data_off, len(data), date, crc32(bytes(rows)),
                 ((0, 0), (0, 0), (0, 0)), version=VERSION)
    out = pack_header(hdr) + bytes(rows) + data
    if len(out) > MAX_FILE:
        raise FormatError(f"CHEATS.PAK would be {len(out)} B, over {MAX_FILE}")
    return out


def read_index(data: bytes) -> list[tuple[str, int, int]]:
    """The header and index, checked as the menu checks them: (key, offset, length) rows."""
    h = unpack_header(data)
    if h.data_off + h.data_size > MAX_FILE:             # the base only: the console's tail has no cap
        raise FormatError(f"base is {h.data_off + h.data_size} B, over {MAX_FILE}")
    if h.magic != MAGIC:
        raise FormatError(f"magic: expected {MAGIC!r}, got {h.magic!r}")
    if h.version not in (1, 2, 3) or h.header_size != 64:
        raise FormatError("version / header size")
    if h.table_off != 64 or h.table_size != ROW * h.count or h.data_off != 64 + h.table_size:
        raise FormatError("table layout")
    if h.data_off + h.data_size > len(data):
        raise FormatError("range: data past the end of the file")
    if any(o or s for o, s in h.sections):
        raise FormatError("section table not zero")
    rows = data[64:64 + h.table_size]
    if crc32(rows) != h.table_crc:
        raise FormatError("table CRC")
    out, prev = [], None
    for i in range(h.count):
        kb = rows[i * ROW:i * ROW + 16]
        off, ln = struct.unpack_from(">II", rows, i * ROW + 16)
        if prev is not None and kb <= prev:
            raise FormatError(f"index not sorted / duplicate key at row {i}")
        if off % 4 or off < h.data_off or off + ln > h.data_off + h.data_size:
            raise FormatError(f"row {i}: record out of range")
        prev = kb
        out.append((key_str(kb), off, ln))
    return out


def data_end(data: bytes) -> int:
    h = unpack_header(data)
    return h.data_off + h.data_size


def tail_entry(key: str, rec: Record | None) -> bytes:
    """One appended entry: the game's whole new record (None: the game has no record any more)."""
    blob = encode_record(rec) if rec is not None and rec.cheats else b""
    e = TAIL_MAGIC + key_bytes(key) + struct.pack(">II", len(blob), crc32(blob)) + blob
    return e + b"\0" * (-len(e) % 4)


def read_tail(data: bytes) -> list[tuple[str, bytes | None]]:
    """The good entries after the base, in order: (key, record bytes or None). A version 1 file has none."""
    out, p = [], data_end(data)
    if unpack_header(data).version == 1:
        return out
    while p + TAIL_HDR <= len(data):
        if data[p:p + 4] != TAIL_MAGIC:
            break
        n, c = struct.unpack_from(">II", data, p + 20)
        blob = data[p + TAIL_HDR:p + TAIL_HDR + n]
        if n > MAX_REC or n & 3 or len(blob) != n or crc32(blob) != c:
            break                                         # torn by a power cut: it and anything after are ignored
        if n:
            try:
                decode_record(blob)
            except (FormatError, struct.error, UnicodeDecodeError):
                break
        out.append((key_str(data[p + 4:p + 20]), blob or None))
        p += TAIL_HDR + n + (-(TAIL_HDR + n) % 4)
    return out


def read_base(data: bytes) -> dict[str, Record]:
    return {k: decode_record(data[o:o + n]) for k, o, n in read_index(data)}


def read_pak(data: bytes) -> dict[str, Record]:
    """The effective records: the base, then each good tail entry in order (the last one for a key wins)."""
    recs = read_base(data)
    for k, blob in read_tail(data):
        if blob is None:
            recs.pop(k, None)
        else:
            recs[k] = decode_record(blob)
    return recs


def read_pak_salvage(data: bytes) -> tuple[dict[str, Record], list[str]]:
    """read_pak for a card update: a base record that does not decode is left out and its key reported instead of
    failing the whole file (a later good tail entry or removal for that key settles it). The header and index must
    still read (FormatError otherwise); the tail is read as the console reads it (read_tail)."""
    recs, bad = {}, set()
    for k, o, n in read_index(data):
        try:
            recs[k] = decode_record(data[o:o + n])
        except (FormatError, struct.error, UnicodeDecodeError):
            bad.add(k)
    for k, blob in read_tail(data):
        bad.discard(k)
        if blob is None:
            recs.pop(k, None)
        else:
            recs[k] = decode_record(blob)
    return recs, sorted(bad, key=key_bytes)


def append(data: bytes, key: str, rec: Record | None) -> bytes:
    """What the console's editors do (menu/src/cheatfile.c om_cf_put): the file with one entry appended."""
    return data + tail_entry(key, rec)


def check_pak(data: bytes) -> list[str]:
    try:
        read_pak(data)
    except (FormatError, struct.error, UnicodeDecodeError) as e:
        return [str(e)]
    return []


# --------------------------------------------------------------------------------------------------------------
# Building the repo's copy from the converted Kai data
# --------------------------------------------------------------------------------------------------------------


def record_from_kai(db, g, jhl_only: bool) -> Record:
    from .kaicheats import CT_PARAM_BF_DEFAULT_ON
    flags = G_MASTER | G_CWX | (G_JHL if jhl_only else 0)
    r = Record(g.master_addr, g.master_opc, flags, g.cfg_location, g.cache_4_capacity)
    for ch in db.cheats_for(g):
        codes = [(c.addr, c.value, c.cmd) for c in db.codes_for(ch)]
        if codes:
            r.cheats.append(Cheat(ch.name[:MAX_NAME], C_ON if ch.flags & CT_PARAM_BF_DEFAULT_ON else 0, codes))
        else:      # CT_PARAM_BF_GREYOUT: a sub-menu header in Kai's menu, kept as a label row
            r.cheats.append(Cheat(ch.name[:MAX_NAME], C_HEADER))
    return r


def build_records(db, keymap: dict) -> dict[str, Record]:
    by_name = {g.name: g for g in db.games}
    out: dict[str, Record] = {}
    for row in keymap["games"]:
        if row["how"] == "unmatched":
            continue
        for key in row["products"]:
            if key in out:
                raise FormatError(f"product {key} claimed twice in the keymap")
            out[key] = record_from_kai(db, by_name[row["kai_name"]], row["jhl_only"])
    return out


def build_from_source(source: Path | None = None, keymap: Path | None = None) -> bytes:
    """One (source, keymap) pair: the 2016 dataset by default (kaicheats.SOURCE_PATH + KEYMAP_PATH)."""
    from .kaicheats import KEYMAP_PATH, SOURCE_PATH, load_db
    km = json.loads((keymap or KEYMAP_PATH).read_text(encoding="utf-8"))
    return write_pak(build_records(load_db(source or SOURCE_PATH), km))


def _games_by_key(db, keymap: dict) -> dict:
    by_name = {g.name: g for g in db.games}
    return {k: by_name[row["kai_name"]] for row in keymap["games"] if row["how"] != "unmatched" for k in row["products"]}


def layered_records(layers) -> tuple[dict[str, Record], dict[str, int]]:
    """Each (source, keymap) in order. A product no earlier layer maps takes this layer's record. A product an earlier
    layer maps keeps that record, and takes this layer's cheats only when both games list the same Kai IP CRC (the
    same disc build) and only the cheats whose codes no earlier layer has anywhere (2016 cheats the 2024 data does
    not carry). Returns the records and, per product, the index of the layer its record came from."""
    from .kaicheats import load_db
    out: dict[str, Record] = {}
    origin: dict[str, int] = {}
    games: dict[str, object] = {}
    seen_codes: set = set()
    for i, (source, keymap) in enumerate(layers):
        db = load_db(Path(source))
        km = json.loads(Path(keymap).read_text(encoding="utf-8"))
        recs, gk = build_records(db, km), _games_by_key(db, km)
        layer_codes = {tuple(c.codes) for r in recs.values() for c in r.cheats if c.codes}
        for k, r in recs.items():
            if k not in out:
                out[k], origin[k], games[k] = r, i, gk[k]
                continue
            if not {c for c in games[k].ip_crc if c} & {c for c in gk[k].ip_crc if c}:
                continue
            base = out[k]
            for c in r.cheats:
                if not c.codes or tuple(c.codes) in seen_codes or any(tuple(c.codes) == tuple(x.codes) for x in base.cheats):
                    continue
                if len(base.cheats) + 1 > MAX_CHEATS or sum(len(x.codes) for x in base.cheats) + len(c.codes) > MAX_CODES:
                    break
                base.cheats.append(Cheat(c.name, c.flags, list(c.codes)))
        seen_codes |= layer_codes
    return out, origin


def build_from_layers(layers=None, ar_files: dict | None = None, ar_keymap: dict | None = None,
                      ar_only_new: bool = True, extra=()) -> bytes:
    """The committed CHEATS.PAK: kaicheats.PAK_LAYERS by default (the 2024 set, then 0.1's 2016 set), then the public
    Action Replay files (omsat.archeats: the cached .cht texts and ar_keymap.json) when given."""
    from .archeats import merge_into
    from .cheatvar import group_record, ship_cap
    from .kaicheats import PAK_LAYERS
    recs = layered_records(layers or PAK_LAYERS)[0]
    kai_n = {k: len(r.cheats) for k, r in recs.items()}  # Kai's own lists stay as Kai shows them (never grouped)
    lists = ([(ar_files, ar_keymap)] if ar_files is not None else []) + list(extra)
    for n, (files, keymap) in enumerate(lists):         # the public lists, in order, every cheat (no cap yet)
        merge_into(recs, files, keymap, only_new=ar_only_new, cap=False, src=str(n))
    req = load_required()["games"]
    for k in req:                                       # a required cheat's game with no list: Kai's default master
        recs.setdefault(k, Record(DEF_MASTER, DEF_OPC, G_MASTER | G_CWX, 0, DEF_CACHE4, []))
    # version 3: each record's families and ladders as variant cheats, then the ship caps (the user's room kept)
    rep = BUILD_REPORT
    rep.clear()
    rep.update({"cheats_in": 0, "entries": 0, "variant_cheats": 0, "variants": 0, "labelled": 0, "dropped": {}})
    for k in list(recs):
        r = recs[k]
        rep["cheats_in"] += len(r.cheats)
        g = group_record(r, r.aliases, kai_n.get(k, 0))
        if k in req:
            g = apply_required(g, req[k])              # first, so the ship cap never drops it
        g, dropped = ship_cap(g)
        if dropped:
            rep["dropped"][k] = dropped
        recs[k] = g
        rep["entries"] += len(g.cheats)
        for c in g.cheats:
            if c.variants:
                rep["variant_cheats"] += 1
                rep["variants"] += len(c.variants)
                rep["labelled"] += sum(1 for lb, _ in c.variants if lb is not None)
    apply_jhl_places(recs, load_jhl_places())          # 0.2: the sweep's measured JHL places
    apply_jhl_fit(recs, load_jhl_fit(), load_jhl_places())   # 0.2: the IGR / cheats room under JHL (omsat.igrfit)
    apply_cwx_nocheat(recs, load_cwx_nocheat())               # 0.2: measured CWX failures (user-approved)
    return write_pak(recs)


BUILD_REPORT: dict = {}                                 # build_from_layers' counts (python -m omsat.kaicheats pak)

# --------------------------------------------------------------------------------------------------------------
# 0.2: the JHL places -- the emulator sweep's verdicts (tools/data/cheats/jhl_places.json)
# --------------------------------------------------------------------------------------------------------------

JHL_PLACES_PATH = Path(__file__).resolve().parents[1] / "data" / "cheats" / "jhl_places.json"
CWX_NOCHEAT_PATH = Path(__file__).resolve().parents[1] / "data" / "cheats" / "cwx_nocheat.json"
CHK_MAX = 400                     # menu/launcher/chkai.h OM_CHK_MAX: the block a place must hold
DEF_MASTER, DEF_OPC, DEF_CACHE4 = 0x06000914, 0xC305, 8     # chkai.h OM_CHK_DEF_*; om_chk_default_master's cache
# chkai.h OM_CHK_JHL_MASTER / _OPC: under JHL every record arms the BIOS dispatcher's word with trapa #7 (vector 7,
# "reserved by system", SH7604 Table 4.3; Panzer Dragoon Saga rewrites slot 5 after the arm), whatever its own master
JHL_MASTER, JHL_OPC = 0x06000914, 0xC307


def jhl_place_ok(loc: int, r: Record) -> bool:
    """chkai.c om_chk_place and om_chk_jhl_place: aligned, past Kai's lowest place, inside HWRAM, clear of the stacks,
    the IP and the stub, the vectors and both guards, the hook's staging, the master word -- and of every code the
    record has (on or off: an enabled one would move the block back to ours)"""
    def over(lo, hi):
        return loc < hi and loc + CHK_MAX > lo
    if loc & 3 or loc < 0x06000B00 or loc + CHK_MAX > 0x06100000 or over(0x06000D00, 0x06004000):
        return False
    if over(0x06000000, 0x06000400) or over(0x06009700, 0x0600A000) or over(r.master_addr, r.master_addr + 2):
        return False
    if over(JHL_MASTER, JHL_MASTER + 2):
        return False
    for c in r.cheats:
        for k in range(len(c.variants)) if c.variants else [None]:
            for a, _, _ in (var_codes(c, k) if k is not None else c.codes):
                if over(a, a + 2):
                    return False
    return True


def apply_jhl_places(recs: dict[str, Record], places: dict) -> None:
    """Each game the sweep measured: "kai-spot" (the record's own location held under JHL: G_LOCJHL), "measured" (a
    spot the sweep found and confirmed: the record's location, G_LOCJHL, room for OM_CH_MAX_ACTIVE codes, and Kai's
    default master when the record has none, as om_chk_default_master gives it), "guard-only" / "default-ok" /
    "no-dispatcher" (left as they are: the JHL block stays ours, under the guard). A key with no record is skipped."""
    for key, g in places["games"].items():
        r = recs.get(key)
        if r is None or g["result"] not in ("kai-spot", "measured"):
            continue
        loc = int(g["location"], 16)
        if g["result"] == "kai-spot" and loc != r.location:
            raise FormatError(f"{key}: kai-spot {loc:08X} is not the record's location {r.location:08X}")
        if not r.flags & G_MASTER:
            r.master_addr, r.master_value, r.flags = DEF_MASTER, DEF_OPC, r.flags | G_MASTER | G_CWX
        if not jhl_place_ok(loc, r):
            raise FormatError(f"{key}: {loc:08X} is not a JHL place for this record")
        r.location, r.flags = loc, r.flags | G_LOCJHL
        if g["result"] == "measured":
            r.cache4 = max(r.cache4, DEF_CACHE4)


REQUIRED_PATH = Path(__file__).resolve().parents[1] / "data" / "cheats" / "required.json"


def load_required() -> dict:
    return json.loads(REQUIRED_PATH.read_text(encoding="utf-8")) if REQUIRED_PATH.is_file() else {"games": {}}


def apply_required(r: Record, entry: dict) -> Record:
    """r with entry's required row first (C_REQ, never on) and without any other row that has one of its codes (the
    source's own copy: address, value and command) or writes one of entry["drop"]'s addresses (another region's). A
    row that only shares an address stays: Guardian Heroes' "Max HP" writes (01) the word its enable code waits on (0D)"""
    def codes(rows):
        return [(int(a, 16), int(v, 16), int(c, 16)) for a, v, c in rows]
    mine = codes(entry["codes"])
    gone = {a for a, _, _ in codes(entry.get("drop", []))}
    keep = [c for c in r.cheats if not (c.flags & C_REQ and c.name == entry["name"])
            and not any(k in mine or k[0] in gone for k in c.codes)]
    return Record(r.master_addr, r.master_value, r.flags, r.location, r.cache4,
                  [Cheat(entry["name"], C_REQ, mine)] + keep, r.aliases)


def apply_jhl_fit(recs: dict[str, Record], fit: dict, places: dict) -> None:
    """0.2: omsat.igrfit's per-game room under JHL (tools/data/cheats/jhl_fit.json): "none" -> G_JNOCH, "either" ->
    G_JONE, "cheats" -> the pair G_JNOIGR; and the sweep's "vector-gone" games (the game resets the vector table, the
    trapa goes nowhere) -> G_JNOCH alone (never read as the pair). A key with no record is skipped."""
    for key, g in fit["games"].items():
        r = recs.get(key)
        if r is not None:
            r.flags |= {"none": G_JNOCH, "either": G_JONE, "cheats": G_JNOIGR}.get(g["fit"], 0)
    for key, g in places["games"].items():
        if g["result"] == "vector-gone" and key in recs:
            recs[key].flags = (recs[key].flags & ~G_JONE) | G_JNOCH


def apply_cwx_nocheat(recs: dict[str, Record], data: dict) -> None:
    """0.2 (user, 2026-11-30): tools/data/cheats/cwx_nocheat.json, the games whose cheats the CWX sweep measured failing
    with a clean no-cheats control, approved one by one -> G_NOCWX. With G_JNOCH the menu shows "CHEATS NOT SUPPORTED
    FOR THIS GAME" (menu/src/cheatpak.c om_cp_notice). A key with no record is skipped."""
    for key in data["games"]:
        if key in recs:
            recs[key].flags |= G_NOCWX


def load_cwx_nocheat() -> dict:
    return json.loads(CWX_NOCHEAT_PATH.read_text(encoding="utf-8")) if CWX_NOCHEAT_PATH.is_file() else {"games": {}}


def load_jhl_fit() -> dict:
    from .igrfit import FIT_PATH
    return json.loads(FIT_PATH.read_text(encoding="utf-8")) if FIT_PATH.is_file() else {"games": {}}


def load_jhl_places() -> dict:
    return json.loads(JHL_PLACES_PATH.read_text(encoding="utf-8")) if JHL_PLACES_PATH.is_file() else {"games": {}}


# --------------------------------------------------------------------------------------------------------------
# Updating a card: merge, never overwrite the user's choices
# --------------------------------------------------------------------------------------------------------------


def _ident(cheats: list[Cheat]) -> list[tuple[str, int] | None]:
    """A Kai cheat's identity in its record: (name, how many earlier Kai cheats share the name), the name compared
    without case (the 2024 data recased 0.1's names: "INFINITE MONEY" is "Infinite Money"). Header and user-added
    rows have none."""
    seen: dict[str, int] = {}
    out = []
    for c in cheats:
        if c.flags & (C_HEADER | C_USER | C_REQ):      # a required row: never the user's, nothing carried
            out.append(None)
            continue
        name = c.name.upper()
        n = seen.get(name, 0)
        seen[name] = n + 1
        out.append((name, n))
    return out


def _carry_ticks(n: Cheat, o: Cheat | None, old_codes: dict) -> list[bool] | None:
    """the ticks for the shipped variant cheat n from the card's record: each variant of n is ticked when the card ran
    those very codes -- as a variant of any variant cheat or as a cheat of its own (old_codes) -- and, from the same
    variant cheat o, by a ticked variant's label when its codes changed (labels may repeat: codes first). None:
    nothing on the card says"""
    mat = [tuple(var_codes(n, k)) for k in range(len(n.variants))]
    if o is None and not any(m in old_codes for m in mat):
        return None
    ticks = [bool(old_codes.get(m)) for m in mat]
    if o is not None:
        shipped = set(mat)
        for k0, t in enumerate(o.ticks or []):
            lb = o.variants[k0][0]
            if t and lb is not None and tuple(var_codes(o, k0)) not in shipped:
                k = next((k for k, (l2, _) in enumerate(n.variants) if l2 == lb and not ticks[k]), None)
                if k is not None:
                    ticks[k] = True
    return ticks


def merge_record(old: Record, new: Record) -> tuple[Record, bool]:
    """new's data with old's choices: each Kai cheat takes old's on/off for the same identity, and old's user-added
    cheats follow (one already in new, same name and codes, is not added twice, so merging again changes nothing).
    Returns (record, fitted); when they do not fit the caps, old comes back unchanged."""
    old_on = {i: bool(c.flags & C_ON) for i, c in zip(_ident(old.cheats), old.cheats) if i is not None}
    # a renamed cheat ("INFINITE ENERGY" -> "Unl Energy") is still the same cheat when its code lines are the same
    # each code set the card had and whether it ran: a cheat's own, a variant cheat's each variant with its own tick
    # (never its template, which is only the first variant's)
    old_codes = {}
    old_amt = {}                                        # a ticked variant's amount, by its codes
    for i, c in zip(_ident(old.cheats), old.cheats):
        if i is None or not c.codes:
            continue
        if c.variants:
            for k, t in enumerate(c.ticks or []):
                old_codes[tuple(var_codes(c, k))] = old_codes.get(tuple(var_codes(c, k)), False) or bool(t)
                if t and c.amounts and c.amounts[k]:
                    old_amt[tuple(var_codes(c, k))] = c.amounts[k]
        else:
            old_codes[tuple(c.codes)] = old_codes.get(tuple(c.codes), False) or bool(c.flags & C_ON)
    old_var = {i: c for i, c in zip(_ident(old.cheats), old.cheats) if i is not None and c.variants}
    cheats = []
    for i, c in zip(_ident(new.cheats), new.cheats):
        f = c.flags
        if c.variants:
            n = Cheat(c.name, f, list(c.codes), [(lb, list(fs)) for lb, fs in c.variants],
                      list(c.ticks or [False] * len(c.variants)))
            ticks = _carry_ticks(n, old_var.get(i), old_codes)
            if ticks is not None:
                n.ticks = ticks
                n.flags = (f | C_ON) if any(ticks) else (f & ~C_ON)
            if c.amounts is not None:                  # the amount goes with the tick (by the same codes)
                n.amounts = [old_amt.get(tuple(var_codes(n, k)), 0) if n.ticks[k] else 0
                             for k in range(len(n.variants))]
            cheats.append(n)
            continue
        on = old_on.get(i) if i is not None else None
        if on is None and i is not None and c.codes:
            on = old_codes.get(tuple(c.codes))
        if on is not None:
            f = (f | C_ON) if on else (f & ~C_ON)
        cheats.append(Cheat(c.name, f, list(c.codes)))
    have = {(c.name, tuple(c.codes)) for c in cheats if c.flags & C_USER}
    cheats += [Cheat(c.name, c.flags, list(c.codes)) for c in old.cheats
               if c.flags & C_USER and (c.name, tuple(c.codes)) not in have]
    m = Record(new.master_addr, new.master_value, new.flags, new.location, new.cache4, cheats)
    if len(cheats) > MAX_CHEATS or sum(len(c.codes) for c in cheats) > MAX_CODES:
        return old, False
    try:
        encode_record(m)                                # and the record's bytes (MAX_REC, the pool): else old as is
    except FormatError:
        return old, False
    return m, True


def narrowed(old: Record, merged: Record) -> int:
    """the card's on cheats (their code sets) that the merged record still has but no longer arms: 0 when every
    choice carried"""
    def armed(r):
        out = set()
        for c in r.cheats:
            if c.variants:
                out |= {tuple(var_codes(c, k)) for k, t in enumerate(c.ticks or []) if t}
            elif c.flags & C_ON and not c.flags & C_REQ:
                out.add(tuple(c.codes))
        if out:                                         # a required row runs with any other cheat (chkai.c)
            out |= {tuple(c.codes) for c in r.cheats if c.flags & C_REQ}
        return out

    def shipped(r):
        out = set()
        for c in r.cheats:
            out |= {tuple(var_codes(c, k)) for k in range(len(c.variants))} if c.variants else {tuple(c.codes)}
        return out
    user = {tuple(c.codes) for c in old.cheats if c.flags & C_USER}
    have, now = shipped(merged), armed(merged)
    return sum(1 for x in armed(old) - user if x in have and x not in now)


def merge(old: bytes | None, new: bytes, date: int = PAK_DATE) -> tuple[bytes, dict]:
    """SPEC §5.15 update rule. `old` is the card's CHEATS.PAK (None when it has none), `new` the shipped one. A key in
    both: merge_record. A key only on the card: kept as it is. A card record that does not read is not used and its
    key is reported ("unreadable"; the shipped record stands for it, a card-only one is left out): every other record
    is still merged. Only an `old` whose header or index does not read is not used at all ("old_error")."""
    new_recs = read_pak(new)
    rep = {"merged": 0, "kept_card_only": 0, "kept_unfitted": [], "old_error": None, "narrowed": 0, "unreadable": []}
    if old is None:
        return new, rep
    try:
        old_recs, rep["unreadable"] = read_pak_salvage(old)
    except (FormatError, struct.error, UnicodeDecodeError) as e:
        rep["old_error"] = str(e)
        return new, rep
    out = dict(new_recs)
    for k, o in old_recs.items():
        if k in out:
            out[k], fitted = merge_record(o, out[k])
            rep["merged"] += 1
            rep["narrowed"] += narrowed(o, out[k])
            if not fitted:
                rep["kept_unfitted"].append(k)
        else:
            out[k] = o
            rep["kept_card_only"] += 1
    if out == new_recs:
        return new, rep
    return write_pak(out, date), rep


def read_card_copy(vm: Path) -> bytes | None:
    """sdwrite.h's recovery rule: CHEATS.PAK wins whenever it exists; absent, a CHEATS.PAK.NEW is the latest file."""
    for p in (vm / NAME, vm / (NAME + ".NEW")):
        if p.is_file():
            return p.read_bytes()
    return None


def bak_name(vm: Path) -> str:
    """The first of CHEATS.BAK, CHEATS2.BAK, CHEATS3.BAK, ... not on the card: an earlier set-aside is never replaced."""
    n = 1
    while (vm / (name := "CHEATS.BAK" if n == 1 else f"CHEATS{n}.BAK")).exists():
        n += 1
    return name


def merged_for(vm: Path, new: bytes, keep_bak: bool = True) -> tuple[bytes, dict]:
    """The file to put in `vm` (a card's /aether): `new` merged with the copy already there. When any of the card's
    copy did not read (old_error, or unreadable records), the whole copy is kept beside it as it was, under a name not
    already there (bak_name) -- unless keep_bak is False (a caller only planning, as cardput's check)."""
    old = read_card_copy(vm)
    data, rep = merge(old, new)
    if keep_bak and old is not None and (rep["old_error"] or rep["unreadable"]):
        name = bak_name(vm)
        (vm / name).write_bytes(old)
        rep["old_kept_as"] = name
    return data, rep


def install(vm: Path, new: bytes) -> dict:
    """Puts `new`, merged with the copy already in `vm`, into `vm` -- write-then-replace like the menu's
    om_sdw_replace: CHEATS.PAK.NEW written and read back, then the old file removed and .NEW renamed."""
    vm.mkdir(parents=True, exist_ok=True)
    data, rep = merged_for(vm, new)
    tmp, dst = vm / (NAME + ".NEW"), vm / NAME
    tmp.write_bytes(data)
    if tmp.read_bytes() != data:
        raise OSError(f"{tmp}: read-back mismatch")
    if dst.exists():
        dst.unlink()
    tmp.rename(dst)
    rep["bytes"] = len(data)
    rep["games"] = len(read_index(data))
    return rep
