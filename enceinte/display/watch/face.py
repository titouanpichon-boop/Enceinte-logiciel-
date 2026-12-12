"""Écran de l'heure : fond de couleur uni sur tout l'écran et chiffre de
l'heure en mosaïque de tuiles arrondies posées sur une sphère (effet bombé),
avec une ombre douce. En bas, discrètement,
l'heure complète « 10:09 a.m. ».

L'image de fond + mosaïque est calculée avec numpy une fois par heure (ou au
changement de couleur), puis mise en cache. Seule la petite ligne du bas est
redessinée chaque minute.
"""
from __future__ import annotations

import numpy as np
import pygame

from .. import fonts
from . import pixelfont

DEFAULT_BG_COLOR = "#D8283A"     # rouge (réglable : config « bg_color »)
DEFAULT_TILE_COLOR = "#F3E7D3"   # ivoire chaud (réglable : config « tile_color »)

# Mosaïque, en unités « cadran » : demi-côté du carré = 1 / DIAL_SCALE
DIAL_SCALE = 1.08   # plus grand = chiffre plus petit (marges autour)
SPHERE_R = 1.00           # rayon de la sphère virtuelle (silhouette)
BULGE = 2.2               # force de l'effet bombé (1 = sphère simple, plus = plus bombé)
GLYPH_HALF_H = 0.84       # demi-hauteur du chiffre avant déformation
TILE_ASPECT = 1.30        # tuiles plus larges que hautes
JOINT_X, JOINT_Y = 0.16, 0.17  # largeur des joints (fraction de cellule)
MAX_W = 2.3              # largeur max du texte (deux chiffres : on réduit)
LABEL_Y = 0.86            # position verticale de la ligne du bas (fraction du demi-côté)
ELONGATION = 0.86         # écran en hauteur : part de la hauteur occupée par l'ellipsoïde


def parse_color(value, default=DEFAULT_TILE_COLOR) -> tuple[int, int, int]:
    """« #RRGGBB » ou (r, g, b) → (r, g, b) ; valeur invalide → couleur par défaut."""
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return tuple(max(0, min(255, int(c))) for c in value)  # type: ignore[return-value]
        except (TypeError, ValueError):
            pass
    if isinstance(value, str):
        s = value.strip().lstrip("#")
        if len(s) == 6:
            try:
                return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
            except ValueError:
                pass
    if value == default:
        return (255, 255, 255)
    return parse_color(default)


def _smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _to_surface(rgb: np.ndarray) -> pygame.Surface:
    rgb8 = np.clip(rgb, 0, 255).astype(np.uint8)
    h, w = rgb8.shape[:2]
    surf = pygame.Surface((w, h))
    pygame.surfarray.blit_array(surf, rgb8.transpose(1, 0, 2))
    return surf


def _lit_bbox(bmp: np.ndarray):
    rows = np.where(bmp.any(axis=1))[0]
    cols = np.where(bmp.any(axis=0))[0]
    return rows[0], rows[-1] + 1, cols[0], cols[-1] + 1


def build_face(size: int, text: str, tile_color=DEFAULT_TILE_COLOR,
               bg_color=DEFAULT_BG_COLOR, ss: int = 2, height: int | None = None) -> pygame.Surface:
    """Fond + mosaïque de l'écran (size × height) pour l'heure « text »."""
    return build_mosaic(size, pixelfont.text_bitmap(text), tile_color, bg_color, ss,
                        height=height)


BAND = 50   # lignes de sortie calculées à la fois : borne la mémoire (Pi Zero, 512 Mo)


def build_mosaic(size: int, bmp: np.ndarray, tile_color=DEFAULT_TILE_COLOR,
                 bg_color=DEFAULT_BG_COLOR, ss: int = 2, dial_scale: float = DIAL_SCALE,
                 tile_aspect: float = TILE_ASPECT, height: int | None = None) -> pygame.Surface:
    """Fond + mosaïque bombée d'un motif booléen quelconque [ligne, colonne],
    sur une image size × height (carrée par défaut).

    Écran en hauteur : la sphère devient un ellipsoïde étiré verticalement,
    pour que le chiffre profite de toute la hauteur ; les tuiles gardent
    leurs proportions.

    Calcul par bandes horizontales : quelques Mo au lieu de ~250 Mo d'un coup.
    """
    width = size
    height = size if height is None else height
    n = width * ss
    c = ((np.arange(n, dtype=np.float32) + 0.5) / n * 2.0 - 1.0)
    # vertical : mêmes unités que l'horizontale (demi-largeur = 1)
    m = height * ss
    cy_ = (np.arange(m, dtype=np.float32) + 0.5) / n * 2.0 - height / width
    ay = max(1.0, height / width * ELONGATION)   # demi-hauteur de l'ellipsoïde

    # Grille du chiffre, centrée sur les tuiles réellement allumées
    rows, cols = bmp.shape
    r0, r1, c0, c1 = _lit_bbox(bmp)
    cell_h = 2 * GLYPH_HALF_H * ay / rows
    cell_w = cell_h * tile_aspect
    if (c1 - c0) * cell_w > MAX_W:
        cell_w = MAX_W / (c1 - c0)
        cell_h = cell_w / tile_aspect
    grid = (cell_w, cell_h, (c0 + c1) / 2, (r0 + r1) / 2, ay)
    bg = np.array(parse_color(bg_color, DEFAULT_BG_COLOR), dtype=np.float32)
    base = np.array(parse_color(tile_color), dtype=np.float32)

    out = np.empty((height, width, 3), dtype=np.float32)
    for a in range(0, height, BAND):
        b = min(height, a + BAND)
        x, y = np.meshgrid(c, cy_[a * ss:b * ss])
        band = _mosaic_band(x, y, bmp, grid, bg, base, dial_scale)
        out[a:b] = band.reshape(b - a, ss, width, ss, 3).mean(axis=(1, 3))  # anticrénelage
    return _to_surface(out)


