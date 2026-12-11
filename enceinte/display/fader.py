"""Fondu enchaîné : l'ancienne image s'efface par-dessus la nouvelle."""
from __future__ import annotations

import time

import pygame


class Fader:
    def __init__(self, w: int, h: int | None = None, duration: float = 0.6):
        self.duration = duration
        self._old = pygame.Surface((w, w if h is None else h))
        self._t0: float | None = None

    @property
    def active(self) -> bool:
        return self._t0 is not None

    def start(self, current_frame: pygame.Surface, duration: float | None = None) -> None:
        self._old.blit(current_frame, (0, 0))
        self._dur = duration or self.duration
        self._t0 = time.monotonic()

    def apply(self, frame: pygame.Surface) -> None:
        """À appeler après avoir dessiné la nouvelle image dans « frame »."""
        if self._t0 is None:
            return
        t = (time.monotonic() - self._t0) / self._dur
        if t >= 1:
            self._t0 = None
            return
        ease = t * t * (3 - 2 * t)
        self._old.set_alpha(int(255 * (1 - ease)))
        frame.blit(self._old, (0, 0))
