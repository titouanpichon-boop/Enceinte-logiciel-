"""Écran de l'heure : fond rouge plein carré et chiffre de l'heure en mosaïque
de tuiles posées sur une sphère (effet bombé), « a.m. » / « p.m. » en bas.

L'image entière est calculée avec numpy une fois par heure (ou au changement
de couleur des tuiles), puis mise en cache sous forme de Surface pygame.
"""
from __future__ import annotations

import numpy as np
import pygame

from .. import fonts
from . import pixelfont

RED = (0xD8, 0x28, 0x3A)
DEFAULT_TILE_COLOR = "#F3E7D3"   # ivoire chaud (réglable : config « tile_color »)

# Mosaïque, en unités « cadran » : demi-côté du carré = 1 / DIAL_SCALE
DIAL_SCALE = 1.0 / 0.80   # le chiffre occupe la zone centrale (marges autour)
SPHERE_R = 1.13           # rayon de la sphère virtuelle (plus petit = plus bombé)
GLYPH_HALF_H = 0.88       # demi-hauteur du chiffre avant déformation
TILE_ASPECT = 1.30        # tuiles plus larges que hautes
JOINT_X, JOINT_Y = 0.16, 0.17  # largeur des joints (fraction de cellule)
MAX_W = 2.55              # largeur max du texte (deux chiffres : on réduit)
MERIDIEM_Y = 0.86         # position verticale de a.m./p.m. (fraction du demi-côté)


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


def build_face(size: int, text: str, meridiem: str | None,
               tile_color=DEFAULT_TILE_COLOR, ss: int = 2) -> pygame.Surface:
    """Image complète du carré pour l'heure « text » (ex. « 7 », « 10 »)."""
    n = size * ss
    c = ((np.arange(n, dtype=np.float32) + 0.5) / n * 2.0 - 1.0)
    x, y = np.meshgrid(c, c)              # carré normalisé, -1..1
    u, v = x * DIAL_SCALE, y * DIAL_SCALE  # unités « cadran »

    # Projection sphérique : le chiffre est posé sur une sphère vue de face.
    rho = np.sqrt(u * u + v * v) / SPHERE_R
    on_sphere = rho < 0.999
    rho_c = np.clip(rho, 1e-6, 0.999)
    k = np.arcsin(rho_c) / rho_c          # ≥ 1, croît vers les bords → compression
    su, sv = u * k, v * k
    nz = np.sqrt(1 - rho_c * rho_c)       # normale de la sphère (éclairage)

    # Grille du chiffre, centrée sur les tuiles réellement allumées
    bmp = pixelfont.text_bitmap(text)
    rows, cols = bmp.shape
    r0, r1, c0, c1 = _lit_bbox(bmp)
    cell_h = 2 * GLYPH_HALF_H / rows
    cell_w = cell_h * TILE_ASPECT
    if (c1 - c0) * cell_w > MAX_W:
        cell_w = MAX_W / (c1 - c0)
        cell_h = cell_w / TILE_ASPECT
    gx = su / cell_w + (c0 + c1) / 2
    gy = sv / cell_h + (r0 + r1) / 2
    ci = np.floor(gx).astype(np.int32)
    cj = np.floor(gy).astype(np.int32)
    fx, fy = gx - ci, gy - cj
    inside = on_sphere & (ci >= 0) & (ci < cols) & (cj >= 0) & (cj < rows)
    on = np.zeros_like(inside)
    on[inside] = bmp[cj[inside], ci[inside]]
    jx, jy = JOINT_X / 2, JOINT_Y / 2
    tile = on & (fx > jx) & (fx < 1 - jx) & (fy > jy) & (fy < 1 - jy)

    # Fond rouge : léger halo au centre, plus sombre vers les bords et les coins
    r = np.sqrt(x * x + y * y)
    red_shade = 1.06 - 0.42 * _smoothstep(0.15, 1.45, r) - 0.04 * y
    img = np.array(RED, dtype=np.float32)[None, None, :] * red_shade[..., None]

    # Tuiles : éclairage sphérique, reflet spéculaire, biseau haut/bas
    base = np.array(parse_color(tile_color), dtype=np.float32)
    lam = 0.50 + 0.50 * nz ** 1.4
    bevel = 0.10 * (0.5 - fy) + 0.04 * (0.5 - fx)
    spec = 0.22 * np.exp(-((u + 0.38) ** 2 + (v + 0.45) ** 2) / 0.18)
    tile_rgb = base[None, None, :] * (lam + bevel)[..., None] + 255.0 * spec[..., None]
    # ombre portée douce des tuiles sur le rouge (relief)
    img = np.where(tile[..., None], tile_rgb, img)

    # Réduction ss× (moyenne) → anticrénelage
    img = img.reshape(size, ss, size, ss, 3).mean(axis=(1, 3))
    surf = _to_surface(img)
    if meridiem:
        _draw_meridiem(surf, meridiem, size, parse_color(tile_color))
    return surf


def _draw_meridiem(surf: pygame.Surface, label: str, size: int, color) -> None:
    font = fonts.get("serif_italic", int(size * 0.060))
    cx, cy = size / 2, size / 2 * (1 + MERIDIEM_Y)
    shadow = font.render(label, True, (90, 10, 20))
    shadow.set_alpha(150)
    text = font.render(label, True, color)
    surf.blit(shadow, shadow.get_rect(center=(cx + 1, cy + 2)))
    surf.blit(text, text.get_rect(center=(cx, cy)))
