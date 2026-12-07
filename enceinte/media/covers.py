"""Pochettes en ligne (iTunes Search API) avec cache disque.

Ordre complet (voir service.py) : pochette fournie par le téléphone (AVRCP
BIP, étape 4) → recherche iTunes → fond dégradé généré à partir du titre.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from .lyrics import USER_AGENT
from .model import Track


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"\(.*?\)|\[.*?\]|feat\..*", "", s.lower())
    return re.sub(r"[^a-z0-9]+", "", s)


class ItunesCovers:
    NEGATIVE_TTL_S = 3 * 24 * 3600

    def __init__(self, cache_dir: Path, country: str = "FR", timeout: float = 6.0,
                 opener=None, size: int = 600):
        self.cache_dir = Path(cache_dir)
        self.country = country
        self.timeout = timeout
        self.size = size
        self._open = opener or urllib.request.urlopen

    def _paths(self, track: Track) -> tuple[Path, Path]:
        h = hashlib.sha1("|".join(track.key[:2]).encode("utf-8")).hexdigest()[:20]
        return self.cache_dir / f"{h}.jpg", self.cache_dir / f"{h}.none"

    def _get(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with self._open(req, timeout=self.timeout) as resp:
            return resp.read()

    def _search(self, track: Track) -> str | None:
        term = f"{track.artist} {track.title}".strip()
        q = urllib.parse.urlencode({"term": term, "entity": "song", "limit": 8,
                                    "country": self.country})
        data = json.loads(self._get(f"https://itunes.apple.com/search?{q}").decode("utf-8"))
        want_artist, want_title = _norm(track.artist), _norm(track.title)
        best, best_score = None, 0
        for r in data.get("results", []):
            art = r.get("artworkUrl100")
            if not art:
                continue
            score = 0
            if want_artist and _norm(r.get("artistName", "")) == want_artist:
                score += 2
            if want_title and _norm(r.get("trackName", "")) == want_title:
                score += 2
            if track.album and _norm(r.get("collectionName", "")) == _norm(track.album):
                score += 1
            if score > best_score:
                best, best_score = art, score
        if best is None or best_score < 2:   # au moins l'artiste ou le titre exact
            return None
        return best.replace("100x100bb", f"{self.size}x{self.size}bb")

    def fetch(self, track: Track) -> bytes | None:
        if track.empty:
            return None
        img, none = self._paths(track)
        if img.exists():
            try:
                return img.read_bytes()
            except OSError:
                pass
        if none.exists() and time.time() - none.stat().st_mtime < self.NEGATIVE_TTL_S:
            return None
        try:
            url = self._search(track)
            data = self._get(url) if url else None
        except (OSError, ValueError):
            return None   # hors ligne : on réessaiera plus tard
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            if data:
                img.write_bytes(data)
            else:
                none.touch()
        except OSError:
            pass
        return data
