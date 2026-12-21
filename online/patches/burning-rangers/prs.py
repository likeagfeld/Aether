"""PRS (Sonic Team LZ77), as 0.BIN's decompressor 0x060061E8 reads it: the overlays and round files (NOTES.md)."""
def prs(src):
    out = bytearray(); i = 0; ctrl = 0; nb = 0
    def bit():
        nonlocal ctrl, nb, i
        if nb == 0:
            ctrl = src[i]; i += 1; nb = 8
        b = ctrl & 1; ctrl >>= 1; nb -= 1
        return b
    while True:
        if bit():
            out.append(src[i]); i += 1; continue
        if bit():
            lo, hi = src[i], src[i+1]; i += 2
            w = (hi << 8) | lo
            if w == 0: break
            off = (w >> 3) - 0x2000
            n = w & 7
            if n == 0: n = src[i] + 1; i += 1
            else: n += 2
        else:
            n = ((bit() << 1) | bit()) + 2
            off = src[i] - 0x100; i += 1
        for _ in range(n): out.append(out[off])
    return bytes(out), i
