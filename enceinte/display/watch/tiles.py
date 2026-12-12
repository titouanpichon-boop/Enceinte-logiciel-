"""Heure « HH:MM » en tuiles bombées qui s'allument et s'éteignent une à une,
comme l'écran à cristaux liquides d'une montre (tuiles éteintes visibles en
gris léger, vague d'allumage quand un chiffre change, deux points qui
clignotent chaque seconde).

Écran en hauteur : les heures en haut, les minutes en bas, les deux points
entre les deux.

Calcul (numpy) une seule fois par jeu de couleurs : une image « tout éteint »
(fond + tuiles fantômes) et, pour chaque tuile, un petit morceau de l'image
« tout allumé » (la tuile et son ombre). À l'affichage, on ne fait que coller
les morceaux des tuiles allumées avec leur opacité : quelques millisecondes,
même sur le Pi Zero.
"""
from __future__ import annotations

import numpy as np
import pygame

from . import pixelfont
from .face import (DEFAULT_BG_COLOR, DEFAULT_TILE_COLOR, ELONGATION, GLYPH_HALF_H, MAX_W,
                   SHADOW_OFFSET, SHADOW_STRENGTH, TILE_ASPECT, DIAL_SCALE, BAND,
                   _smoothstep, _tile_distance, _tile_rgb, parse_color)

GW, GH = pixelfont.COLS, pixelfont.ROWS     # un chiffre : 6 × 11 tuiles
GAP = 1                                     # colonne vide entre deux chiffres
MID = 3                                     # lignes entre heures et minutes
COLS = 2 * GW + GAP                         # 13
ROWS = 2 * GH + MID                         # 25
COLON = [(GH + 1, 4), (GH + 1, COLS - 5)]   # (ligne, colonne) des deux points
GHOST = 0.12                                # opacité des tuiles éteintes
_COLON_SET = set(COLON)


def digits_mask(text: str) -> np.ndarray:
    """Tuiles allumées pour « HHMM » (4 chiffres), deux points exclus."""
    m = np.zeros((ROWS, COLS), bool)
    for i, ch in enumerate(text[:4]):
        g = pixelfont.glyph(ch).astype(bool)
        r0 = 0 if i < 2 else GH + MID
        c0 = (i % 2) * (GW + GAP)
        m[r0:r0 + GH, c0:c0 + GW] = g
    return m


def colon_mask() -> np.ndarray:
    m = np.zeros((ROWS, COLS), bool)
    for r, c in COLON:
        m[r, c] = True
    return m


def _cells() -> np.ndarray:
    """Toutes les tuiles possibles (chiffres « 8 » pleins et deux points)."""
    full = digits_mask("8888") | colon_mask()
    for i in range(4):   # le « 8 » n'utilise pas toutes les tuiles de la grille 6 × 11
        r0 = 0 if i < 2 else GH + MID
        c0 = (i % 2) * (GW + GAP)
        for ch in "0123456789":
            g = pixelfont.glyph(ch).astype(bool)
            full[r0:r0 + GH, c0:c0 + GW] |= g
    return full


