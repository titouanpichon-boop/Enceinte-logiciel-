"""Modèle de l'état de lecture, commun au vrai lecteur (BlueZ) et au faux."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

PLAYING, PAUSED, STOPPED = "playing", "paused", "stopped"


@dataclass(frozen=True)
class Track:
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int = 0

    @property
    def key(self) -> tuple[str, str, str]:
        """Identifiant stable du morceau (la durée varie parfois de 1 s)."""
        return (self.title.strip().lower(), self.artist.strip().lower(),
                self.album.strip().lower())

    @property
    def empty(self) -> bool:
        return not self.title.strip()


@dataclass(frozen=True)
class PlayerState:
    status: str = STOPPED
    track: Track | None = None
    position_ms: int = 0          # position au moment « updated »
    updated: float = field(default_factory=time.monotonic)
    rate: float = 1.0             # vitesse de lecture (faux lecteur accéléré)

    @property
    def playing(self) -> bool:
        return self.status == PLAYING

    @property
    def has_track(self) -> bool:
        return self.track is not None and not self.track.empty

    def position_at(self, now: float | None = None) -> int:
        """Position extrapolée : le téléphone n'envoie la position qu'aux
        changements d'état, on avance donc l'horloge localement."""
        pos = self.position_ms
        if self.playing:
            now = time.monotonic() if now is None else now
            pos += int((now - self.updated) * 1000 * self.rate)
        if self.track and self.track.duration_ms > 0:
            pos = min(pos, self.track.duration_ms)
        return max(0, pos)


class NullPlayer:
    """Lecteur sans source (avant l'étape Bluetooth, ou BlueZ indisponible)."""

    def snapshot(self) -> PlayerState:
        return PlayerState()

    def cover_bytes(self, track: Track) -> bytes | None:
        return None
