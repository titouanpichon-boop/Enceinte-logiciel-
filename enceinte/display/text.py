"""Outils de texte : retour à la ligne, points de suspension, rendu en bloc."""
from __future__ import annotations

import pygame

ELLIPSIS = "…"


def ellipsize(font: pygame.font.Font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:   # recherche dichotomique du plus long préfixe qui tient
        mid = (lo + hi + 1) // 2
        if font.size(text[:mid].rstrip() + ELLIPSIS)[0] <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + ELLIPSIS


def wrap(font: pygame.font.Font, text: str, width: int, max_lines: int | None = None) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}" if cur else w
        if font.size(trial)[0] <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        # mot plus long que la ligne : coupé
        while font.size(w)[0] > width and len(w) > 1:
            n = len(w)
            while n > 1 and font.size(w[:n])[0] > width:
                n -= 1
            lines.append(w[:n])
            w = w[n:]
        cur = w
    if cur:
        lines.append(cur)
    if max_lines is not None and len(lines) > max_lines:
        rest = " ".join(lines[max_lines - 1:])
        lines = lines[:max_lines - 1] + [ellipsize(font, rest, width)]
    return lines or [""]


def render_block(font: pygame.font.Font, lines: list[str], color, align: str = "left",
                 width: int | None = None, line_gap: float = 0.0) -> pygame.Surface:
    """Rend plusieurs lignes dans une seule surface transparente."""
    surfs = [font.render(l, True, color) for l in lines]
    lh = font.get_linesize()
    step = int(lh * (1 + line_gap))
    w = width or max((s.get_width() for s in surfs), default=1)
    h = step * (len(surfs) - 1) + lh if surfs else lh
    out = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    for i, s in enumerate(surfs):
        if align == "center":
            x = (w - s.get_width()) // 2
        elif align == "right":
            x = w - s.get_width()
        else:
            x = 0
        out.blit(s, (x, i * step))
    return out
