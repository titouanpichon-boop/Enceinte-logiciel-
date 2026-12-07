"""Paroles synchronisées : analyse LRC, ligne courante, client LRCLIB + cache.

LRCLIB (https://lrclib.net) : API libre, sans clé. On interroge /api/get
(artiste, titre, album, durée), puis /api/search si rien n'est trouvé.
Seules les paroles synchronisées sont utilisées (les paroles « plates » ne
peuvent pas défiler en rythme) ; sinon l'écran s'affiche sans paroles.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .model import Track

USER_AGENT = "enceinte-diy-display/0.2 (lecteur de paroles pour enceinte DIY)"

_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.I)


@dataclass(frozen=True)
class Lyrics:
    lines: tuple[tuple[int, str], ...]   # (temps en ms, texte), triées

    @property
    def times(self) -> list[int]:
        return [t for t, _ in self.lines]

    def index_at(self, position_ms: int) -> int:
        """Indice de la ligne en cours (-1 avant la première)."""
        return bisect.bisect_right(self.times, position_ms) - 1

    def __len__(self) -> int:
        return len(self.lines)


def parse_lrc(text: str) -> Lyrics | None:
    """Analyse un texte LRC. Renvoie None s'il n'y a aucune ligne datée."""
    if not text:
        return None
    offset = 0
    m = _OFFSET.search(text)
    if m:
        offset = int(m.group(1))   # ms ; positif = paroles plus tôt
    out: list[tuple[int, str]] = []
    for raw in text.splitlines():
        stamps = list(_TIME.finditer(raw))
        if not stamps:
            continue
        body = raw[stamps[-1].end():].strip()
        # balises de mots « <00:12.34> » (LRC étendu) : retirées
        body = re.sub(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>", "", body).strip()
        for s in stamps:
            mm, ss, frac = s.group(1), s.group(2), s.group(3) or "0"
            ms = int(frac.ljust(3, "0")[:3])
            t = (int(mm) * 60 + int(ss)) * 1000 + ms - offset
            out.append((max(0, t), body))
    if not out:
        return None
    out.sort(key=lambda x: x[0])
    return Lyrics(tuple(out))


# --- client LRCLIB -----------------------------------------------------------
class LrclibClient:
    NEGATIVE_TTL_S = 3 * 24 * 3600   # réessaie un morceau introuvable après 3 jours

    def __init__(self, cache_dir: Path, base_url: str = "https://lrclib.net",
                 timeout: float = 6.0, opener=None):
        self.cache_dir = Path(cache_dir)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._open = opener or urllib.request.urlopen

    # -- cache --
    def _cache_path(self, track: Track) -> Path:
        h = hashlib.sha1("|".join(track.key).encode("utf-8")).hexdigest()[:20]
        return self.cache_dir / f"{h}.json"

    def _read_cache(self, track: Track):
        try:
            data = json.loads(self._cache_path(track).read_text("utf-8"))
        except (OSError, ValueError):
            return None
        if data.get("synced"):
            return parse_lrc(data["synced"])
        if time.time() - data.get("ts", 0) < self.NEGATIVE_TTL_S:
            return False   # absence connue, encore valable
        return None

    def _write_cache(self, track: Track, synced: str | None) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self._cache_path(track).write_text(
                json.dumps({"synced": synced, "ts": time.time(),
                            "title": track.title, "artist": track.artist}),
                "utf-8")
        except OSError:
            pass

    # -- réseau --
    def _get_json(self, path: str, params: dict):
        url = f"{self.base_url}{path}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with self._open(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def _lookup(self, track: Track) -> str | None:
        params = {"track_name": track.title, "artist_name": track.artist}
        if track.album:
            params["album_name"] = track.album
        if track.duration_ms > 0:
            params["duration"] = round(track.duration_ms / 1000)
        data = self._get_json("/api/get", params)
        if isinstance(data, dict) and data.get("syncedLyrics"):
            return data["syncedLyrics"]
        results = self._get_json("/api/search", {"track_name": track.title,
                                                 "artist_name": track.artist})
        best = None
        for r in results or []:
            if not r.get("syncedLyrics"):
                continue
            if track.duration_ms > 0 and r.get("duration"):
                if abs(r["duration"] - track.duration_ms / 1000) > 5:
                    continue
            best = r
            break
        return best["syncedLyrics"] if best else None

    def fetch(self, track: Track) -> Lyrics | None:
        if track.empty:
            return None
        cached = self._read_cache(track)
        if cached is False:
            return None
        if cached is not None:
            return cached
        try:
            synced = self._lookup(track)
        except (OSError, ValueError):
            return None   # hors ligne : pas de cache négatif, on réessaiera
        self._write_cache(track, synced)
        return parse_lrc(synced) if synced else None