TILE_RADIUS = 0.16         # arrondi des coins des tuiles (fraction de la hauteur de cellule)
SHADOW_OFFSET = (0.012, 0.028)   # ombre portée des tuiles (vers le bas, unités du carré)
SHADOW_STRENGTH = 0.38


def _tile_distance(x, y, bmp, grid, dial_scale, ox=0.0, oy=0.0, cells=False):
    """Distance signée au bord de la tuile allumée la plus proche (négative
    dedans), en hauteurs de cellule, plus les termes d'éclairage.
    cells=True : renvoie aussi la cellule (colonne, ligne) de chaque point."""
    rows, cols = bmp.shape
    cell_w, cell_h, cx, cy, ay = grid
    u, v = (x - ox) * dial_scale, (y - oy) * dial_scale  # unités « cadran »

    # Projection sphérique : le chiffre est posé sur une sphère vue de face
    # (ellipsoïde de demi-hauteur « ay » sur un écran en hauteur).
    rho = np.sqrt(u * u + (v / ay) ** 2) / SPHERE_R
    rho_c = np.clip(rho, 1e-6, 0.999)
    # ≥ 1, croît vers les bords → compression ; BULGE accentue le contraste
    # entre le centre (agrandi) et les bords (écrasés).
    k = (np.arcsin(rho_c) / rho_c) ** BULGE
    gx = u * k / cell_w + cx
    gy = v * k / cell_h + cy
    ci = np.floor(gx).astype(np.int32)
    cj = np.floor(gy).astype(np.int32)
    fx, fy = gx - ci, gy - cj
    inside = (rho < 0.999) & (ci >= 0) & (ci < cols) & (cj >= 0) & (cj < rows)
    on = np.zeros_like(inside)
    on[inside] = bmp[cj[inside], ci[inside]]

    # rectangle aux coins arrondis, joints compris
    aspect = cell_w / cell_h
    px, py = (fx - 0.5) * aspect, fy - 0.5
    hx, hy = (1 - JOINT_X) / 2 * aspect, (1 - JOINT_Y) / 2
    r = TILE_RADIUS
    qx, qy = np.abs(px) - (hx - r), np.abs(py) - (hy - r)
    d = (np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2)
         + np.minimum(np.maximum(qx, qy), 0) - r)
    d = np.where(on, d, 1.0)
    nz = np.sqrt(1 - rho_c * rho_c)       # normale de la sphère (éclairage)
    if cells:
        return d, u, v, nz, fy, np.where(on, cj * cols + ci, -1)
    return d, u, v, nz, fy


def _mosaic_band(x, y, bmp, grid, bg, base, dial_scale):
    d, u, v, nz, fy = _tile_distance(x, y, bmp, grid, dial_scale)
    v = v / grid[4]

    # Fond uni (pas de vignette), assombri sous l'ombre douce des tuiles
    img = np.broadcast_to(bg, x.shape + (3,)).astype(np.float32)
    ds = _tile_distance(x, y, bmp, grid, dial_scale, *SHADOW_OFFSET)[0]
    shadow = 1 - _smoothstep(-0.10, 0.30, ds)
    img = img * (1 - SHADOW_STRENGTH * shadow)[..., None]

    tile_rgb = _tile_rgb(base, d, u, v, nz, fy)
    alpha = 1 - _smoothstep(-0.012, 0.012, d)   # bord net, anticrénelé
    return img * (1 - alpha[..., None]) + tile_rgb * alpha[..., None]


def _tile_rgb(base, d, u, v, nz, fy):
    """Couleur des tuiles : éclairage sphérique, léger biseau sur le pourtour, reflet."""
    lam = 0.55 + 0.45 * nz ** 1.2
    edge = _smoothstep(-0.10, 0.0, d)
    top = 0.07 * (0.5 - fy)
    spec = 0.14 * np.exp(-((u + 0.38) ** 2 + (v + 0.45) ** 2) / 0.18)
    return base[None, None, :] * (lam + top - 0.10 * edge)[..., None] + 255.0 * spec[..., None]


def label_y(width: int, height: int) -> float:
    """Centre vertical de la ligne du bas : même distance au bas de l'écran
    que sur le carré d'origine."""
    return height - width / 2 * (1 - LABEL_Y)


def draw_label(surf: pygame.Surface, label: str, size: int,
               color, bg_color=DEFAULT_BG_COLOR) -> None:
    """Ligne discrète en bas de l'écran (ex. « 10:09 a.m. »)."""
    font = fonts.get("rounded", int(size * 0.050))
    cx, cy = size / 2, label_y(size, surf.get_height())
    shadow = font.render(label, True, (0, 0, 0))
    shadow.set_alpha(70)
    text = font.render(label, True, color)
    text.set_alpha(225)
    surf.blit(shadow, shadow.get_rect(center=(cx + 1, cy + 2)))
    surf.blit(text, text.get_rect(center=(cx, cy)))
