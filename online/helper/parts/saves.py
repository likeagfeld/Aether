def save_crc(save):
    """A save's checksum on the wire: sbc.c's sbc_disc_id, CRC-32 with 0 taken as 1."""
    return zlib.crc32(save) & 0xFFFFFFFF or 1


def save_unpack(packed, total):
    """The `total` bytes that `packed` stands for, or None when it is broken or stands for another length."""
    out, at, n = bytearray(), 0, len(packed)
    while at < n:
        c = packed[at]
        at += 1
        if c < 0x80:
            if at + c + 1 > n:
                return None
            out += packed[at:at + c + 1]
            at += c + 1
        else:
            size = c - 0x80 + SAVE_COPY_MIN
            if at + 2 > n:
                return None
            back = packed[at] << 8 | packed[at + 1]
            at += 2
            if not 0 < back <= len(out):
                return None
            piece = out[len(out) - back:len(out) - back + size]
            out += (piece * (size // back + 1))[:size]
        if len(out) > total:
            return None
    return bytes(out) if len(out) == total else None


def save_pack(save):
    """save packed, or save itself when that is no shorter."""
    out, plain, seen, at, n = bytearray(), bytearray(), {}, 0, len(save)
    longest = 0x7F + SAVE_COPY_MIN
    while at < n:
        room, size, back = min(longest, n - at), 0, 0
        for was in reversed(seen.get(save[at:at + SAVE_COPY_MIN], ())[-SAVE_LOOKS:]):
            if size == room:
                break
            if save[was:was + size + 1] != save[at:at + size + 1]:
                continue
            while size < room and save[was + size] == save[at + size]:
                size += 1
            back = at - was
        step = max(size, 1)
        for p in range(at, min(at + step, n - SAVE_COPY_MIN + 1)):
            seen.setdefault(save[p:p + SAVE_COPY_MIN], []).append(p)
        if not size:
            plain += save[at:at + 1]
        if plain and (size or len(plain) == 0x80 or at + 1 == n):
            out.append(len(plain) - 1)
            out += plain
            plain = bytearray()
        if size:
            out += struct.pack(">BH", 0x80 + size - SAVE_COPY_MIN, back)
        at += step
        if len(out) >= n:
            break
    out = bytes(out)
    return out if len(out) < n and save_unpack(out, n) == save else save


