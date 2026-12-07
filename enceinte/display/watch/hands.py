"""Aiguilles « feuille effilée » à deux facettes, moyeu brillant, ombre portée.

Dessinées en polygones anticrénelés directement à l'angle voulu : pas de
rotation d'image, coût négligeable (redessinées au plus une fois par seconde).
"""
from __future__ import annotations

import math

import pygame
from pygame import gfxdraw

LIGHT = (-0.55, -0.83)  # direction vers la lumière (haut-gauche), écran


def _profile(length: float, width: float, steps: int = 18):
    """Demi-largeur le long de la feuille, de la base (t=0) à la pointe (t=1)."""
    a = math.log(0.5) / math.log(0.36)   # largeur max à 36 % de la longueur
    pts = []
    for i in range(steps + 1):
        t = i / steps
        w = width / 2 * math.sin(math.pi * t ** a) ** 0.85
        if t < 0.12:
            w = max(w, width * 0.16)     # col étroit près du moyeu
        pts.append((t * length, w))
    return pts


def leaf_polygons(cx, cy, angle_deg, length, width, tail=0.0):
    """Renvoie (facette gauche, facette droite) en coordonnées écran."""
    th = math.radians(angle_deg)
    dx, dy = math.sin(th), -math.cos(th)     # direction de l'aiguille
    nx, ny = dy, -dx                         # normale côté gauche
    prof = _profile(length + tail, width)
    left, right, axis = [], [], []
    for s, w in prof:
        s -= tail
        bx, by = cx + dx * s, cy + dy * s
        axis.append((bx, by))
        left.append((bx + nx * w, by + ny * w))
        right.append((bx - nx * w, by - ny * w))
    tip = axis[-1]
    base = axis[0]
    left_poly = [base] + left[1:-1] + [tip]
    right_poly = [base] + right[1:-1] + [tip]
    return left_poly, right_poly, (nx, ny)


def _shade(base: int, normal, k: float = 0.32):
    d = normal[0] * LIGHT[0] + normal[1] * LIGHT[1]
    v = int(max(0, min(255, base * (0.80 + k * d))))
    return (v, v, min(255, v + 5))


def _poly(surf, pts, color):
    gfxdraw.aapolygon(surf, pts, color)
    gfxdraw.filled_polygon(surf, pts, color)


def draw_hand(surf, cx, cy, angle, length, width, tail=0.0):
    left, right, n = leaf_polygons(cx, cy, angle, length, width, tail)
    _poly(surf, left, _shade(232, n))
    _poly(surf, right, _shade(232, (-n[0], -n[1])))
    # fine arête centrale claire
    base, tip = left[0], left[-1]
    pygame.draw.aaline(surf, (250, 250, 252), base, tip)


def draw_hand_shadow(shadow_layer, cx, cy, angle, length, width, tail, offset):
    left, right, _ = leaf_polygons(cx + offset[0], cy + offset[1], angle, length, width, tail)
    outline = left + right[::-1]
    gfxdraw.filled_polygon(shadow_layer, outline, (0, 0, 0, 255))
    gfxdraw.aapolygon(shadow_layer, outline, (0, 0, 0, 255))


def draw_hub(surf, cx, cy, size):
    cx, cy = int(round(cx)), int(round(cy))
    s = size / 600.0
    rings = [
        (23 * s, (150, 152, 158)),
        (21 * s, (226, 228, 233)),
        (15 * s, (168, 170, 176)),
        (12 * s, (240, 241, 245)),
        (6 * s, (120, 122, 128)),
        (4 * s, (250, 250, 252)),
    ]
    for r, col in rings:
        r = max(1, int(round(r)))
        gfxdraw.aacircle(surf, cx, cy, r, col)
        gfxdraw.filled_circle(surf, cx, cy, r, col)
    # petit reflet
    gfxdraw.filled_circle(surf, cx - int(7 * s), cy - int(8 * s), max(1, int(3 * s)), (255, 255, 255))