class TileLayers:
    """Image « éteinte » + morceaux « allumés » de chaque tuile."""

    def __init__(self, width: int, height: int, tile_color=DEFAULT_TILE_COLOR,
                 bg_color=DEFAULT_BG_COLOR, ss: int = 2):
        self.width, self.height = width, height
        bmp = _cells()
        ay = max(1.0, height / width * ELONGATION)
        cell_h = 2 * GLYPH_HALF_H * ay / ROWS
        cell_w = cell_h * TILE_ASPECT
        if COLS * cell_w > MAX_W:
            cell_w = MAX_W / COLS
            cell_h = cell_w / TILE_ASPECT
        grid = (cell_w, cell_h, COLS / 2, ROWS / 2, ay)
        bg = np.array(parse_color(bg_color, DEFAULT_BG_COLOR), dtype=np.float32)
        base = np.array(parse_color(tile_color), dtype=np.float32)

        n = width * ss
        cx = (np.arange(n, dtype=np.float32) + 0.5) / n * 2.0 - 1.0
        cy = (np.arange(height * ss, dtype=np.float32) + 0.5) / n * 2.0 - height / width
        off = np.empty((height, width, 3), np.float32)
        on = np.empty((height, width, 3), np.float32)
        owner = np.empty((height, width), np.int32)
        for a in range(0, height, BAND):
            b = min(height, a + BAND)
            x, y = np.meshgrid(cx, cy[a * ss:b * ss])
            d, u, v, nz, fy, cell = _tile_distance(x, y, bmp, grid, DIAL_SCALE, cells=True)
            v = v / ay
            ds, *_, cell_s = _tile_distance(x, y, bmp, grid, DIAL_SCALE, *SHADOW_OFFSET, cells=True)
            alpha = (1 - _smoothstep(-0.012, 0.012, d))[..., None]
            shadow = 1 - _smoothstep(-0.10, 0.30, ds)
            tile_rgb = _tile_rgb(base, d, u, v, nz, fy)
            plain = np.broadcast_to(bg, x.shape + (3,))
            ghost = plain * (1 - GHOST) + tile_rgb * GHOST
            img_off = plain * (1 - alpha) + ghost * alpha
            lit_bg = plain * (1 - SHADOW_STRENGTH * shadow)[..., None]
            img_on = lit_bg * (1 - alpha) + tile_rgb * alpha
            # chaque point appartient à sa tuile, ou à la tuile dont l'ombre le couvre
            own = np.where(d < 0.012, cell, np.where(shadow > 0.02, cell_s, -1))
            h_, w_ = b - a, width
            off[a:b] = img_off.reshape(h_, ss, w_, ss, 3).mean(axis=(1, 3))
            on[a:b] = img_on.reshape(h_, ss, w_, ss, 3).mean(axis=(1, 3))
            owner[a:b] = own.reshape(h_, ss, w_, ss).max(axis=(1, 3))

        self.off = _surface(off)
        self.sprites: dict[tuple[int, int], tuple[pygame.Surface, tuple[int, int]]] = {}
        on8 = np.clip(on, 0, 255).astype(np.uint8)
        flat = owner.ravel()
        idx = np.flatnonzero(flat >= 0)
        keys = flat[idx]
        order = np.argsort(keys, kind="stable")
        idx, keys = idx[order], keys[order]
        bounds = np.flatnonzero(np.diff(keys)) + 1
        for grp in np.split(np.arange(len(idx)), bounds):
            if not len(grp):
                continue
            k = int(keys[grp[0]])
            pix = idx[grp]
            ys, xs = pix // width, pix % width
            y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            spr = pygame.Surface((x1 - x0, y1 - y0), pygame.SRCALPHA)
            rgb = pygame.surfarray.pixels3d(spr)
            rgb[:] = on8[y0:y1, x0:x1].transpose(1, 0, 2)
            del rgb
            a = pygame.surfarray.pixels_alpha(spr)
            a[:] = (owner[y0:y1, x0:x1] == k).T * 255
            del a
            self.sprites[(k // COLS, k % COLS)] = (spr, (int(x0), int(y0)))

    def compose(self, surf: pygame.Surface, levels: dict) -> None:
        """Dessine : image éteinte, puis chaque tuile à son niveau (0 à 1)."""
        surf.blit(self.off, (0, 0))
        for cell, level in levels.items():
            if level <= 0.004:
                continue
            sp = self.sprites.get(cell)
            if sp is None:
                continue
            spr, pos = sp
            spr.set_alpha(255 if level >= 0.996 else int(255 * level))
            surf.blit(spr, pos)


def _surface(rgb: np.ndarray) -> pygame.Surface:
    rgb8 = np.clip(rgb, 0, 255).astype(np.uint8)
    h, w = rgb8.shape[:2]
    surf = pygame.Surface((w, h))
    pygame.surfarray.blit_array(surf, rgb8.transpose(1, 0, 2))
    return surf


class TileAnimator:
    """Niveau de chaque tuile au fil du temps : vague d'allumage quand la cible
    change (de gauche à droite, de haut en bas), fondu court de chaque tuile."""

    FADE_S = 0.16      # durée d'allumage / extinction d'une tuile
    WAVE_S = 0.022     # décalage par colonne
    ROW_S = 0.006      # décalage par ligne

    def __init__(self):
        self.levels: dict[tuple[int, int], float] = {}
        self._from: dict = {}
        self._start: dict = {}
        self._target = np.zeros((ROWS, COLS), bool)

    def set_target(self, mask: np.ndarray, now: float, instant: bool = False) -> None:
        changed = np.argwhere(mask != self._target)
        for r, c in changed:
            cell = (int(r), int(c))
            self._from[cell] = self.levels.get(cell, 0.0)
            wave = 0.0 if instant or cell in _COLON_SET else c * self.WAVE_S + r * self.ROW_S
            self._start[cell] = now + wave   # les deux points : ensemble, sans vague
        self._target = mask.copy()
        if instant:
            self.levels = {(int(r), int(c)): 1.0 for r, c in np.argwhere(mask)}
            self._from.clear()
            self._start.clear()

    def step(self, now: float) -> bool:
        """Avance ; renvoie True si quelque chose a bougé."""
        moved = False
        for cell in list(self._start):
            t = (now - self._start[cell]) / self.FADE_S
            if t <= 0:
                continue
            target = 1.0 if self._target[cell] else 0.0
            if t >= 1:
                level = target
                del self._start[cell], self._from[cell]
            else:
                e = t * t * (3 - 2 * t)
                level = self._from[cell] + (target - self._from[cell]) * e
            if level <= 0:
                self.levels.pop(cell, None)
            else:
                self.levels[cell] = level
            moved = True
        return moved

    @property
    def busy(self) -> bool:
        return bool(self._start)
