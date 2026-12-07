"""Scène Heure : fond de couleur, chiffre de l'heure en mosaïque bombée et,
en bas, l'heure complète en petit (« 10:09 a.m. »)."""
from __future__ import annotations

import threading

import pygame

from ... import timeutil
from ..watch import face
from .base import Scene


class ClockScene(Scene):
    def __init__(self, size: int, tile_color: str = face.DEFAULT_TILE_COLOR,
                 bg_color: str = face.DEFAULT_BG_COLOR):
        super().__init__(size)
        self.tile_color = tile_color
        self.bg_color = bg_color
        self._faces: dict[tuple, pygame.Surface] = {}
        self._lock = threading.Lock()
        self._prefetching = None
        self._shown = None
        self._now = None

    def set_colors(self, tile_color: str | None = None, bg_color: str | None = None) -> None:
        if tile_color:
            self.tile_color = tile_color
        if bg_color:
            self.bg_color = bg_color
        self._shown = None  # force le redessin

    def enter(self) -> None:
        self._shown = None   # redessin complet au retour sur la scène

    # -- cache des images (une par heure affichée et par couleurs) ----------
    def _key(self, hour24: int) -> tuple:
        return timeutil.hour12(hour24), self.tile_color, self.bg_color

    def _build(self, key: tuple) -> pygame.Surface:
        text, tile, bg = key
        surf = face.build_face(self.size, str(text), tile, bg)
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

    def prepare(self, hour24: int) -> None:
        """Calcule l'image de cette heure en tâche de fond (démarrage)."""
        self._prefetch(hour24)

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
        shown = (self._key(now.hour), now.hour, now.minute)
        if shown != self._shown:   # redessin une fois par minute
            self._shown = shown
            return True
        return False

    def draw(self, surf: pygame.Surface) -> None:
        now = self._now
        surf.blit(self.face_for(now.hour), (0, 0))
        face.draw_label(surf, timeutil.short_label(now.hour, now.minute), self.size,
                        face.parse_color(self.tile_color), self.bg_color)
