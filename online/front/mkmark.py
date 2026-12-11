#!/usr/bin/env python3

"""Makes aether_mark.c/.h: the Aether Online screen's art and type for screen.c, all 4 bpp VDP1 sprites.

- The background: the menu's Saturn theme gradient, (28,60,140) at the top to (10,20,56) at the bottom (menu/src/theme.c;
  lifted after the first hardware run, near-black read as black on a TV), one colour per line.
- The Aether mark (assets/logo/aether_big_master.png) and the header's AETHER over ONLINE (Montserrat, as the menu's
  wordmark icons, tools/omsat/uifont.py WORDMARKS) as images: each composited on the gradient where screen.c draws it
  and cut to 15 colours plus transparent (a VDP1 colour lookup table).
- Three Noto Sans JP faces (the menu's font, uifont.py) as coverage glyphs: screen.c draws each in a lookup table that
  runs from the colour under the text to the ink, so the text is anti-aliased as in the menu.

The fonts are fetched on demand into build/fonts by tools/omsat (never committed); the output is.
mkmark.py [--preview out.png]"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from omsat import jpfont, uifont  # noqa: E402

SRC = ROOT / "assets" / "logo" / "aether_big_master.png"
SW, SH = 320, 224
TOP, BOT = 0x1C3C8C, 0x0A1438               # the Saturn theme's gradient (menu/src/theme.c "saturn": top, bottom)
MARK_W, MARK_Y = 88, 14
COMPACT_Y = 20                              # AETHER's row when a tall card leaves no room for the mark
WORD_CAP, WORD_WGHT = 13, 300               # AETHER: Montserrat Light, as the menu's header wordmark
ONL_CAP, ONL_WGHT = 7, 500                  # ONLINE: tracked out to AETHER's width
WORD_TOP = (0xE6F5FC, 0x8AA2B8)             # the lockup's text gradient (aether_lockup.svg "tg")
ONL_RGB = 0x78C8FF                          # the theme's highlight
FACES = (("title", 15, 600), ("body", 11, 500), ("small", 9, 500))
CHARS = [chr(c) for c in range(0x20, 0x7F)] + ["\u00b7", "\u2026"]   # then 0x7F = middle dot, 0x80 = ellipsis


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def rgb(x):
    return (x >> 16, (x >> 8) & 255, x & 255)


def bg_at(y):
    return mix(rgb(TOP), rgb(BOT), y / (SH - 1))


def c555(c):
    return 0x8000 | ((c[2] >> 3) << 10) | ((c[1] >> 3) << 5) | (c[0] >> 3)


def quantize(im, y0):
    """RGBA image -> (w8, h, 4 bpp bytes, entries): 15 colours plus transparent."""
    w, h = im.size
    w8 = (w + 7) // 8 * 8
    flat = Image.new("RGB", (w, h))
    for y in range(h):
        row = Image.new("RGBA", (w, 1), bg_at(y0 + y) + (255,))
        row.alpha_composite(im.crop((0, y, w, y + 1)))
        flat.paste(row.convert("RGB"), (0, y))
    src = im.load()
    q = flat.quantize(colors=15, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    qp = q.load()
    idx = [[0] * w8 for _ in range(h)]
    acc = [[0, 0, 0, 0, 0] for _ in range(16)]
    for y in range(h):
        for x in range(w):
            r, g, b, a = src[x, y]
            if a < 20:
                continue
            k = qp[x, y] + 1
            idx[y][x] = k
            e = acc[k]
            e[0] += r * a; e[1] += g * a; e[2] += b * a; e[3] += a; e[4] += 1
    ent = [None] + [((e[0] / e[3], e[1] / e[3], e[2] / e[3]), e[3] / e[4] / 255) if e[4] else ((0, 0, 0), 0)
                    for e in acc[1:]]
    data = bytearray()
    for y in range(h):
        for x in range(0, w8, 2):
            data.append(idx[y][x] << 4 | idx[y][x + 1])
    return w8, h, bytes(data), ent


def place(ent, y0, h):
    """The lookup table for an image standing at row y0: each entry over the gradient at the image's middle row."""
    bg = bg_at(y0 + h // 2)
    return [0] + [c555(tuple(round(c[i] * a + bg[i] * (1 - a)) for i in range(3))) for c, a in ent[1:]]


def mark():
    src = Image.open(SRC).convert("RGBA")
    src = src.crop(src.getbbox())
    h = round(MARK_W * src.height / src.width)
    return src.resize((MARK_W, h), Image.LANCZOS)


def wordmark(text, cap, wght, width=None):
    """text at cap px cap height (uifont.icon_wordmark's rendering), tracked 0.27 cap or out to width; RGBA white."""
    s = 8
    path, why = uifont.ensure_brand_font()
    if not path:
        sys.exit("mkmark: Montserrat: " + why)
    f = ImageFont.truetype(str(path), 100)
    f.set_variation_by_axes([wght])
    bb = f.getbbox("H")
    f = ImageFont.truetype(str(path), round(100 * cap * s / (bb[3] - bb[1])))
    f.set_variation_by_axes([wght])
    adv = [f.getlength(c) for c in text]
    ink = sum(adv[:-1]) + f.getbbox(text[-1])[2]
    track = 0.27 * cap * s if width is None else (width * s - ink) / (len(text) - 1)
    W, H = int(ink + track * (len(text) - 1) + 4 * s), (cap + 2) * s
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    x, top = 1.0 * s, f.getbbox("H")[1]
    for c, a in zip(text, adv):
        d.text((x, s - top), c, font=f, fill=255)
        x += a + track
    x1 = img.getbbox()[2]
    w = -(-x1 // s) + 1
    m = img.crop((0, 0, w * s, H)).resize((w, cap + 2), Image.BOX)
    out = Image.new("RGBA", m.size, (255, 255, 255, 0))
    out.putalpha(m)
    return out


def tint(im, top, bot=None):
    w, h = im.size
    out = Image.new("RGBA", im.size)
    a = im.getchannel("A")
    for y in range(h):
        c = rgb(top) if bot is None else mix(rgb(top), rgb(bot), y / max(1, h - 1))
        out.paste(Image.new("RGBA", (w, 1), c + (255,)), (0, y))
    out.putalpha(a)
    return out


def face(path, px, wght):
    """Coverage glyphs, each w x h nibbles row after row from a byte boundary (screen.c pads them to VDP1's 8 px rows as
    it uploads them: half the bytes on the disc, which the console reads at boot)."""
    f = ImageFont.truetype(str(path), px)
    f.set_variation_by_axes([wght])
    asc, desc = f.getmetrics()
    glyphs, bits, vram, most = [], bytearray(), 0, 0
    for ch in CHARS:
        w, h, xo, yo, adv8, packed = uifont.render_glyph(f, ch)
        if ch == " ":
            adv8 = max(adv8, uifont.MIN_SPACE_ADV8)
        stride = (w + 1) // 2
        nib = []
        for y in range(h):
            row = packed[y * stride:(y + 1) * stride]
            nib += [v for b in row for v in (b >> 4, b & 15)][:w]
        nib += [0] * (len(nib) & 1)
        bits += bytes(nib[i] << 4 | nib[i + 1] for i in range(0, len(nib), 2))
        vram += ((w + 7) // 8 * 8 // 2 * h + 7) // 8 * 8
        most = max(most, (w + 7) // 8 * 8 // 2 * h)
        assert w < 256 and h < 256 and -128 <= xo < 128 and -128 <= yo < 128 and adv8 < 256
        glyphs.append((w, h, xo, yo, adv8))
    assert vram < 65536
    return {"asc": asc, "desc": desc, "glyphs": glyphs, "bits": bytes(bits), "vram": vram, "max": most}


def carr(name, data, ctype="uint8_t", per=16):
    rows = [", ".join("0x%02X" % b for b in data[i:i + per]) for i in range(0, len(data), per)]
    return "static const %s %s[%d] = {\n%s\n};\n" % (ctype, name, len(data), "\n".join("    " + r + "," for r in rows))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preview")
    a = ap.parse_args()
    mk = mark()
    word = tint(wordmark("AETHER", WORD_CAP, WORD_WGHT), *WORD_TOP)
    onl = tint(wordmark("ONLINE", ONL_CAP, ONL_WGHT, width=word.size[0] - 2), ONL_RGB)
    word_y = MARK_Y + mk.size[1] + 6
    onl_y = word_y + word.size[1] + 4
    imgs = (("mark", mk, MARK_Y), ("word", word, word_y), ("online", onl, onl_y))
    places = (("mark", "mark", MARK_Y), ("word", "word", word_y), ("online", "online", onl_y),
              ("word_c", "word", COMPACT_Y), ("online_c", "online", COMPACT_Y + word.size[1] + 4))   # no mark
    noto, why = jpfont.ensure_font()
    if not noto:
        sys.exit("mkmark: Noto Sans JP: " + str(why))
    faces = [(n, face(noto, px, wg)) for n, px, wg in FACES]

    h = ["/* aether_mark.h - made by mkmark.py; do not edit. The Aether Online screen's art and type (screen.c). */",
         "#ifndef AETHER_MARK_INCLUDED", "#define AETHER_MARK_INCLUDED", "", "#include <stdint.h>", "",
         "/* the background gradient, 0xRRGGBB, first line to last (the menu's Saturn theme) */",
         "#define AE_GRAD_TOP 0x%06Xu" % TOP, "#define AE_GRAD_BOT 0x%06Xu" % BOT, "",
         "/* an image: w a multiple of 8, 4 bpp (high nibble left), index 0 transparent */",
         "typedef struct { uint16_t w, h; const uint8_t* bits; } ae_img_t;",
         "/* an image where it stands, with its colours there (its entries composited on the gradient), RGB555 */",
         "typedef struct { const ae_img_t* img; int16_t y; uint16_t lut[16]; } ae_place_t;",
         "/* a glyph: its ink w x h (w 0: none) as nibbles row after row from a byte boundary; offsets from the pen on the",
         " * baseline; the advance in 1/8 px */",
         "typedef struct { uint8_t w, h; int8_t xoff, yoff; uint8_t adv8; } ae_glyph_t;",
         "/* vram: the bytes the face takes in VDP1 VRAM, each glyph padded to 8 px rows and 8-byte aligned */",
         "typedef struct { uint8_t asc, desc; uint16_t vram; const ae_glyph_t* g; const uint8_t* bits; } ae_face_t;",
         "#define AE_GLYPH_MAX %d    /* the most bytes a glyph takes in 8 px rows */" % max(f["max"] for n, f in faces),
         "", "#define AE_CH_DOT \"\\x7F\"            /* the middle dot */",
         "#define AE_CH_ELL \"\\x80\"            /* the ellipsis */", "#define AE_GLYPHS %d" % len(CHARS), ""]
    for n, im, y in imgs:
        h.append("extern const ae_img_t ae_%s;%s/* %dx%d */" % (n, " " * (10 - len(n)), (im.size[0] + 7) // 8 * 8, im.size[1]))
    for n, i, y in places:
        h.append("extern const ae_place_t ae_at_%s;%s/* at y %d */" % (n, " " * (8 - len(n)), y))
    for (n, px, wg), (_, f) in zip(FACES, faces):
        h.append("extern const ae_face_t ae_face_%s;%s/* Noto Sans JP %d px, weight %d */" % (n, " " * (7 - len(n)), px, wg))
    h += ["", "#endif"]
    (HERE / "aether_mark.h").write_text("\n".join(h) + "\n", newline="\n")

    c = ["/* aether_mark.c - made by mkmark.py from assets/logo/aether_big_master.png, Montserrat and Noto Sans JP",
         " * (SIL OFL 1.1: its text is LICENSES/OFL-1.1.txt in Aether, aether/OFL.txt in switchboard's copy); do not edit. */", "", '#include "aether_mark.h"', ""]
    total, ents = 0, {}
    for n, im, y in imgs:
        w8, hh, data, ent = quantize(im, y)
        ents[n] = (ent, hh)
        total += len(data)
        c.append(carr("k_%s" % n, data))
        c.append("const ae_img_t ae_%s = { %d, %d, k_%s };\n" % (n, w8, hh, n))
    for n, i, y in places:
        c.append("const ae_place_t ae_at_%s = { &ae_%s, %d, { %s } };\n" % (
            n, i, y, ", ".join("0x%04X" % v for v in place(ents[i][0], y, ents[i][1]))))
    for n, f in faces:
        total += len(f["bits"]) + 5 * len(f["glyphs"])
        c.append(carr("k_bits_%s" % n, f["bits"]))
        g = ",\n".join("    { %d, %d, %d, %d, %d }" % t for t in f["glyphs"])
        c.append("static const ae_glyph_t k_gl_%s[AE_GLYPHS] = {\n%s\n};\n" % (n, g))
        c.append("const ae_face_t ae_face_%s = { %d, %d, %d, k_gl_%s, k_bits_%s };\n" % (
            n, f["asc"], f["desc"], f["vram"], n, n))
    (HERE / "aether_mark.c").write_text("\n".join(c), newline="\n")
    print("aether_mark.c: mark %dx%d, AETHER %dx%d, ONLINE %dx%d, faces %s; %d B of art and type" % (
        mk.size + word.size + onl.size + (", ".join("%s %d B" % (n, len(f["bits"])) for n, f in faces), total)))
    if a.preview:
        p = Image.new("RGB", (SW, SH))
        for y in range(SH):
            p.paste(bg_at(y), (0, y, SW, y + 1))
        for n, im, y in imgs:
            p.paste(im, ((SW - im.size[0]) // 2, y), im)
        p.resize((SW * 3, SH * 3), Image.NEAREST).save(a.preview)


if __name__ == "__main__":
    main()
