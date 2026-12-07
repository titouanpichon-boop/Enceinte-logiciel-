"""Scène « Aucune lecture » (mode Musique sans morceau)."""
from __future__ import annotations

import numpy as np
import pygame

from .. import fonts
from .base import Scene


class IdleScene(Scene):
    def __init__(self, size: int, device_name: str = "Ferrofluid One"):
        super().__init__(size)
        S = size
        c = (np.arange(S) + 0.5) / S * 2 - 1
        x, y = np.meshgrid(c, c)
        v = 26 - 14 * np.clip(np.sqrt(x * x + y * y) / 1.3, 0, 1)
        img = np.dstack([v, v, v + 2]).astype(np.uint8)
        self.bg = pygame.Surface((S, S))
        pygame.surfarray.blit_array(self.bg, img.transpose(1, 0, 2))
        title = fonts.get("bold", int(S * 0.05)).render("Aucune lecture", True, (235, 235, 238))
        title.set_alpha(200)
        sub = fonts.get("medium", int(S * 0.03)).render(
            f"Bluetooth · {device_name}", True, (235, 235, 238))
        sub.set_alpha(110)
        self.bg.blit(title, title.get_rect(center=(S / 2, S / 2 - S * 0.02)))
        self.bg.blit(sub, sub.get_rect(center=(S / 2, S / 2 + S * 0.05)))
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
