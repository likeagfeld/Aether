"""python -m omsat gather CARD [--apply] [--leave PATH ...]
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .cardscan import FsSource, cue_file_names
from .libidx import is_hidden_name

CLASSIC_FOLDER = "Classic Online"
OLD_CLASSIC_FOLDER = "XBAND & NetLink"   # before 2026-12-17: still this bucket until renamed
AETHER_FOLDER = "AetherOnlineGames"
HOMEBREW_FOLDER = "Online Homebrew"
JAPAN, USA, HOMEBREW = "Japan", "USA", "Homebrew"
MAX_DEPTH = 8                                     # CardScanner.MaxDepth

# kinds (OnlineKind) and targets (BucketTarget)
NONE, CLASSIC, AETHER_ONLINE = "none", "classic", "aether_online"
T_LEAVE, T_JAPAN, T_USA, T_HOMEBREW, T_AETHER, T_ROOT = "leave", "japan", "usa", "homebrew", "aether_online", "root"

_BAD = '<>:"/\\|?*'
_SYNC = bytes([0x00] + [0xFF] * 10 + [0x00])
ART_DIRS = (Path(__file__).resolve().parents[1] / "data" / "online_art",                        # a release's tools/
            Path(__file__).resolve().parents[2] / "manager" / "VibeMenuCardManager.Core" / "Online" / "Art")
ART_NAMES = {CLASSIC_FOLDER: "classic_folder.png", HOMEBREW_FOLDER: "homebrew_folder.png", AETHER_FOLDER: "aether_online_folder.png"}
FOLDER_ART_NAMES = ("FOLDER.PNG", "FOLDER.JPG", "FOLDER.TGA")


def _dir(p: str) -> str:
    i = p.rfind("/")
    return p[:i] if i >= 0 else ""


def _name(p: str) -> str:
    return p[p.rfind("/") + 1:]


def _join(a: str, b: str) -> str:
    return b if a == "" else a + "/" + b


def _same(a: str, b: str) -> bool:
    return a.upper() == b.upper()


def _host(root: Path, sd: str) -> Path:
    return root if sd == "" else root.joinpath(*sd.split("/"))


def clean_folder_name(name: str) -> str:
    """DiscSetOrganizer.CleanFolderName: the characters FAT refuses dropped, no trailing dots or spaces."""
    s = "".join(c for c in (name or "") if c >= " " and c not in _BAD).strip()
    return s.rstrip(". ")


# ---------------- detection ----------------

def _data_track(image: Path) -> Path | None:
    if not image.name.lower().endswith(".cue"):
        return image if image.is_file() else None
    try:
        with open(image, "rb") as f:
            text = f.read(4096).decode("latin-1")
    except OSError:
        return None
    files = cue_file_names(text)
    if not files:
        return None
    p = image.parent / files[0]
    return p if p.is_file() else None


IMAGES = (("AETHER", "SB.BIN", AETHER_ONLINE), ("XBAND", "XBAND.BIN", CLASSIC))   # a switchboard disc's (mkdisc.py), the old


def front_image(track: Path) -> str | None:
    """AETHER_ONLINE when Track 01's ISO9660 root holds AETHER/SB.BIN, CLASSIC when it holds the old front end's image, else None."""
    try:
        with open(track, "rb") as f:
            head = f.read(16)
            size, off = 2048, 0
            if len(head) == 16 and head[:12] == _SYNC:
                size, off = 2352, (24 if head[15] == 2 else 16)
            length = os.fstat(f.fileno()).st_size

            def sector(lba: int) -> bytes:
                at = lba * size + off
                if at + 2048 > length:
                    return b""
                f.seek(at)
                return f.read(2048)

            pvd = sector(16)
            if len(pvd) < 170 or pvd[1:6] != b"CD001":
                return None
            root_lba, root_size = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
            for folder, name, kind in IMAGES:
                d = _find(sector, root_lba, root_size, folder, True)
                if d is not None and _find(sector, d[0], d[1], name, False) is not None:
                    return kind
    except (OSError, struct.error, IndexError):
        pass
    return None


def _find(sector, lba: int, size: int, name: str, is_dir: bool):
    for s in range(min(64, (size + 2047) // 2048)):
        b = sector(lba + s)
        i = 0
        while i + 34 <= len(b):
            ln = b[i]
            if ln == 0:
                break
            if ln < 34 or i + ln > len(b):
                return None
            nl = b[i + 32]
            if 33 + nl > ln:
                return None
            nm = b[i + 33:i + 33 + nl].decode("ascii", "replace").split(";")[0]
            if _same(nm, name) and bool(b[i + 25] & 2) == is_dir:
                return struct.unpack_from("<I", b, i + 2)[0], struct.unpack_from("<I", b, i + 10)[0]
            i += ln
    return None


def detect(image: Path) -> str:
    """aether_online / classic / none for an image (.cue or .iso). Never raises."""
    track = _data_track(Path(image))
    kind = front_image(track) if track is not None else None
    if kind is None:
        return NONE
    if str(image).lower().endswith(".cue"):
        from .online_idx import _reader
        try:
            if _reader()(str(image)) is not None:
                return AETHER_ONLINE
        except (OSError, ValueError, struct.error):
            pass
    return CLASSIC if kind == CLASSIC else NONE


# ---------------- classification ----------------

def is_retail_code(product: str | None) -> bool:
    p = (product or "").strip().upper()
    if not p:
        return False
    d = 0
    while d < len(p) and not ("0" <= p[d] <= "9"):
        d += 1
    if d == len(p) or d > 5:
        return False
    if not all(("A" <= c <= "Z") or c == "-" for c in p[:d]):
        return False
    return any("1" <= c <= "9" for c in p[d:])


def region(product: str | None, area: str | None) -> str:
    """The Classic Online subfolder (or homebrew) for a disc's header; product None = no header."""
    if product is None or not is_retail_code(product):
        return T_HOMEBREW
    a = (area or "").upper()
    j, u = "J" in a, "U" in a
    if j and not u:
        return T_JAPAN
    if u and not j:
        return T_USA
    p = product.strip().upper()
    if p.startswith(("GS-", "HSS-", "SG-", "GS ")):
        return T_JAPAN
    if p.startswith("T-") and p.rstrip().endswith("G"):
        return T_JAPAN
    return T_USA


