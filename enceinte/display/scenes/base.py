"""Interface commune des scènes (heure, musique, aucune lecture, vidéo)."""
from __future__ import annotations

import pygame


class Scene:
    def __init__(self, w: int, h: int | None = None):
        self.w = w
        self.h = w if h is None else h
        self.size = w   # unité de mise en page : la largeur (polices, marges)

    def enter(self) -> None:
        """Appelée quand la scène devient visible."""

    def leave(self) -> None:
        """Appelée quand la scène n'est plus affichée."""

    def update(self, now, dt: float) -> bool:
        """Avance l'état ; renvoie True si l'image doit être redessinée."""
        return False

    def draw(self, surf: pygame.Surface) -> None:
        raise NotImplementedError
