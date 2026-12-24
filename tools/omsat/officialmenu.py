"""The official Satiator menu (/menu.bin), offered only when a card has none: both Aether modes need it (it starts
/autoboot.iso). Never bundled: downloaded from info.satiator.net at a pinned version, the zip and the menu.bin inside
both checked against pinned SHA-256s. The Card Manager's Core/Install/OfficialMenu.cs pin (v71, proven on firmware 163)."""
from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

URL = "https://info.satiator.net/menu/satiator_menu000071.zip"
ZIP_SHA256 = "2f94875f6dd87c6774fb83cbb80fb84d24a26839f28e2f21c5ad54c91bc3710b"
BIN_SHA256 = "860053b144984a008aa272847c4c2dcb14d140a72b6cb5957689e164cd9607e9"
VERSION = 71
MAX_BYTES = 4 << 20


class OfficialMenuError(Exception):
    pass


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def kind(root, bin_sha256: str | None = None) -> str:
    """The card's /menu.bin: 'missing', 'official' (the pinned one, by hash) or 'other'."""
    p = Path(root) / "menu.bin"
    try:
        return "missing" if not p.exists() else "official" if _sha(p.read_bytes()) == (bin_sha256 or BIN_SHA256) else "other"
    except OSError:
        return "other"


def http_get(url: str) -> bytes:
    from urllib.request import urlopen
    with urlopen(url, timeout=60) as r:
        return r.read(MAX_BYTES + 1)


def fetch(get=None, zip_sha256: str | None = None, bin_sha256: str | None = None, url: str | None = None) -> bytes:
    """Downloads the zip (get(url) -> bytes; default http_get) and returns its menu.bin, both hashes checked (default:
    the pin)."""
    zip_sha256, bin_sha256, url = zip_sha256 or ZIP_SHA256, bin_sha256 or BIN_SHA256, url or URL
    try:
        z = (get or http_get)(url)
    except OSError as e:
        raise OfficialMenuError(f"the download failed ({e})") from e
    if len(z) > MAX_BYTES or _sha(z) != zip_sha256:
        raise OfficialMenuError("the downloaded zip is not the expected one")
    try:
        with zipfile.ZipFile(io.BytesIO(z)) as zf:
            hits = [i for i in zf.infolist() if not i.is_dir() and i.filename.replace("\\", "/").rsplit("/", 1)[-1].lower() == "menu.bin"]
            if len(hits) != 1:
                raise OfficialMenuError("the zip does not hold exactly one menu.bin")
            if hits[0].file_size > MAX_BYTES:
                raise OfficialMenuError("the zip's menu.bin is too big")
            b = zf.read(hits[0])
    except zipfile.BadZipFile as e:
        raise OfficialMenuError("the downloaded zip does not read") from e
    if _sha(b) != bin_sha256:
        raise OfficialMenuError("the zip's menu.bin is not the expected one")
    return b
