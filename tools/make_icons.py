"""Génère les icônes de la télécommande (PWA) avec le rendu en mosaïque bombée.

  python3 tools/make_icons.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np  # noqa: E402
import pygame  # noqa: E402

DISC = [
    "..###..",
    ".#####.",
    "#######",
    "#######",
    "#######",
    ".#####.",
    "..###..",
]
OUT = ROOT / "enceinte" / "remote" / "static" / "icons"


def main() -> None:
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))
    from enceinte.display.watch import face

    bmp = np.array([[c == "#" for c in row] for row in DISC], dtype=bool)
    OUT.mkdir(parents=True, exist_ok=True)
    # icône normale (motif plein cadre) et « maskable » (motif dans la zone sûre)
    for name, size, scale in [("icon-192.png", 192, 1.15), ("icon-512.png", 512, 1.15),
                              ("apple-touch-icon.png", 180, 1.15),
                              ("icon-maskable-512.png", 512, 1.55),
                              ("favicon-32.png", 32, 1.0)]:
        surf = face.build_mosaic(size, bmp, dial_scale=scale, tile_aspect=1.0, ss=4)
        pygame.image.save(surf, str(OUT / name))
        print(OUT / name)


if __name__ == "__main__":
    main()
