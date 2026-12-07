"""Assemble l'état du lecteur, la pochette et les paroles du morceau en cours.

La boucle d'affichage appelle poll() à chaque image (lecture d'un instantané,
très bon marché). À chaque nouveau morceau, la pochette et les paroles sont
cherchées en tâche de fond ; « version » augmente quand un résultat arrive,
pour que l'écran sache qu'il doit se mettre à jour.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .lyrics import Lyrics
from .model import PlayerState, Track


@dataclass(frozen=True)
class MediaSnapshot:
    state: PlayerState
    cover: bytes | None = None       # image (JPEG/PNG) ou None
    cover_done: bool = False         # recherche de pochette terminée
    lyrics: Lyrics | None = None
    lyrics_done: bool = False
    version: int = 0                 # change à chaque nouveau résultat


class MediaService:
    def __init__(self, player, lyrics_provider=None, cover_finder=None):
        self.player = player
        self.lyrics_provider = lyrics_provider
        self.cover_finder = cover_finder
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="media")
        self._lock = threading.Lock()
        self._key = None
        self._extras: dict = {}
        self._version = 0

    def _start(self, track: Track) -> None:
        key = track.key
        self._extras = {"cover": None, "cover_done": False,
                        "lyrics": None, "lyrics_done": False}
        self._version += 1
        self._pool.submit(self._find_cover, key, track)
        self._pool.submit(self._find_lyrics, key, track)

    def _store(self, key, **values) -> None:
        with self._lock:
            if key != self._key:
                return   # morceau déjà changé : résultat périmé
            self._extras.update(values)
            self._version += 1

    def _find_cover(self, key, track: Track) -> None:
        data = None
        try:
            data = self.player.cover_bytes(track)
            if not data and self.cover_finder is not None:
                data = self.cover_finder.fetch(track)
        except Exception:   # une source défaillante ne doit pas tout bloquer
            data = None
        self._store(key, cover=data, cover_done=True)

    def _find_lyrics(self, key, track: Track) -> None:
        lyr = None
        try:
            if self.lyrics_provider is not None:
                lyr = self.lyrics_provider.fetch(track)
        except Exception:
            lyr = None
        self._store(key, lyrics=lyr, lyrics_done=True)

    def poll(self) -> MediaSnapshot:
        state = self.player.snapshot()
        with self._lock:
            key = state.track.key if state.has_track else None
            if key != self._key:
                self._key = key
                if key is None:
                    self._extras = {}
                    self._version += 1
                else:
                    self._start(state.track)
            ex = self._extras
            return MediaSnapshot(state, ex.get("cover"), ex.get("cover_done", False),
                                 ex.get("lyrics"), ex.get("lyrics_done", False),
                                 self._version)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
