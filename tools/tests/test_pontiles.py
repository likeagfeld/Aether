import io
import struct
import zlib

import pytest
from PIL import Image

from omsat import artpak, pontiles


def _pillow_tile(h: bytes) -> list[int]:
    """the popup's 2 x 2 average at 2.5:1 (pon.c out_row), written again here from the hero"""
    px = struct.unpack(">25600H", h)
    out = []
    for y in range(64):
        for x in range(64):
            cs = [px[(y * 5 // 2 + dy) * 160 + x * 5 // 2 + dx] for dy in (0, 1) for dx in (0, 1)]
            cs = [c for c in cs if c & 0x8000]
            if not cs:
                out.append(0)
                continue
            n = len(cs)
            ch = [sum(c >> s & 31 for c in cs) for s in (0, 5, 10)]
            ch = [(v + 2) >> 2 if n == 4 else (v + n // 2) // n for v in ch]
            out.append(0x8000 | ch[2] << 10 | ch[1] << 5 | ch[0])
    return out


@pytest.mark.parametrize("name", pontiles.NAMES)
def test_bake_is_a_fresh_conversion_of_the_shipped_logo(name):
    png = (pontiles.ART / f"{name}_folder.png").read_bytes()
    b = pontiles.bake(png, name)
    ref = artpak.encode_cover(Image.open(io.BytesIO(png)), (160, 160))
    assert b["hero"] == ref
    assert b["crc"] == zlib.crc32(ref)
    assert b["tile"] == _pillow_tile(ref)
    pal, idx = b["pal"], pontiles.unpackbits(b["rle"], 64 * 64)
    assert [pal[i] for i in idx] == b["tile"]
    # the row a card built from this logo carries: hero-only, square, 160 x 160, blob_crc the bake's
    pak = artpak.write_artpak([artpak.ArtEntry(artpak.folder_art_key("AetherOnlineGames"), 0, None,
                                               Image.open(io.BytesIO(png)), None, 0)], 20261203)
    (row,) = artpak.read_artpak(pak)
    assert (row["flags"], row["hero_w"], row["hero_h"], row["blob_crc"]) == (
        artpak.F_HERO | artpak.F_SQUARE, 160, 160, b["crc"])
    assert artpak.get_blob(pak, row, "hero") == b["hero"]


def test_generated_source_carries_every_bake():
    bs = pontiles.bakes()
    src = pontiles.c_source(bs)
    for b in bs:
        assert f"0x{b['crc']:08X}u, {len(b['pal'])}u, {len(b['rle'])}u" in src
    assert len({b["crc"] for b in bs}) == 3


def _png(img: Image.Image) -> bytes:
    f = io.BytesIO()
    img.save(f, "PNG")
    return f.getvalue()


def test_decoder_matches_pillow_on_every_filter_and_alpha():
    img = Image.new("RGBA", (160, 160))
    img.putdata([((x * 7) & 255, (y * 3) & 255, (x ^ y) & 255, 255 if (x + y) % 5 else 40)
                 for y in range(160) for x in range(160)])
    data = _png(img)
    assert pontiles.hero(data) == artpak.encode_cover(img, (160, 160))


def test_a_changed_logo_changes_the_crc_and_a_wrong_size_fails():
    png = (pontiles.ART / "classic_folder.png").read_bytes()
    img = Image.open(io.BytesIO(png)).convert("RGB")
    img.putpixel((80, 80), (255, 0, 255))
    assert pontiles.bake(_png(img))["crc"] != pontiles.bake(png)["crc"]
    with pytest.raises(ValueError, match="160 x 160"):
        pontiles.hero(_png(img.resize((128, 200))))
