"""Scène Heure : fond rouge et chiffre de l'heure en mosaïque bombée."""
from __future__ import annotations

import threading

import pygame

from ... import timeutil
from ..watch import face
from .base import Scene


class ClockScene(Scene):
    def __init__(self, size: int, tile_color: str = face.DEFAULT_TILE_COLOR):
        super().__init__(size)
        self.tile_color = tile_color
        self._faces: dict[tuple, pygame.Surface] = {}
        self._lock = threading.Lock()
        self._prefetching = None
        self._shown = None
        self._now = None

    def set_tile_color(self, color: str) -> None:
        if color != self.tile_color:
            self.tile_color = color
            self._shown = None  # force le redessin

    # -- cache des images (une par heure affichée et par couleur) -----------
    def _key(self, hour24: int) -> tuple:
        return timeutil.hour12(hour24), timeutil.meridiem(hour24), self.tile_color

    def _build(self, key: tuple) -> pygame.Surface:
        text, mer, color = key
        surf = face.build_face(self.size, str(text), mer, color)
        with self._lock:
            self._faces[key] = surf
            while len(self._faces) > 2:  # heure courante + suivante
                self._faces.pop(next(iter(self._faces)))
        return surf

    def face_for(self, hour24: int) -> pygame.Surface:
        key = self._key(hour24)
        with self._lock:
            surf = self._faces.get(key)
        return surf if surf is not None else self._build(key)

    def _prefetch(self, hour24: int) -> None:
        key = self._key(hour24)
        with self._lock:
            if key in self._faces or self._prefetching == key:
                return
            self._prefetching = key
        threading.Thread(target=self._build, args=(key,), daemon=True).start()

    # -- boucle --------------------------------------------------------------
    def update(self, now, dt: float) -> bool:
        self._now = now
        if now.minute >= 58:
            self._prefetch((now.hour + 1) % 24)
        key = self._key(now.hour)
        if key != self._shown:   # l'image ne change qu'au changement d'heure
            self._shown = key
            return True
        return False

    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.face_for(self._now.hour), (0, 0))
