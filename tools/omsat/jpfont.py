"""Noto Sans JP (Google, SIL Open Font License 1.1) for JP-title bitmaps (spec §5.2, §8.1 TitleRenderer).
Downloaded on demand to build/fonts/ together with its OFL.txt. If it is unavailable, the builder skips JP bitmaps
and leaves ART.PAK flag bit2 clear, and the report says why.

revised: over-long JP titles are scaled horizontally, never cropped (spec §8.1
"wrap or scale"), but the scale target is the menu's actual JP display panel width, not the contract's
absolute field cap. menu/src/omlayout.h defines OM_JP_CANVAS_W = 160 (plan Q10: "the menu's JP panel is
160 px wide"), and menu/src/artpak.c:123 rejects jp_w > OM_JP_CANVAS_W on the real console; 320 is only
spec §5.2's field maximum (the u16 width byte's absolute ceiling), never the console's actual display
width. OM_JP_CANVAS_W below is the single Python-side source of truth for this number, so this file and
omlayout.h cannot silently drift apart."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

NOTO_URL = "https://github.com/google/fonts/raw/main/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf"
OFL_URL = "https://github.com/google/fonts/raw/main/ofl/notosansjp/OFL.txt"
DEFAULT = Path(__file__).resolve().parents[2] / "build" / "fonts" / "NotoSansJP[wght].ttf"

OM_JP_CANVAS_W = 160   # menu/src/omlayout.h OM_JP_CANVAS_W -- keep these two in sync by hand


def _fetch(url: str) -> bytes:
    import urllib.request
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def usable(path: Path) -> bool:
    try:
        return ImageFont.truetype(str(path), 14).getbbox("日本語")[2] > 0
    except Exception:
        return False


def ensure_font(path=None, download=True, fetch=_fetch, default: Path = DEFAULT):
    p = Path(path) if path else default
    if p.exists() and usable(p):
        return p, "cached"
    if path:
        return None, f"font not usable at {p}"
    if not download:
        return None, f"font missing at {p} (download disabled)"
    try:
        data = fetch(NOTO_URL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        (p.parent / "OFL.txt").write_bytes(fetch(OFL_URL))
    except Exception as e:  # network, HTTP or filesystem: reported, never raised
        return None, f"download failed: {type(e).__name__}: {e}"
    return (p, "downloaded") if usable(p) else (None, "downloaded file is not a usable font")


def _font(path: Path, px: int):
    f = ImageFont.truetype(str(path), px)
    try:
        f.set_variation_by_axes([400])   # Regular weight on the variable font, when supported
    except Exception:
        pass
    return f


def _pack_4bpp(img) -> bytes:
    px = list(img.getdata())
    data = bytearray()
    for i in range(0, len(px), 2):
        data.append(((px[i] >> 4) << 4) | (px[i + 1] >> 4))
    return bytes(data)


BASELINE = {14: 13, 13: 13, 12: 13, 11: 12, 10: 12}
_PAD = 32          # canvas margin above and below the bitmap: ink is located, never lost, before it is placed


def _place(text: str, f, px: int, width: int, height: int):
    """The text at size px on a canvas `width` wide, baseline at BASELINE[px] (+ (height - 16) // 2)."""
    tall = Image.new("L", (width, height + 2 * _PAD))
    ImageDraw.Draw(tall).text((0, _PAD + BASELINE[px] + (height - 16) // 2), text, fill=255, font=f, anchor="ls")
    bb = tall.getbbox()
    if not bb:
        return None
    top, bot = bb[1] - _PAD, bb[3] - _PAD
    if bot - top > height:
        return False
    dy = -top if top < 0 else height - bot if bot > height else 0
    return tall.crop((0, _PAD - dy, width, _PAD - dy + height)), bb[2]


class TooTall(ValueError):
    """The title's ink is taller than the bitmap even at 10 px."""


def render_jp(text: str, font_path: Path, max_w: int = OM_JP_CANVAS_W, height: int = 16):
    for px in (14, 13, 12, 11, 10):
        f = _font(font_path, px)
        if f.getbbox(text)[2] > max_w:
            continue
        r = _place(text, f, px, 1024, height)
        if r is None:
            return None, False
        if r is False:
            continue
        img, right = r
        w = min(max_w, (right + 7) // 8 * 8)
        return (w, height, _pack_4bpp(img.crop((0, 0, w, height)))), False

    f = _font(font_path, 10)
    bw = max(1, f.getbbox(text)[2])
    r = _place(text, f, 10, bw, height)
    if r is None:
        return None, False
    if r is False:
        raise TooTall(f"JP title ink is over {height} rows even at 10 px")
    img, right = r
    ink = img.crop((0, 0, right, height))          # trims only blank margin past the ink, never content
    scaled_img = ink.resize((max_w, height), Image.LANCZOS)
    return (max_w, height, _pack_4bpp(scaled_img)), True