def target_for(kind: str, product, area) -> str:
    return T_AETHER if kind == AETHER_ONLINE else region(product, area)


def folder_of(t: str) -> str | None:
    return {T_JAPAN: CLASSIC_FOLDER + "/" + JAPAN, T_USA: CLASSIC_FOLDER + "/" + USA, T_HOMEBREW: HOMEBREW_FOLDER,
            T_AETHER: AETHER_FOLDER, T_ROOT: ""}.get(t)


def bucket_of(sd_path: str) -> str:
    p = sd_path.lstrip("/")
    if "/" not in p:
        return NONE
    top = p.split("/")[0]
    return (CLASSIC if _same(top, CLASSIC_FOLDER) or _same(top, OLD_CLASSIC_FOLDER) else AETHER_ONLINE if _same(top, AETHER_FOLDER)
            else "homebrew" if _same(top, HOMEBREW_FOLDER) else NONE)


def is_user_net_folder(name: str) -> bool:
    return name.startswith("!") and ("NET" in name.upper() or "XBAND" in name.upper())


def clean_name(name: str) -> str:
    s = name.strip().lstrip("!_ ").rstrip("!_ ")
    s = clean_folder_name(s)
    return s if s else clean_folder_name(name)


def move_for(image_path: str, own_folder: bool, folder: str, name: str | None = None) -> tuple[str, str, bool]:
    if own_folder and _dir(image_path) != "":
        return _dir(image_path), _join(folder, name or _name(_dir(image_path))), True
    base = _name(image_path)
    stem = clean_folder_name(base[:base.rfind(".")] if "." in base else base)
    return image_path, _join(folder, name or (stem or "Game")), False


def free_name(root: Path, parent: str, name: str, taken: set[str]) -> str:
    n, k = name, 2
    while n_taken(root, _join(parent, n), taken):
        n = f"{name} ({k})"
        k += 1
    return n


def n_taken(root: Path, sd: str, taken: set[str]) -> bool:
    return sd.upper() in taken or _host(root, sd).exists()


# ---------------- the plan ----------------

@dataclass
class Plan:
    steps: list = field(default_factory=list)          # ("mkdir", "", to) / ("move", from, to)
    errors: list = field(default_factory=list)
    images: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def remap(self, path: str) -> str:
        for kind, frm, to in self.steps:
            if kind != "move":
                continue
            if path == frm:
                path = to
            elif path.startswith(frm + "/"):
                path = to + path[len(frm):]
        return path


def files_of(root: Path, image: str) -> list[str]:
    """The image and every file its .cue names in the same folder (by the names on the card)."""
    out = [_name(image)]
    if not image.lower().endswith(".cue"):
        return out
    h = _host(root, _dir(image))
    names = [n for n in os.listdir(h) if (h / n).is_file()] if h.is_dir() else []
    for f in FsSource(root).cue_files(image):
        real = next((n for n in names if _same(n, f)), None)
        if real is not None and not any(_same(x, real) for x in out):
            out.append(real)
    return out


