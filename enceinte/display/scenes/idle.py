"""Scène « Aucune lecture » (mode Musique sans morceau)."""
from __future__ import annotations

import pygame

from .. import fonts
from .base import Scene


class IdleScene(Scene):
    def __init__(self, w: int, h: int | None = None, device_name: str = "Ferrofluid One"):
        super().__init__(w, h)
        S, W, H = self.size, self.w, self.h
        self.bg = pygame.Surface((W, H))
        self.bg.fill((20, 20, 23))   # fond uni
        title = fonts.get("bold", int(S * 0.05)).render("Aucune lecture", True, (235, 235, 238))
        title.set_alpha(200)
        sub = fonts.get("medium", int(S * 0.03)).render(
            f"Bluetooth · {device_name}", True, (235, 235, 238))
        sub.set_alpha(110)
        self.bg.blit(title, title.get_rect(center=(W / 2, H / 2 - S * 0.02)))
        self.bg.blit(sub, sub.get_rect(center=(W / 2, H / 2 + S * 0.05)))
        self._drawn = False

    def enter(self) -> None:
        self._drawn = False

    def update(self, now, dt: float) -> bool:
        if not self._drawn:
            self._drawn = True
            return True
        return False

    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.bg, (0, 0))
