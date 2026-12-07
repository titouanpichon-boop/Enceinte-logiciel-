"""Faux lecteur pour le développement sur PC : morceaux, pochettes et paroles
simulés (titres, artistes et paroles inventés pour ce projet).

Commandes : toggle() lecture/pause, next() morceau suivant, stop().
"""
from __future__ import annotations

import struct
import threading
import time
import zlib

import numpy as np

from .lyrics import Lyrics, parse_lrc
from .model import PAUSED, PLAYING, STOPPED, PlayerState, Track

LYRICS_1 = """[ti:Lumière d'hiver]
[00:04.00]Il neige sur la ville endormie
[00:09.50]Les vitres gardent un peu de nos voix
[00:15.00]Je compte les lampes une à une
[00:20.50]Comme on compte les jours sans toi
[00:26.00]
[00:30.00]Lumière d'hiver, reste encore
[00:35.50]Sur le bord de la fenêtre
[00:41.00]Lumière d'hiver, tout s'endort
[00:46.50]Mais pas ce qui veut renaître
[00:52.00]Les trains de nuit passent sans bruit
[00:57.50]Ils emportent ce qu'on n'a pas dit
[01:03.00]Et moi je reste au milieu du rouge
[01:08.50]D'un écran qui bat comme un cœur qui bouge
[01:14.00]Lumière d'hiver, reste encore
[01:19.50]Sur le bord de la fenêtre
[01:25.00]Lumière d'hiver, tout s'endort
[01:30.50]Mais pas ce qui veut renaître
[01:36.00]
[01:40.00]Il neige encore, il neige encore
[01:46.00]Et la ville apprend nos noms
"""

LYRICS_3 = """[00:03.00]Tiles of silver on a field of red
[00:08.00]Every hour turns inside my head
[00:13.00]Counting down the lights along the street
[00:18.00]Midnight tiles beneath my feet
[00:23.00]
[00:27.00]Hold on, hold on, the night is wide
[00:32.00]Ferrofluid moving side to side
[00:37.00]Hold on, hold on, we're almost there
[00:42.00]Music running through the winter air
[00:47.00]Tiles of silver, tiles of gold
[00:52.00]Stories that were never told
[00:57.00]Midnight tiles, midnight tiles
[01:02.00]Dancing for a thousand miles
"""

TRACKS = [
    (Track("Lumière d'hiver", "Les Ondes Calmes", "Ferrofluide", 115_000), LYRICS_1, 0),
    (Track("Une chanson au titre beaucoup trop long pour tenir sur une seule ligne",
           "Orchestre Imaginaire", "Démo", 40_000), None, None),
    (Track("Midnight Tiles", "Red Square Club", "Night Shift", 70_000), LYRICS_3, 1),
]


# --- pochettes abstraites générées (PNG sans dépendance) ---------------------
def _png(rgb: np.ndarray) -> bytes:
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].astype(np.uint8).tobytes() for y in range(h))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def demo_cover(style: int, size: int = 400) -> bytes:
    c = (np.arange(size) + 0.5) / size
    x, y = np.meshgrid(c, c)
    if style == 0:   # soleil d'hiver : dégradé bleu-violet, disque orangé, bandes
        img = np.dstack([40 + 90 * y, 50 + 40 * y, 120 + 60 * (1 - y)])
        d = np.sqrt((x - 0.5) ** 2 + (y - 0.55) ** 2)
        sun = np.clip((0.24 - d) * 200, 0, 1)[..., None]
        bands = ((y * 14).astype(int) % 2 == 0) & (y > 0.55)
        sun = sun * np.where(bands, 1.0, 0.25)[..., None]
        img = img * (1 - sun) + np.array([250, 170, 90]) * sun
    else:            # carrés rouges et argent
        img = np.dstack([200 - 80 * y, 30 + 20 * x, 50 + 30 * y])
        cell = ((x * 6).astype(int) + (y * 6).astype(int)) % 3 == 0
        fx, fy = (x * 6) % 1, (y * 6) % 1
        tile = cell & (fx > 0.12) & (fx < 0.88) & (fy > 0.12) & (fy < 0.88)
        img = np.where(tile[..., None], np.array([215, 215, 222]) * (0.8 + 0.2 * (1 - y))[..., None], img)
    return _png(np.clip(img, 0, 255))


class FakeLyrics:
    """Fournisseur de paroles hors ligne pour le faux lecteur."""

    def fetch(self, track: Track) -> Lyrics | None:
        for t, lrc, _ in TRACKS:
            if t.key == track.key and lrc:
                return parse_lrc(lrc)
        return None


class FakePlayer:
    def __init__(self, speed: float = 1.0, start_index: int = 0, start_ms: int = 0,
                 status: str = PLAYING):
        self.speed = speed
        self._lock = threading.Lock()
        self._index = start_index % len(TRACKS)
        self._status = status
        self._pos = start_ms
        self._t = time.monotonic()
        self._covers: dict[int, bytes] = {}

    def _advance(self) -> None:
        now = time.monotonic()
        if self._status == PLAYING:
            self._pos += int((now - self._t) * 1000 * self.speed)
            dur = TRACKS[self._index][0].duration_ms
            while self._pos >= dur:          # fin du morceau : suivant
                self._pos -= dur
                self._index = (self._index + 1) % len(TRACKS)
                dur = TRACKS[self._index][0].duration_ms
        self._t = now

    def snapshot(self) -> PlayerState:
        with self._lock:
            self._advance()
            if self._status == STOPPED:
                return PlayerState(STOPPED, None, 0, self._t)
            track = TRACKS[self._index][0]
            return PlayerState(self._status, track, self._pos, self._t, self.speed)

    def cover_bytes(self, track: Track) -> bytes | None:
        """Simule la pochette envoyée par le téléphone (AVRCP BIP)."""
        for i, (t, _, style) in enumerate(TRACKS):
            if t.key == track.key and style is not None:
                if i not in self._covers:
                    self._covers[i] = demo_cover(style)
                return self._covers[i]
        return None   # pas de pochette : test du fond généré

    # -- commandes de développement --
    def toggle(self) -> None:
        with self._lock:
            self._advance()
            self._status = PAUSED if self._status == PLAYING else PLAYING

    def next(self) -> None:
        with self._lock:
            self._advance()
            self._index = (self._index + 1) % len(TRACKS)
            self._pos = 0
            if self._status == STOPPED:
                self._status = PLAYING

    def stop(self) -> None:
        with self._lock:
            self._advance()
            self._status = STOPPED