def plan(root: Path, moves, taken: set[str] | None = None) -> Plan:
    """moves: (from, to, folder) -- a folder moved whole, or an image's files into the new folder `to`."""
    root = Path(root)
    p = Plan()
    made: set[str] = set()
    dests: set[str] = set()

    def exists(sd):
        return _host(root, sd).exists()

    def ensure_dir(sd):
        if sd == "" or sd.upper() in made or _host(root, sd).is_dir():
            return
        ensure_dir(_dir(sd))
        if _host(root, sd).is_file():
            p.errors.append(f"{sd} is a file on the card, not a folder")
            return
        p.steps.append(("mkdir", "", sd))
        made.add(sd.upper())

    def free(sd):
        if sd.upper() in dests or (taken is not None and sd.upper() in taken):
            p.errors.append(f"two moves would land on {sd}")
            return False
        if exists(sd):
            p.errors.append(f"{sd} already exists on the card (nothing is ever moved onto it)")
            return False
        dests.add(sd.upper())
        return True

    src = FsSource(root)
    for frm0, to, folder in moves:
        frm = p.remap(frm0)
        if not exists(frm):
            p.errors.append(f"{frm0} is not on the card")
            continue
        if folder and (_same(to, frm) or to.upper().startswith((frm + "/").upper())):
            p.errors.append(f"{frm0} cannot move into itself")
            continue
        if len(to.split("/")) > MAX_DEPTH:
            p.errors.append(f"{to} is more than {MAX_DEPTH} folders deep, where the card scan stops")
            continue
        if is_hidden_name(_name(to), _dir(to) == ""):
            p.errors.append(f"\"{_name(to)}\" is a name the card scan hides")
            continue
        ensure_dir(_dir(to))
        if folder:
            if not free(to):
                continue
            h = _host(root, frm)
            rels = []
            if h.is_dir():
                for dp, _, fs in os.walk(h):
                    for f in fs:
                        rels.append(os.path.relpath(os.path.join(dp, f), h).replace(os.sep, "/"))
            deepest = max((len(r.split("/")) for r in rels), default=0)
            if len(to.split("/")) + deepest - 1 > MAX_DEPTH:
                p.errors.append(f"{frm0} has folders inside it that would end up more than {MAX_DEPTH} deep in {to}")
            for r in rels:
                if len(_join(to, r).encode("utf-8")) > 255:
                    p.errors.append(f"{_join(to, r)} would be longer than the 255 bytes a card path can have")
                    break
            p.steps.append(("move", frm, to))
        else:
            fl = files_of(root, frm)
            if frm.lower().endswith(".cue") and len(fl) - 1 < len({c.upper() for c in src.cue_files(frm)}):
                p.errors.append(f"{frm0} names a track file that is not beside it")
                continue
            if to.upper() not in made:
                if not free(to):
                    continue
                p.steps.append(("mkdir", "", to))
                made.add(to.upper())
            for f in fl:
                t = _join(to, f)
                if len(t.encode("utf-8")) > 255:
                    p.errors.append(f"{t} would be longer than the 255 bytes a card path can have")
                if free(t):
                    p.steps.append(("move", _join(_dir(frm), f), t))
        p.images[frm0] = p.remap(frm0)
    return p


# ---------------- the Gather list ----------------

@dataclass
class Disc:
    path: str
    kind: str
    product: str | None        # None: no readable header
    area: str | None = None


@dataclass
class GatherItem:
    frm: str
    folder: bool
    name: str
    target: str
    discs: int
    why: str


def _is_sub_name(n: str) -> bool:
    return _same(n, JAPAN) or _same(n, USA) or _same(n, HOMEBREW)


