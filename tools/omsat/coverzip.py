from __future__ import annotations

import io
import re
import zipfile
from pathlib import PurePosixPath

from PIL import Image

# DEVIATION (genuine bug, found on the real 1.6 GB archive): an earlier version matched
# `n.startswith(("JAPAN/", "US/", "EU/"))`, which assumes the region directories sit at the zip root.
REGION_NAMES = {"JAPAN", "US", "EU"}
_REGION_OF_DIR = {"JAPAN": "(japan)", "US": "(usa)", "EU": "(europe)"}
_EXT = (".png", ".jpg", ".jpeg")
_BRACKETS = re.compile(r"\s*\[[^\]]*\]")
_LAST_PAREN = re.compile(r"\s*\([^)]*\)$")
_DISC = re.compile(r"\(disc (\d+)\)", re.I)


def norm_stem(name: str) -> str:
    stem = PurePosixPath(name).name
    for ext in _EXT + (".cue", ".iso"):
        if stem.lower().endswith(ext):
            stem = stem[: -len(ext)]
            break
    stem = _BRACKETS.sub("", stem)
    return " ".join(stem.lower().split())


class CoverZip:
    def __init__(self, path):
        self.zf = zipfile.ZipFile(path)
        self.index: dict[str, list[str]] = {}
        for n in self.zf.namelist():
            parts = n.split("/")
            if len(parts) >= 2 and parts[-2] in REGION_NAMES and n.lower().endswith(_EXT):
                self.index.setdefault(norm_stem(n), []).append(n)
        self.indexed = sum(len(v) for v in self.index.values())
        self.ambiguous = 0
        self.resolved = 0

    def _resolve(self, hits: list[str]) -> str | None:
        for h in hits:
            parts = h.split("/")
            if _REGION_OF_DIR.get(parts[-2], "-") in parts[-1].lower():
                return h
        if len({self.zf.getinfo(h).CRC for h in hits}) == 1:
            return sorted(hits)[0]
        return None

    def find(self, image_stem: str) -> str | None:
        s = norm_stem(image_stem)
        while s:
            hits = self.index.get(s)
            if hits:
                if len(hits) == 1:
                    return hits[0]
                pick = self._resolve(hits)
                if pick:
                    self.resolved += 1
                    return pick
                self.ambiguous += 1
                return None
            if s.count("(") <= 1:
                return None            # never drop the region group: "gex" must not match "Gex (USA)"
            nxt = _LAST_PAREN.sub("", s)
            if nxt == s:
                return None
            s = nxt
        return None

    def image(self, member: str) -> Image.Image:
        with self.zf.open(member) as fh:
            return Image.open(io.BytesIO(fh.read())).convert("RGBA")

    @staticmethod
    def disc_of(member: str) -> int:
        m = _DISC.search(member)
        return int(m.group(1)) if m else 0

    def close(self) -> None:
        """release the underlying zip handle."""
        self.zf.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False
