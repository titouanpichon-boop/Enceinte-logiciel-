"""Scène Heure « HH:MM » : heures et minutes en tuiles bombées animées comme
l'écran d'une montre (voir watch/tiles.py). Les deux points clignotent chaque
seconde ; quand une minute passe, les tuiles changent en vague.

Format 12 h par défaut (« 03:42 », « p.m. » en petit en bas) ou 24 h.
"""
from __future__ import annotations

import threading
import time

import pygame

from ... import timeutil
from ..watch import face
from ..watch.tiles import TileAnimator, TileLayers, colon_mask, digits_mask
from .base import Scene


def hhmm(now, use_24h: bool) -> str:
    h = now.hour if use_24h else timeutil.hour12(now.hour)
    return f"{h:02d}{now.minute:02d}"


class TileClockScene(Scene):
    def __init__(self, size: int, tile_color: str = face.DEFAULT_TILE_COLOR,
                 bg_color: str = face.DEFAULT_BG_COLOR, height: int | None = None,
                 use_24h: bool = False):
        super().__init__(size, height)
        self.tile_color, self.bg_color = tile_color, bg_color
        self.use_24h = use_24h
        self.anim = TileAnimator()
        self._layers: TileLayers | None = None
        self._layers_key = None
        self._building = None
        self._lock = threading.Lock()
        self._now = None
        self._label = None
        self._fresh = True        # première image après enter() : vague d'allumage
        self._redraw = True

    # -- couleurs / préparation (en tâche de fond : ~1 s sur PC, plus sur le Pi)
    def _key(self):
        return (self.tile_color, self.bg_color)

    def _build(self, key) -> None:
        layers = TileLayers(self.w, self.h, key[0], key[1])
        with self._lock:
            if key == self._key():
                self._layers, self._layers_key = layers, key
                self._redraw = True
            self._building = None

    def _ensure(self) -> None:
        key = self._key()
        with self._lock:
            if key == self._layers_key or self._building == key:
                return
            self._building = key
        threading.Thread(target=self._build, args=(key,), daemon=True).start()

    def prepare(self, hour24: int | None = None) -> None:
        self._ensure()

    def set_colors(self, tile_color: str | None = None, bg_color: str | None = None) -> None:
        if tile_color:
            self.tile_color = tile_color
        if bg_color:
            self.bg_color = bg_color
        self._ensure()   # les anciennes couleurs restent affichées en attendant

    def set_24h(self, use_24h: bool) -> None:
        self.use_24h = bool(use_24h)

    def enter(self) -> None:
        self._fresh = True
        self._redraw = True
        self._ensure()

    def settle(self, now) -> None:
        """Calcul immédiat et tuiles posées sans animation (captures, tests)."""
        if self._layers is None or self._layers_key != self._key():
            self._building = None
            self._build(self._key())
        mask = digits_mask(hhmm(now, self.use_24h))
        if now.microsecond < 500_000:
            mask = mask | colon_mask()
        self._fresh = False
        self.anim.set_target(mask, time.monotonic(), instant=True)
        self._now = now
        self._label = None if self.use_24h else timeutil.meridiem(now.hour)

    # -- boucle ----------------------------------------------------------------
    def update(self, now, dt: float) -> bool:
        self._now = now
        t = time.monotonic()
        mask = digits_mask(hhmm(now, self.use_24h))
        if now.microsecond < 500_000:      # deux points : allumés la 1re demi-seconde
            mask = mask | colon_mask()
        if self._layers is None:
            return False                    # calcul en cours : fond affiché
        if self._fresh:                     # vague d'allumage à l'arrivée sur l'écran
            self._fresh = False
            self.anim = TileAnimator()
        self.anim.set_target(mask, t)
        moved = self.anim.step(t)
        label = None if self.use_24h else timeutil.meridiem(now.hour)
        if label != self._label:
            self._label = label
            moved = True
        redraw, self._redraw = self._redraw, False
        return moved or redraw

    def draw(self, surf: pygame.Surface) -> None:
        layers = self._layers
        if layers is None:
            surf.fill(face.parse_color(self.bg_color, face.DEFAULT_BG_COLOR))
            return
        layers.compose(surf, self.anim.levels)
        if self._label:
            face.draw_label(surf, self._label, self.size, face.parse_color(self.tile_color),
                            self.bg_color)
