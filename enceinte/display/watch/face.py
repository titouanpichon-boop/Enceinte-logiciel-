"""Cadran « coussin » : boîtier poli, réhaut argent brossé, index, cadran rouge
et mosaïque bombée du chiffre de l'heure.

Tout est calculé avec numpy une seule fois (fond) ou une fois par heure
(cadran rouge + mosaïque), puis mis en cache sous forme de Surface pygame.
Coordonnées normalisées : le carré va de -1 à 1, y vers le bas.
"""
from __future__ import annotations

import math

import numpy as np
import pygame

from .. import fonts
from . import pixelfont

# --- géométrie (unités normalisées, demi-côté du carré = 1) ---------------
N_CASE = 4.6          # exposant de la superellipse du boîtier
N_DIAL = 4.0          # exposant de la superellipse du cadran rouge
CASE_R = 0.985        # bord extérieur du boîtier
BEZEL_IN = 0.905      # fin de la lunette polie
RING_IN = 0.748       # bord intérieur du réhaut argent
DIAL_R = 0.735        # bord du cadran rouge (en retrait sous le réhaut)
INDEX_IN, INDEX_OUT = 0.785, 0.868

RED = np.array([0xD8, 0x28, 0x3A], dtype=np.float32)
SILVER = np.array([214, 216, 221], dtype=np.float32)
STEEL = np.array([196, 200, 207], dtype=np.float32)
TILE = np.array([206, 208, 213], dtype=np.float32)

# mosaïque (unités « cadran » : demi-côté du cadran rouge = 1)
SPHERE_R = 1.13       # rayon de la sphère virtuelle (plus petit = plus bombé)
GLYPH_HALF_H = 0.88   # demi-hauteur du chiffre avant déformation
GLYPH_OFFSET_Y = -0.10
TILE_ASPECT = 1.30    # tuiles plus larges que hautes
JOINT_X, JOINT_Y = 0.16, 0.17  # largeur des joints (fraction de cellule)


def _grid(size: int, ss: int = 1):
    n = size * ss
    c = (np.arange(n, dtype=np.float32) + 0.5) / n * 2.0 - 1.0
    x, y = np.meshgrid(c, c)
    return x, y


def _superellipse(x, y, n):
    return (np.abs(x) ** n + np.abs(y) ** n) ** (1.0 / n)


def _cov(field, edge, px, inside=True):
    """Couverture anticrénelée d'un bord (field < edge si inside)."""
    d = (edge - field) if inside else (field - edge)
    return np.clip(d / px + 0.5, 0.0, 1.0)


def _smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _to_surface(rgb: np.ndarray, alpha: np.ndarray | None = None) -> pygame.Surface:
    rgb8 = np.clip(rgb, 0, 255).astype(np.uint8)
    h, w = rgb8.shape[:2]
    if alpha is None:
        surf = pygame.Surface((w, h))
    else:
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.surfarray.blit_array(surf, rgb8.transpose(1, 0, 2))
    if alpha is not None:
        a = pygame.surfarray.pixels_alpha(surf)
        a[:] = np.clip(alpha * 255, 0, 255).astype(np.uint8).T
        del a
    return surf


