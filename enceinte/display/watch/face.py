"""Écran de l'heure : fond de couleur plein carré et chiffre de l'heure en
mosaïque de tuiles posées sur une sphère (effet bombé). En bas, discrètement,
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
               bg_color=DEFAULT_BG_COLOR, ss: int = 2) -> pygame.Surface:
    """Fond + mosaïque du carré pour l'heure « text » (ex. « 7 », « 10 »)."""
    return build_mosaic(size, pixelfont.text_bitmap(text), tile_color, bg_color, ss)


BAND = 50   # lignes de sortie calculées à la fois : borne la mémoire (Pi Zero, 512 Mo)


def build_mosaic(size: int, bmp: np.ndarray, tile_color=DEFAULT_TILE_COLOR,
                 bg_color=DEFAULT_BG_COLOR, ss: int = 2, dial_scale: float = DIAL_SCALE,
                 tile_aspect: float = TILE_ASPECT) -> pygame.Surface:
    """Fond + mosaïque bombée d'un motif booléen quelconque [ligne, colonne].

    Calcul par bandes horizontales : quelques Mo au lieu de ~250 Mo d'un coup.
    """
    n = size * ss
    c = ((np.arange(n, dtype=np.float32) + 0.5) / n * 2.0 - 1.0)

    # Grille du chiffre, centrée sur les tuiles réellement allumées
    rows, cols = bmp.shape
    r0, r1, c0, c1 = _lit_bbox(bmp)
    cell_h = 2 * GLYPH_HALF_H / rows
    cell_w = cell_h * tile_aspect
    if (c1 - c0) * cell_w > MAX_W:
        cell_w = MAX_W / (c1 - c0)
        cell_h = cell_w / tile_aspect
    grid = (cell_w, cell_h, (c0 + c1) / 2, (r0 + r1) / 2)
    bg = np.array(parse_color(bg_color, DEFAULT_BG_COLOR), dtype=np.float32)
    base = np.array(parse_color(tile_color), dtype=np.float32)

    out = np.empty((size, size, 3), dtype=np.float32)
    for a in range(0, size, BAND):
        b = min(size, a + BAND)
        x, y = np.meshgrid(c, c[a * ss:b * ss])
        band = _mosaic_band(x, y, bmp, grid, bg, base, dial_scale)
        out[a:b] = band.reshape(b - a, ss, size, ss, 3).mean(axis=(1, 3))  # anticrénelage
    return _to_surface(out)


def _mosaic_band(x, y, bmp, grid, bg, base, dial_scale):
    rows, cols = bmp.shape
    cell_w, cell_h, cx, cy = grid
    u, v = x * dial_scale, y * dial_scale  # unités « cadran »

    # Projection sphérique : le chiffre est posé sur une sphère vue de face.
    rho = np.sqrt(u * u + v * v) / SPHERE_R
    on_sphere = rho < 0.999
    rho_c = np.clip(rho, 1e-6, 0.999)
    # ≥ 1, croît vers les bords → compression ; BULGE accentue le contraste
    # entre le centre (agrandi) et les bords (écrasés).
    k = (np.arcsin(rho_c) / rho_c) ** BULGE
    su, sv = u * k, v * k
    nz = np.sqrt(1 - rho_c * rho_c)       # normale de la sphère (éclairage)

    gx = su / cell_w + cx
    gy = sv / cell_h + cy
    ci = np.floor(gx).astype(np.int32)
    cj = np.floor(gy).astype(np.int32)
    fx, fy = gx - ci, gy - cj
    inside = on_sphere & (ci >= 0) & (ci < cols) & (cj >= 0) & (cj < rows)
    on = np.zeros_like(inside)
    on[inside] = bmp[cj[inside], ci[inside]]
    jx, jy = JOINT_X / 2, JOINT_Y / 2
    tile = on & (fx > jx) & (fx < 1 - jx) & (fy > jy) & (fy < 1 - jy)

    # Fond : léger halo au centre, plus sombre vers les bords et les coins
    r = np.sqrt(x * x + y * y)
    bg_shade = 1.06 - 0.42 * _smoothstep(0.15, 1.45, r) - 0.04 * y
    img = bg[None, None, :] * bg_shade[..., None]

    # Tuiles : éclairage sphérique, reflet spéculaire, biseau haut/bas
    lam = 0.42 + 0.58 * nz ** 1.2
    bevel = 0.10 * (0.5 - fy) + 0.04 * (0.5 - fx)
    spec = 0.22 * np.exp(-((u + 0.38) ** 2 + (v + 0.45) ** 2) / 0.18)
    tile_rgb = base[None, None, :] * (lam + bevel)[..., None] + 255.0 * spec[..., None]
    return np.where(tile[..., None], tile_rgb, img)


def draw_label(surf: pygame.Surface, label: str, size: int,
               color, bg_color=DEFAULT_BG_COLOR) -> None:
    """Ligne discrète en bas du carré (ex. « 10:09 a.m. »)."""
    font = fonts.get("rounded", int(size * 0.054))
    cx, cy = size / 2, size / 2 * (1 + LABEL_Y)
    shade = tuple(int(c * 0.40) for c in parse_color(bg_color, DEFAULT_BG_COLOR))
    shadow = font.render(label, True, shade)
    shadow.set_alpha(150)
    text = font.render(label, True, color)
    text.set_alpha(225)
    surf.blit(shadow, shadow.get_rect(center=(cx + 1, cy + 2)))
    surf.blit(text, text.get_rect(center=(cx, cy)))
