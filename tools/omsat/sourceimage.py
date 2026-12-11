from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path

RAW, USER = 2352, 2048

_FILE = re.compile(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))\s*(\S*)', re.I)
_TRACK = re.compile(r"^\s*TRACK\s+(\d+)\s+(\S+)", re.I)
_INDEX = re.compile(r"^\s*INDEX\s+(\d+)\s+(\d+):(\d+):(\d+)", re.I)
_EXTRA = re.compile(r"^\s*(FLAGS|PREGAP|POSTGAP|ISRC)\b", re.I)


@dataclass
class Track:
    no: int
    mode: str
    file: Path
    file_type: str
    offset: int
    length: int
    iso: bool
    indices: list            # [(index number, frames from the track's own start)]
    extra: list
    whole_file: bool

    @property
    def raw_length(self) -> int:
        return self.length // USER * RAW if self.iso else self.length


@dataclass
class SourceImage:
    path: Path
    kind: str
    tracks: list = field(default_factory=list)

    @property
    def track1(self) -> Track:
        return self.tracks[0]

    def read_track1(self) -> bytes:
        """Track 01 as raw 2,352-byte sectors (rebuilt from user data for an .iso)."""
        t = self.track1
        with open(t.file, "rb") as f:
            f.seek(t.offset)
            data = f.read(t.length)
        if len(data) != t.length:
            raise OSError(f"{t.file.name} is shorter than its cue says")
        if not t.iso:
            return data
        from .mode1 import mode1_sector
        return b"".join(mode1_sector(i, data[i * USER:(i + 1) * USER]) for i in range(len(data) // USER))

    def track1_crc(self) -> int:
        return zlib.crc32(self.read_track1()) & 0xFFFFFFFF

    def made_cue(self, track1_file: str, names: dict[int, str]) -> str:
        out = []
        for t in self.tracks:
            name = track1_file if t.no == 1 else names[t.no]
            out.append(f'FILE "{name}" {"BINARY" if t.no == 1 else t.file_type}\r\n')
            out.append(f"  TRACK {t.no:02d} {t.mode}\r\n")
            out += [f"    {e}\r\n" for e in t.extra]
            out += [f"    INDEX {no:02d} {_msf(fr)}\r\n" for no, fr in t.indices]
        return "".join(out)


def _msf(frames: int) -> str:
    return f"{frames // 4500:02d}:{frames // 75 % 60:02d}:{frames % 75:02d}"


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return -1


def open_image(path) -> SourceImage | None:
    """A .cue, .ccd or .iso as tracks; None when it does not read as a data disc."""
    path = Path(path)
    try:
        ext = path.suffix.lower()
        return _cue(path) if ext == ".cue" else _ccd(path) if ext == ".ccd" else _iso(path) if ext == ".iso" else None
    except (OSError, ValueError, OverflowError):
        return None


def _iso(path: Path):
    n = _size(path)
    if n <= 0 or n % USER:
        return None
    return SourceImage(path, "TOSEC .iso", [Track(1, "MODE1/2352", path, "BINARY", 0, n, True, [(1, 0)], [], True)])


def _cut(ts, size):
    """(start, end) of each track in its file: the first at 0, the others at INDEX 00, else 01."""
    starts = [0 if i == 0 else t["index"].get(0, t["index"].get(1, 0)) for i, t in enumerate(ts)]
    return starts


def _cue(path: Path):
    text = path.read_bytes().decode("latin-1")
    if len(text) > 1 << 20:
        return None
    files = []
    for raw in text.replace("\r", "").split("\n"):
        if m := _FILE.match(raw):
            name = m.group(1) if m.group(1) is not None else m.group(2)
            files.append((path.parent / name.replace("\\", "/"), m.group(3).upper(), []))
        elif (m := _TRACK.match(raw)) and files:
            files[-1][2].append({"no": int(m.group(1)), "mode": m.group(2).upper(), "index": {}, "extra": []})
        elif (m := _INDEX.match(raw)) and files and files[-1][2]:
            fr = (int(m.group(2)) * 60 + int(m.group(3))) * 75 + int(m.group(4))
            files[-1][2][-1]["index"][int(m.group(1))] = fr
        elif _EXTRA.match(raw) and files and files[-1][2]:
            files[-1][2][-1]["extra"].append(raw.strip())
    out, merged = [], False
    for file, ftype, ts in files:
        size = _size(file)
        if size < 0:
            return None
        if not ts:
            continue
        iso = ts[0]["mode"] == "MODE1/2048"
        if iso and len(ts) > 1:
            return None
        ss = USER if iso else RAW
        starts = _cut(ts, size)
        if len(ts) > 1:
            merged = True
        for i, t in enumerate(ts):
            start, end = starts[i] * ss, (starts[i + 1] * ss if i + 1 < len(ts) else size)
            if end < start or end > size:
                return None
            idx = [(k, v - starts[i]) for k, v in sorted(t["index"].items())] or [(1, 0)]
            out.append(Track(t["no"], "MODE1/2352" if iso else t["mode"], file, ftype or "BINARY", start, end - start, iso,
                             idx, t["extra"], len(ts) == 1))
    if not out or out[0].no != 1 or not out[0].mode.startswith("MODE1"):
        return None
    return SourceImage(path, "TOSEC .iso" if out[0].iso else "merged .bin" if merged else "cue", out)


def _ccd(path: Path):
    img = path.with_suffix(".img")
    size = _size(img)
    if size <= 0:
        return None
    ts, cur = [], None
    for raw in path.read_bytes().decode("latin-1").replace("\r", "").split("\n"):
        line = raw.strip()
        if line.upper().startswith("[TRACK ") and line.endswith("]"):
            cur = {"no": int(line[7:-1].strip()), "mode": "", "index": {}}
            ts.append(cur)
        elif line.startswith("["):
            cur = None
        elif cur is not None and line.count("=") == 1:
            k, v = (x.strip() for x in line.split("="))
            k = k.upper()
            if k == "MODE":
                cur["mode"] = {"0": "AUDIO", "1": "MODE1/2352", "2": "MODE2/2352"}.get(v, "?")
            elif k.startswith("INDEX "):
                cur["index"][int(k[6:])] = int(v)
    ts.sort(key=lambda t: t["no"])
    if not ts or ts[0]["no"] != 1 or ts[0]["mode"] != "MODE1/2352":
        return None
    starts = _cut(ts, size)
    out = []
    for i, t in enumerate(ts):
        start, end = starts[i] * RAW, (starts[i + 1] * RAW if i + 1 < len(ts) else size)
        if end < start or end > size:
            return None
        idx = [(k, v - starts[i]) for k, v in sorted(t["index"].items()) if v - starts[i] >= 0] or [(1, 0)]
        out.append(Track(t["no"], t["mode"], img, "BINARY", start, end - start, False, idx, [], len(ts) == 1))
    return SourceImage(path, "CloneCD .img", out)


def track_names(folder: str, track1_file: str, img: SourceImage) -> dict[int, str]:
    """Each other track's file name in a made disc's folder (a whole file keeps its name, a cut one is
    "<folder> (Track NN).bin"), as the Card Manager's SourceImage names them; ValueError for an image that cannot be cut."""
    names: dict[int, str] = {}
    for t in img.tracks[1:]:
        if not t.whole_file and t.file_type.upper() != "BINARY":
            raise ValueError(f"{t.file.name} ({t.file_type}) holds several tracks: convert the image to .cue/.bin first")
        name = t.file.name if t.whole_file else f"{folder} (Track {t.no:02d}).bin"
        if name.lower() == track1_file.lower() or name in names.values():
            raise ValueError(f"the image has two tracks called {name}")
        names[t.no] = name
    return names