# --- fond fixe --------------------------------------------------------------
def build_background(size: int) -> pygame.Surface:
    x, y = _grid(size)
    px = 2.0 / size
    f_case = _superellipse(x, y, N_CASE)
    f_dial = _superellipse(x, y, N_DIAL)
    ang = np.arctan2(y, x)
    rng = np.random.default_rng(7)

    img = np.zeros((size, size, 3), dtype=np.float32)

    # Boîtier / lunette polie : profil arrondi + reflets selon l'angle
    t = np.clip((f_case - BEZEL_IN) / (CASE_R - BEZEL_IN), 0, 1)
    profile = 0.60 + 0.32 * np.cos(np.pi * (t - 0.30))
    reflect = 0.07 * np.sin(2.0 * ang + 0.9) + 0.05 * np.sin(5.0 * ang + 2.0)
    light = -0.10 * y - 0.05 * x
    shade = profile + reflect + light
    shade -= 0.35 * _smoothstep(0.88, 1.0, t)        # arête extérieure sombre
    shade += 0.18 * (1 - _smoothstep(0.0, 0.10, t))  # filet brillant intérieur
    bezel = STEEL[None, None, :] * shade[..., None]

    # Réhaut argent brossé (rayons de soleil très fins) + dégradé de lumière
    streaks = rng.normal(0, 1, 2048).astype(np.float32)
    streaks = np.convolve(streaks, np.ones(3) / 3, mode="same")
    idx = ((ang + np.pi) / (2 * np.pi) * 2047).astype(np.int32)
    tr = np.clip((f_case - RING_IN) / (BEZEL_IN - RING_IN), 0, 1)
    ring_shade = 1.0 + 0.018 * streaks[idx] - 0.06 * y + 0.03 * (tr - 0.5)
    ring_shade -= 0.10 * (1 - _smoothstep(0.0, 0.12, tr))  # pente vers le cadran
    ring = SILVER[None, None, :] * ring_shade[..., None]
    lip = 1 - _smoothstep(0.0, 0.035, np.abs(f_case - RING_IN - 0.004) / 0.05)
    ring = ring * (1 - lip[..., None]) + np.array([244, 245, 248])[None, None, :] * lip[..., None]

    # Gorge sombre entre réhaut et cadran (visible avant le cadran rouge)
    groove = np.array([60, 22, 28], dtype=np.float32)

    a_case = _cov(f_case, CASE_R, px)
    a_ring = _cov(f_case, BEZEL_IN, px)
    a_groove = _cov(f_case, RING_IN, px)
    img = bezel * a_case[..., None]
    img = img * (1 - a_ring[..., None]) + ring * a_ring[..., None]
    img = img * (1 - a_groove[..., None]) + groove[None, None, :] * a_groove[..., None]

    surf = _to_surface(img)
    _draw_indices(surf, size)
    return surf


def _squircle_point(theta_deg: float, f: float, n: float, size: int):
    th = math.radians(theta_deg)
    dx, dy = math.sin(th), -math.cos(th)
    r = f / (abs(dx) ** n + abs(dy) ** n) ** (1.0 / n)
    half = size / 2
    return half + dx * r * half, half + dy * r * half


def _draw_indices(surf: pygame.Surface, size: int) -> None:
    from pygame import gfxdraw

    for k in range(12):
        theta = k * 30.0
        x0, y0 = _squircle_point(theta, INDEX_IN, N_CASE, size)
        x1, y1 = _squircle_point(theta, INDEX_OUT, N_CASE, size)
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln
        w = size * (0.0115 if k in (0, 6) else 0.0048)
        poly = [(x0 + nx * w, y0 + ny * w), (x1 + nx * w, y1 + ny * w),
                (x1 - nx * w, y1 - ny * w), (x0 - nx * w, y0 - ny * w)]
        # ombre légère, puis index poli (côté clair / côté sombre)
        sh = [(px + 1.2, py + 1.6) for px, py in poly]
        gfxdraw.filled_polygon(surf, sh, (150, 152, 158))
        gfxdraw.aapolygon(surf, poly, (120, 122, 128))
        gfxdraw.filled_polygon(surf, poly, (182, 185, 192))
        half_poly = [poly[0], poly[1], (x1, y1), (x0, y0)]
        gfxdraw.filled_polygon(surf, half_poly, (238, 239, 243))


# --- cadran rouge + mosaïque (une fois par heure) ---------------------------
def dial_box(size: int) -> pygame.Rect:
    half = size / 2
    r = int(math.ceil(DIAL_R * half)) + 1
    return pygame.Rect(int(half - r), int(half - r), 2 * r, 2 * r)


