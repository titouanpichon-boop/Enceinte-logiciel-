"""Chiffres en grille de tuiles (6 colonnes × 11 lignes, traits de 2 tuiles).

Chaque « # » devient une tuile argent de la mosaïque ; les joints rouges
séparent toutes les tuiles.
"""
from __future__ import annotations

import numpy as np

COLS, ROWS = 6, 11

_GLYPHS = {
    "0": [
        ".####.",
        "######",
        "##..##",
        "##..##",
        "##..##",
        "##..##",
        "##..##",
        "##..##",
        "##..##",
        "######",
        ".####.",
    ],
    "1": [
        "..##..",
        ".###..",
        "####..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
    ],
    "2": [
        ".####.",
        "######",
        "##..##",
        "....##",
        "...###",
        "..###.",
        ".###..",
        "###...",
        "##....",
        "######",
        "######",
    ],
    "3": [
        "#####.",
        "######",
        "....##",
        "....##",
        ".####.",
        ".#####",
        "....##",
        "....##",
        "....##",
        "######",
        "#####.",
    ],
    "4": [
        "##..##",
        "##..##",
        "##..##",
        "##..##",
        "##..##",
        "######",
        "######",
        "....##",
        "....##",
        "....##",
        "....##",
    ],
    "5": [
        "######",
        "######",
        "##....",
        "##....",
        "#####.",
        "######",
        "....##",
        "....##",
        "....##",
        "######",
        "#####.",
    ],
    "6": [
        ".#####",
        "######",
        "##....",
        "##....",
        "#####.",
        "######",
        "##..##",
        "##..##",
        "##..##",
        "######",
        ".####.",
    ],
    "7": [
        "######",
        "######",
        "....##",
        "....##",
        "...###",
        "..###.",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
    ],
    "8": [
        ".####.",
        "######",
        "##..##",
        "##..##",
        ".####.",
        "######",
        "##..##",
        "##..##",
        "##..##",
        "######",
        ".####.",
    ],
    "9": [
        ".####.",
        "######",
        "##..##",
        "##..##",
        "######",
        ".#####",
        "....##",
        "....##",
        "....##",
        "######",
        "#####.",
    ],
}

for _k, _g in _GLYPHS.items():
    assert len(_g) == ROWS and all(len(r) == COLS for r in _g), _k


def glyph(ch: str) -> np.ndarray:
    return np.array([[c == "#" for c in row] for row in _GLYPHS[ch]], dtype=bool)


def _trim(g: np.ndarray) -> np.ndarray:
    cols = np.where(g.any(axis=0))[0]
    return g[:, cols[0]:cols[-1] + 1]


def text_bitmap(text: str, spacing: int = 1) -> np.ndarray:
    """Bitmap booléen [ligne, colonne] du texte (chiffres uniquement).

    Avec plusieurs chiffres, les colonnes vides de chaque chiffre sont retirées
    pour que l'écart entre deux chiffres soit toujours de « spacing » tuiles.
    """
    if len(text) == 1:
        return glyph(text)
    parts = []
    for i, ch in enumerate(text):
        if i:
            parts.append(np.zeros((ROWS, spacing), dtype=bool))
        parts.append(_trim(glyph(ch)))
    return np.concatenate(parts, axis=1)
