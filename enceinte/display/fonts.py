"""Polices libres (OFL) livrées dans assets/fonts, mises en cache par taille."""
from __future__ import annotations

import pygame

from .. import ASSETS

FILES = {
    "bold": "Manrope-Bold.ttf",
    "medium": "Manrope-Medium.ttf",
    "serif_italic": "CormorantGaramond-MediumItalic.ttf",
}

_cache: dict[tuple[str, int], pygame.font.Font] = {}


def get(name: str, size: int) -> pygame.font.Font:
    key = (name, size)
    if key not in _cache:
        if not pygame.font.get_init():
            pygame.font.init()
        _cache[key] = pygame.font.Font(str(ASSETS / "fonts" / FILES[name]), size)
    return _cache[key]
