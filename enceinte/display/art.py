"""Images de l'écran musique : pochette décodée, coins arrondis, ombre, fond
flouté/assombri, et pochette de secours générée à partir du titre."""
from __future__ import annotations

import colorsys
import hashlib
import io

import numpy as np
import pygame

from . import fonts


def load_cover(data: bytes | None) -> pygame.Surface | None:
    if not data:
        return None
    try:
        hint = "cover.png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "cover.jpg"
        return pygame.image.load(io.BytesIO(data), hint)
    except (pygame.error, ValueError):
        return None


def _square_crop(img: pygame.Surface, keep: float = 1.0) -> pygame.Surface:
    w, h = img.get_size()
    s = int(min(w, h) * keep)
    return img.subsurface(pygame.Rect((w - s) // 2, (h - s) // 2, s, s))


def _aspect_crop(img: pygame.Surface, aspect: float, keep: float = 1.0) -> pygame.Surface:
    """Partie centrale de l'image au rapport largeur / hauteur « aspect »."""
    w, h = img.get_size()
    cw, ch = (h * aspect, h) if w / h > aspect else (w, w / aspect)
    cw, ch = max(1, int(cw * keep)), max(1, int(ch * keep))
    return img.subsurface(pygame.Rect((w - cw) // 2, (h - ch) // 2, cw, ch))


def blurred_background(cover: pygame.Surface, w: int, h: int | None = None,
                       darken: int = 105) -> pygame.Surface:
    """Pochette agrandie au format de l'écran, très floutée (réductions
    successives) et assombrie uniformément (pas de vignette)."""
    h = w if h is None else h
    src = _aspect_crop(cover, w / h, 0.8)
    sw, sh = max(4, round(12 * w / max(w, h))), max(4, round(12 * h / max(w, h)))
    img = pygame.transform.smoothscale(src, (sw, sh))
    # agrandissements successifs (×2) : flou doux, sans motif carré
    while sw * 2 < w and sh * 2 < h:
        sw, sh = sw * 2, sh * 2
        img = pygame.transform.smoothscale(img, (sw, sh))
    big = pygame.transform.smoothscale(img, (w, h))
    big = big.convert() if pygame.display.get_init() and pygame.display.get_surface() else big
    big.fill((darken, darken, darken), special_flags=pygame.BLEND_MULT)
    return big


def rounded(img: pygame.Surface, size: int, radius: int) -> pygame.Surface:
    """Pochette carrée de « size » px, coins arrondis anticrénelés."""
    sq = pygame.transform.smoothscale(_square_crop(img), (size, size))
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    out.blit(sq, (0, 0))
    # masque dessiné en 4× puis réduit : bords doux
    k = 4
    big = pygame.Surface((size * k, size * k), pygame.SRCALPHA)
    pygame.draw.rect(big, (255, 255, 255, 255), big.get_rect(), border_radius=radius * k)
    mask = pygame.transform.smoothscale(big, (size, size))
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return out


def drop_shadow(size: int, radius: int, spread: int, alpha: int = 150) -> pygame.Surface:
    """Ombre douce d'un carré arrondi (taille + 2 × spread)."""
    full = size + 2 * spread
    s = pygame.Surface((full, full), pygame.SRCALPHA)
    pygame.draw.rect(s, (0, 0, 0, alpha), pygame.Rect(spread, spread, size, size),
                     border_radius=radius)
    small = pygame.transform.smoothscale(s, (max(1, full // 8),) * 2)
    return pygame.transform.smoothscale(small, (full, full))


def generated_cover(title: str, artist: str, size: int) -> pygame.Surface:
    """Pochette de secours : dégradé sombre dont les teintes dépendent du titre."""
    h = hashlib.md5(f"{title}|{artist}".encode("utf-8")).digest()
    h1, h2 = h[0] / 255, (h[0] / 255 + 0.12 + h[1] / 255 * 0.25) % 1
    c1 = np.array(colorsys.hsv_to_rgb(h1, 0.65, 0.55)) * 255
    c2 = np.array(colorsys.hsv_to_rgb(h2, 0.75, 0.22)) * 255
    c = (np.arange(size) + 0.5) / size
    x, y = np.meshgrid(c, c)
    t = np.clip((x + y) / 2, 0, 1)[..., None]
    img = c1 * (1 - t) + c2 * t
    surf = pygame.Surface((size, size))
    pygame.surfarray.blit_array(surf, np.clip(img, 0, 255).astype(np.uint8).transpose(1, 0, 2))
    letter = next((ch for ch in title if ch.isalnum()), "♪").upper()
    font = fonts.get("bold", int(size * 0.55))
    glyph = font.render(letter, True, (255, 255, 255))
    glyph.set_alpha(55)
    surf.blit(glyph, glyph.get_rect(center=(size * 0.5, size * 0.47)))
    return surf