def build_dial(size: int, text: str, meridiem: str | None, ss: int = 2) -> pygame.Surface:
    """Cadran rouge avec la mosaïque bombée de « text » (ex. « 7 », « 10 »)."""
    box = dial_box(size)
    n = box.width
    half = size / 2
    dial_half_px = DIAL_R * half
    # coordonnées en unités « cadran » (bord du cadran ≈ 1), suréchantillonnées
    c = ((np.arange(n * ss, dtype=np.float32) + 0.5) / ss + box.x - half) / dial_half_px
    u, v = np.meshgrid(c, c)

    # Projection sphérique : l'image est posée sur une sphère vue de face.
    rho = np.sqrt(u * u + v * v) / SPHERE_R
    rho_c = np.clip(rho, 1e-6, 0.999)
    k = np.arcsin(rho_c) / rho_c          # ≥ 1, croît vers les bords → compression
    su, sv = u * k, v * k
    nz = np.sqrt(1 - rho_c * rho_c)       # normale de la sphère (éclairage)

    # Cellules de la grille du chiffre
    bmp = pixelfont.text_bitmap(text)
    rows, cols = bmp.shape
    cell_h = 2 * GLYPH_HALF_H / rows
    cell_w = cell_h * TILE_ASPECT
    max_w = 2.55                          # largeur max (2 chiffres : on réduit)
    if cols * cell_w > max_w:
        cell_w = max_w / cols
        cell_h = cell_w / TILE_ASPECT
    gx = (su + cols * cell_w / 2) / cell_w
    gy = (sv - GLYPH_OFFSET_Y + rows * cell_h / 2) / cell_h
    ci = np.floor(gx).astype(np.int32)
    cj = np.floor(gy).astype(np.int32)
    fx, fy = gx - ci, gy - cj
    inside = (ci >= 0) & (ci < cols) & (cj >= 0) & (cj < rows)
    on = np.zeros_like(inside)
    on[inside] = bmp[cj[inside], ci[inside]]
    # tuile = cellule moins les joints (bords adoucis par le suréchantillonnage)
    jx, jy = JOINT_X / 2, JOINT_Y / 2
    tile = on & (fx > jx) & (fx < 1 - jx) & (fy > jy) & (fy < 1 - jy)

    # Cadran rouge : dégradé radial plus sombre vers les bords + ombre du réhaut
    r_dial = _superellipse(u, v, N_DIAL)
    red_shade = 1.0 - 0.38 * np.clip(r_dial, 0, 1.1) ** 2.6 - 0.05 * v
    shadow_field = _superellipse(u, v - 0.07, N_DIAL)  # ombre décalée vers le bas
    red_shade *= 1 - 0.45 * _smoothstep(0.86, 1.0, shadow_field)
    img = RED[None, None, :] * red_shade[..., None]

    # Tuiles argent : éclairage sphérique, reflet spéculaire, biseau haut/bas
    lam = 0.50 + 0.50 * nz ** 1.4
    spec = 0.20 * np.exp(-((u + 0.38) ** 2 + (v + 0.45) ** 2) / 0.18)
    bevel = 0.10 * (0.5 - fy) + 0.04 * (0.5 - fx)
    tshade = lam + spec + bevel
    tile_rgb = TILE[None, None, :] * tshade[..., None]
    img = np.where(tile[..., None], tile_rgb, img)
    # le réhaut fait aussi de l'ombre sur les tuiles
    img *= (1 - 0.30 * _smoothstep(0.88, 1.0, shadow_field))[..., None]

    # Réduction ss× (moyenne) → anticrénelage
    img = img.reshape(n, ss, n, ss, 3).mean(axis=(1, 3))
    c1 = (np.arange(n, dtype=np.float32) + 0.5 + box.x - half) / dial_half_px
    uu, vv = np.meshgrid(c1, c1)
    alpha = _cov(_superellipse(uu, vv, N_DIAL), 1.0, 1.0 / dial_half_px)
    surf = _to_surface(img, alpha)

    if meridiem:
        _draw_meridiem(surf, meridiem, size)
    return surf


def _draw_meridiem(surf: pygame.Surface, label: str, size: int) -> None:
    font = fonts.get("serif_italic", int(size * 0.056))
    w, h = surf.get_size()
    cx, cy = w / 2, h / 2 + DIAL_R * size / 2 * 0.855
    shadow = font.render(label, True, (90, 10, 20))
    shadow.set_alpha(150)
    text = font.render(label, True, (240, 236, 236))
    surf.blit(shadow, shadow.get_rect(center=(cx + 1, cy + 2)))
    surf.blit(text, text.get_rect(center=(cx, cy)))