def gather(root: Path, discs: list[Disc]) -> list[GatherItem]:
    """An item whose move would not work defaults to Leave, with the reason."""
    root = Path(root)
    live = [d for d in discs if bucket_of(d.path) == NONE]

    def in_user_folder(pth):
        return "/" in pth and is_user_net_folder(pth.split("/")[0])

    def target_of(d):
        if d.kind != NONE:
            return target_for(d.kind, d.product, d.area)
        return region(d.product, d.area) if in_user_folder(d.path) else None

    items: list[GatherItem] = []
    taken: set[str] = set()

    def add(frm, folder, t, n, why, own_folder):
        parent = folder_of(t)
        mv = (frm, "", True) if folder else move_for(frm, own_folder, parent)
        base = clean_name(_name(frm)) if folder else _name(mv[1])
        name = free_name(root, parent, base, taken)
        to = _join(parent, name)
        check = plan(root, [(frm, to, True)] if folder else [(mv[0], to, mv[2])])
        taken.add(to.upper())
        items.append(GatherItem(mv[0], mv[2], name, t if check.ok else T_LEAVE, n,
                                why if check.ok else why + "; can't move: " + "; ".join(check.errors)))

    def why_of(ds):
        if any(d.kind == AETHER_ONLINE for d in ds):
            return "Aether Online disc (its online front end has the Aether payload)"
        if all(d.kind == CLASSIC for d in ds):
            return "a classic online front end on the disc"
        return ("in your NetLink folder; region from its header" if any(is_retail_code(d.product) for d in ds)
                else "in your NetLink folder; no retail product code (homebrew)")

    def group(folder):
        under = [d for d in live if d.path.startswith(folder + "/")]
        targets = [target_of(d) for d in under]
        if not under or all(t is None for t in targets):
            return
        region_inside = any(any(_is_sub_name(x) for x in d.path[len(folder):].split("/")[:-1]) for d in under)
        whole = (all(t is not None for t in targets) and len(set(targets)) == 1 and not region_inside
                 and not _is_sub_name(clean_name(_name(folder))))
        if whole:
            add(folder, True, targets[0], len(under), why_of(under), False)
            return
        subs = sorted({_join(folder, d.path[len(folder) + 1:].split("/")[0]) for d in under
                       if "/" in d.path[len(folder) + 1:]}, key=lambda s: s.upper())
        for s in subs:
            group(s)
        for d in under:
            if _dir(d.path) == folder and (t := target_of(d)) is not None:
                add(d.path, False, t, 1, why_of([d]), False)

    for top in sorted({d.path.split("/")[0] for d in live if "/" in d.path}, key=lambda s: s.upper()):
        group(top)
    for d in live:
        if "/" not in d.path and (t := target_of(d)) is not None:
            add(d.path, False, t, 1, why_of([d]), False)
    return items


def card_discs(root: Path) -> list[Disc]:
    """Every game image the card scan sees, with its online kind and header."""
    from .cardscan import scan
    root = Path(root)
    res = scan(FsSource(root), [], {}, 0)
    out = []
    for e in res.entries:
        sid = res.sysids.get(e.path)
        out.append(Disc(e.path, detect(_host(root, e.path)), sid.product if sid else None, sid.area if sid else None))
    return out


# ---------------- carrying the moves out ----------------

def _remap_list(text: str, m) -> str:
    out = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        out.append(raw if not raw or raw.startswith("#") else m(raw))
    return "\n".join(out)


def _remap_useredit(text: str, m) -> str:
    out, section = [], ""
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
        elif section in ("MATCH", "DISCSETS") and line and not line.startswith("#") and "=" in line:
            eq = line.rfind("=")
            raw = m(line[:eq].strip()) + "=" + line[eq + 1:].strip()
        out.append(raw)
    return "\n".join(out)


def folder_art(bucket_folder: str) -> bytes | None:
    for d in ART_DIRS:
        p = d / ART_NAMES[bucket_folder]
        if p.is_file():
            return p.read_bytes()
    return None


def execute(root: Path, p: Plan, log: list[str]) -> None:
    root = Path(root)
    if not p.ok:
        raise ValueError("the plan has errors: " + "; ".join(p.errors))
    done: list[tuple[Path, Path]] = []
    made: list[Path] = []
    try:
        for kind, frm, to in p.steps:
            if kind == "mkdir":
                d = _host(root, to)
                d.mkdir()
                made.append(d)
            else:
                a, b = _host(root, frm), _host(root, to)
                os.rename(a, b)
                done.append((a, b))
            log.append(f"{kind} {frm + ' -> ' if frm else ''}{to}")
    except OSError as e:
        for a, b in reversed(done):
            try:
                os.rename(b, a)
            except OSError:
                log.append(f"could not move {b} back to {a}: put it back by hand")
        for d in reversed(made):
            try:
                d.rmdir()
            except OSError:
                pass
        raise SystemExit(f"gather stopped ({e}); every move was undone")
    aether = root / "aether"
    for name, fix in (("FAVS.TXT", _remap_list), ("RECENT.TXT", _remap_list), ("USEREDIT.INI", _remap_useredit)):
        f = aether / name
        if f.is_file():
            old = f.read_bytes().decode("utf-8", "replace")
            new = fix(old, p.remap)
            if new != old.replace("\r\n", "\n"):
                tmp = f.with_name(name + ".omsat-new")
                tmp.write_bytes(new.encode("utf-8"))
                os.replace(tmp, f)
                log.append(f"paths updated in /aether/{name}")
    for top in (CLASSIC_FOLDER, AETHER_FOLDER, HOMEBREW_FOLDER):
        d = root / top
        touched = any(k == "move" and (bucket_of(to) != NONE and _same(to.split("/")[0], top)) for k, _, to in p.steps)
        if not touched or not d.is_dir() or any(n.upper() in FOLDER_ART_NAMES for n in os.listdir(d)):
            continue
        art = folder_art(top)
        if art is not None:
            (d / "FOLDER.PNG").write_bytes(art)
            log.append(f"folder art: /{top}/FOLDER.PNG")
