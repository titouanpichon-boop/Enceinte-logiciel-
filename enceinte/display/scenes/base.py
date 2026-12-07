"""Interface commune des scènes (heure, musique, aucune lecture)."""
from __future__ import annotations

import pygame


class Scene:
    def __init__(self, size: int):
        self.size = size

    def enter(self) -> None:
        """Appelée quand la scène devient visible."""

    def update(self, now, dt: float) -> bool:
        """Avance l'état ; renvoie True si l'image doit être redessinée."""
        return False

    def draw(self, surf: pygame.Surface) -> None:
        raise NotImplementedError
