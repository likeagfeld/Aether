"""Where Aether's own image is on a card (omsat.menuimage, the twin of the Card Manager's MenuImage and the menu's
menu/src/menuimg.h): /aether/Aether.iso when launched from another menu, else /autoboot.iso; only an Aether image
counts. And the official Satiator menu (omsat.officialmenu, OfficialMenu.cs's pin): a fake fetch, never the network."""
import hashlib
import io
import zipfile

import pytest

from omsat import menuimage, officialmenu
from omsat.iphdr import make_system_id


def aether(build="Aether 0.3 test"):
    return make_system_id(title="AETHER", product="OMSAT-MENU") + bytes(2048) + build.encode() + b"\0"


def kai():
    return make_system_id(title="PSEUDO SATURN KAI", product="KAI") + bytes(512)


def put(root, rel, b):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)


def test_no_aether_image_means_no_mode(tmp_path):
    assert menuimage.active(tmp_path) is None and menuimage.mode(tmp_path) is None
    put(tmp_path, "autoboot.iso", kai())                         # another menu alone: still no Aether
    assert menuimage.active(tmp_path) is None and menuimage.mode(tmp_path) is None
    put(tmp_path, "aether/Aether.iso", b"short")                 # unreadable: not Aether
    assert menuimage.mode(tmp_path) is None


def test_the_alt_image_comes_first(tmp_path):
    put(tmp_path, "autoboot.iso", aether())
    assert (menuimage.active(tmp_path), menuimage.mode(tmp_path)) == ("autoboot.iso", "main")
    put(tmp_path, "aether/Aether.iso", aether())
    assert (menuimage.active(tmp_path), menuimage.mode(tmp_path)) == ("aether/Aether.iso", "other-menu")
    put(tmp_path, "autoboot.iso", kai())
    assert menuimage.mode(tmp_path) == "other-menu"
    put(tmp_path, "autoboot.iso", make_system_id(title="VIBEMENU", product="OMSAT-MENU"))   # before the rename too
    (tmp_path / "aether" / "Aether.iso").unlink()
    assert menuimage.mode(tmp_path) == "main"


def test_the_other_menus_backup_is_the_newest_non_aether_one_and_restorable_only_when_autoboot_is_free(tmp_path):
    assert menuimage.other_menu_backup(tmp_path) is None
    put(tmp_path, "autoboot.iso.bak-20261101-100000", kai())
    put(tmp_path, "autoboot.iso.bak-20261201-100000", aether())
    put(tmp_path, "autoboot.iso.bak-20261001-100000", kai())
    assert menuimage.other_menu_backup(tmp_path) == "autoboot.iso.bak-20261101-100000"
    assert menuimage.restorable_backup(tmp_path) == "autoboot.iso.bak-20261101-100000"     # no /autoboot.iso
    put(tmp_path, "autoboot.iso", aether())
    assert menuimage.restorable_backup(tmp_path) == "autoboot.iso.bak-20261101-100000"     # Aether's own: it moves
    put(tmp_path, "autoboot.iso", kai())
    assert menuimage.restorable_backup(tmp_path) is None                                  # another menu: never replaced


BIN = b"a stand-in for the official menu.bin" + bytes(100)


def _zip(*entries):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in entries:
            z.writestr(n, d)
    return b.getvalue()


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def test_the_pin_is_v71_from_info_satiator_net():
    assert officialmenu.URL == "https://info.satiator.net/menu/satiator_menu000071.zip"
    assert officialmenu.ZIP_SHA256 == "2f94875f6dd87c6774fb83cbb80fb84d24a26839f28e2f21c5ad54c91bc3710b"
    assert officialmenu.BIN_SHA256 == "860053b144984a008aa272847c4c2dcb14d140a72b6cb5957689e164cd9607e9"
    assert officialmenu.VERSION == 71


def test_fetch_checks_both_hashes_and_returns_menu_bin():
    z = _zip(("menu.bin", BIN))
    asked = []
    get = lambda url: asked.append(url) or z
    assert officialmenu.fetch(get, zip_sha256=_sha(z), bin_sha256=_sha(BIN)) == BIN
    assert asked == [officialmenu.URL]
    with pytest.raises(officialmenu.OfficialMenuError, match="zip"):
        officialmenu.fetch(get, zip_sha256="0" * 64, bin_sha256=_sha(BIN))
    with pytest.raises(officialmenu.OfficialMenuError, match="menu.bin"):
        officialmenu.fetch(get, zip_sha256=_sha(z), bin_sha256="0" * 64)


def test_fetch_refuses_no_or_two_menu_bins_and_a_failed_download():
    for z in (_zip(("readme.txt", BIN)), _zip(("menu.bin", BIN), ("x/MENU.BIN", BIN))):
        with pytest.raises(officialmenu.OfficialMenuError):
            officialmenu.fetch(lambda url: z, zip_sha256=_sha(z), bin_sha256=_sha(BIN))

    def offline(url):
        raise OSError("offline")
    with pytest.raises(officialmenu.OfficialMenuError, match="download failed"):
        officialmenu.fetch(offline)


def test_kind_tells_missing_official_and_other(tmp_path):
    assert officialmenu.kind(tmp_path) == "missing"
    (tmp_path / "menu.bin").write_bytes(b"somebody's own menu")
    assert officialmenu.kind(tmp_path) == "other"
    assert officialmenu.kind(tmp_path, bin_sha256=_sha(b"somebody's own menu")) == "official"
