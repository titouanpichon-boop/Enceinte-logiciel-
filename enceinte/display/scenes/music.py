"""Scène Musique.

Deux mises en page, sur fond de pochette agrandie, floutée et assombrie :
- sans paroles : grande pochette centrée, titre (défilant s'il est trop long),
  artiste ;
- avec paroles : pochette en haut à gauche, titre/artiste/album à côté, puis
  les paroles synchronisées (ligne en cours en blanc gras, suivantes plus
  petites et estompées, défilement vertical fluide).

Tout ce qui ne bouge pas (fond, pochette, textes) est rendu une fois par
morceau ; à chaque image on ne fait que des copies de surfaces.
"""
from __future__ import annotations

import math

import pygame

from .. import art, fonts, text
from .base import Scene

WHITE = (255, 255, 255)
LEAD_MS = 150             # anticipe légèrement le changement de ligne
MARQUEE_SPEED = 0.07      # fraction de la largeur de l'écran par seconde
MARQUEE_PAUSE_S = 2.5
PAUSE_BLUR_S = 0.45       # durée du passage net ↔ flou (pause / reprise)
PAUSE_BLUR_DIV = 12       # force du flou de pause (réduction ÷ 12 puis agrandissement)
EMPTY_LINE = "• • •"      # ligne instrumentale


class MusicScene(Scene):
    def __init__(self, size: int, height: int | None = None):
        super().__init__(size, height)
        self.snap = None
        self.wants_fade = False
        self._key = None
        self._layout = None
        self._dirty = True
        self._paused = None
        self._blur = 0.0          # 0 = net, 1 = flou complet (pause)

    # -- données -------------------------------------------------------------
    def set_media(self, snap, lyrics_enabled: bool = True) -> None:
        self.snap = snap
        st = snap.state
        if not st.has_track:
            return
        show_lyrics = bool(lyrics_enabled and snap.lyrics is not None and len(snap.lyrics))
        key = (st.track.key, st.track.title, st.track.artist, st.track.album,
               id(snap.cover), snap.cover_done, show_lyrics,
               id(snap.lyrics) if show_lyrics else None)
        if key != self._key:
            first = self._key is None
            self._key = key
            self._build(st.track, snap.cover, snap.lyrics if show_lyrics else None)
            self.wants_fade = not first
            self._dirty = True
        self._paused = not st.playing

    # -- construction (une fois par morceau / changement de mise en page) ----
    def _build(self, track, cover_bytes, lyrics) -> None:
        S = self.size
        img = art.load_cover(cover_bytes)
        if img is None:
            img = art.generated_cover(track.title, track.artist, 400)
        self.bg = art.blurred_background(img, self.w, self.h)
        self.lyrics = lyrics
        if lyrics:
            self._build_lyrics_layout(track, img)
        else:
            self._build_cover_layout(track, img)

    def _build_cover_layout(self, track, img) -> None:
        S, H = self.size, self.h
        self._layout = "cover"
        tall = H > S * 1.2   # écran en hauteur : grande pochette, bloc centré
        cs, r = (int(S * 0.80), int(S * 0.034)) if tall else (int(S * 0.56), int(S * 0.028))
        self.cover = art.rounded(img, cs, r)
        top = int(S * 0.105)
        if tall:   # pochette + titre + artiste centrés, un peu au-dessus du milieu
            block = cs + int(S * 0.045) + int(S * 0.056 * 1.4) + int(S * 0.036 * 1.4)
            top = max(int(S * 0.08), int((H - block) * 0.42))
        self.cover_pos = ((S - cs) // 2, top)
        spread = int(S * 0.045)
        self.shadow = art.drop_shadow(cs, r, spread, 170)
        self.shadow_pos = (self.cover_pos[0] - spread, self.cover_pos[1] - spread + int(S * 0.015))

        margin = int(S * 0.07)
        self.text_w = S - 2 * margin
        self.text_x = margin
        tfont = fonts.get("bold", int(S * (0.062 if tall else 0.056)))
        self.title = tfont.render(track.title, True, WHITE)
        self.title_y = self.cover_pos[1] + cs + int(S * 0.045)
        self.marquee = self.title.get_width() > self.text_w
        self._mt = 0.0
        if self.marquee:
            fade = int(S * 0.05)
            self._mbuf = pygame.Surface((self.text_w, self.title.get_height()), pygame.SRCALPHA)
            self._mmask = _edge_mask(self.text_w, self.title.get_height(), fade)
            self._mgap = int(S * 0.12)
        afont = fonts.get("medium", int(S * (0.040 if tall else 0.036)))
        self.artist = afont.render(text.ellipsize(afont, track.artist, self.text_w), True, WHITE)
        self.artist.set_alpha(165)
        self.artist_y = self.title_y + self.title.get_height() + int(S * 0.004)

    def _build_lyrics_layout(self, track, img) -> None:
        S = self.size
        self._layout = "lyrics"
        M = int(S * 0.065)
        cs, r = int(S * 0.36), int(S * 0.022)
        self.cover = art.rounded(img, cs, r)
        self.cover_pos = (M, M)
        spread = int(S * 0.035)
        self.shadow = art.drop_shadow(cs, r, spread, 170)
        self.shadow_pos = (M - spread, M - spread + int(S * 0.012))

        # titre / artiste / album à droite de la pochette, centrés verticalement
        x0 = M + cs + int(S * 0.045)
        tw = S - x0 - M
        tfont = fonts.get("bold", int(S * 0.048))
        afont = fonts.get("medium", int(S * 0.033))
        bfont = fonts.get("medium", int(S * 0.028))
        title = text.render_block(tfont, text.wrap(tfont, track.title, tw, 3), WHITE,
                                  line_gap=-0.08)
        artist = afont.render(text.ellipsize(afont, track.artist, tw), True, WHITE)
        artist.set_alpha(175)
        parts = [(title, 0), (artist, int(S * 0.012))]
        if track.album:
            album = bfont.render(text.ellipsize(bfont, track.album, tw), True, WHITE)
            album.set_alpha(110)
            parts.append((album, int(S * 0.004)))
        total = sum(s.get_height() + gap for s, gap in parts)
        y = M + (cs - total) // 2
        self.side = []
        for s, gap in parts:
            y += gap
            self.side.append((s, (x0, y)))
            y += s.get_height()

        # zone des paroles
        self.ly0 = M + cs + int(S * 0.055)
        self.ly1 = self.h - int(S * 0.02)
        lw = S - 2 * M
        self.lx = M
        act_font = fonts.get("bold", int(S * 0.054))
        in_font = fonts.get("bold", int(S * 0.038))
        self.l_act, self.l_in, self.h_act, self.h_in = [], [], [], []
        for _, line in self.lyrics.lines:
            # mêmes retours à la ligne pour les deux tailles : la ligne peut
            # ainsi grandir progressivement quand elle devient la ligne en cours
            wrapped = text.wrap(act_font, line or EMPTY_LINE, lw)
            a = text.render_block(act_font, wrapped, WHITE, line_gap=-0.1)
            b = text.render_block(in_font, wrapped, WHITE, line_gap=-0.1)
            self.l_act.append(a)
            self.l_in.append(b)
            self.h_act.append(a.get_height())
            self.h_in.append(b.get_height())
        self.gap = int(S * 0.016)
        n = len(self.l_act)
        self.act = [0.0] * n
        self.scroll = None
        self.idx = -1
        # fondus haut et bas de la zone des paroles (copies du fond)
        fh = int(S * 0.06)
        self.fade_top = _fade_strip(self.bg, self.ly0, fh, top=True)
        self.fade_bot = _fade_strip(self.bg, self.ly1 - fh, fh, top=False)
        self.fh = fh

    # -- animation -----------------------------------------------------------
    def update(self, now, dt: float) -> bool:
        if self.snap is None or self._layout is None:
            return False
        dirty, self._dirty = self._dirty, False
        dt = min(dt, 0.1)
        # flou de pause : apparaît et disparaît en douceur
        target = 1.0 if self._paused else 0.0
        if self._blur != target:
            step = dt / PAUSE_BLUR_S
            self._blur = min(target, self._blur + step) if target > self._blur \
                else max(target, self._blur - step)
            dirty = True
        if self._layout == "cover" and self.marquee and not self._paused:
            self._mt += dt   # le titre s'arrête de défiler en pause
            dirty = True
        if self._layout == "lyrics":
            pos = self.snap.state.position_at() + LEAD_MS
            idx = self.lyrics.index_at(pos)
            self.idx = idx
            k = 1 - math.exp(-dt * 9)
            moving = False
            for i, a in enumerate(self.act):
                t = 1.0 if i == idx else 0.0
                if abs(t - a) > 0.004:
                    self.act[i] = a + (t - a) * k
                    moving = True
                elif a != t:
                    self.act[i] = t
                    moving = True
            ys = self._offsets()
            target = ys[max(idx, 0)]
            if self.scroll is None:
                self.scroll = target
                moving = True
            elif abs(target - self.scroll) > 0.3:
                self.scroll += (target - self.scroll) * (1 - math.exp(-dt * 7))
                moving = True
            dirty = dirty or moving
        return dirty

    def _offsets(self) -> list[float]:
        ys, y = [], 0.0
        for a, ha, hi in zip(self.act, self.h_act, self.h_in):
            ys.append(y)
            y += hi + (ha - hi) * a + self.gap
        return ys

    # -- dessin --------------------------------------------------------------
    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.bg, (0, 0))
        surf.blit(self.shadow, self.shadow_pos)
        surf.blit(self.cover, self.cover_pos)
        if self._layout == "cover":
            self._draw_cover_texts(surf)
        else:
            for s, p in self.side:
                surf.blit(s, p)
            self._draw_lyrics(surf)
        if self._blur > 0:
            self._apply_pause_blur(surf)

    def _apply_pause_blur(self, surf: pygame.Surface) -> None:
        """Pause : tout l'écran musique se floute (et s'assombrit un peu)."""
        W, H = self.w, self.h
        sw, sh = max(1, W // PAUSE_BLUR_DIV), max(1, H // PAUSE_BLUR_DIV)
        small = pygame.transform.smoothscale(surf, (sw, sh))
        while sw * 2 < W and sh * 2 < H:
            sw, sh = sw * 2, sh * 2
            small = pygame.transform.smoothscale(small, (sw, sh))
        blurred = pygame.transform.smoothscale(small, (W, H))
        blurred.fill((215, 215, 215), special_flags=pygame.BLEND_MULT)
        ease = self._blur * self._blur * (3 - 2 * self._blur)
        blurred.set_alpha(int(255 * ease))
        surf.blit(blurred, (0, 0))

    def _draw_cover_texts(self, surf) -> None:
        S = self.size
        if self.marquee:
            tw = self.title.get_width()
            speed = MARQUEE_SPEED * S
            cycle = MARQUEE_PAUSE_S + (tw + self._mgap) / speed
            t = self._mt % cycle
            off = 0 if t < MARQUEE_PAUSE_S else (t - MARQUEE_PAUSE_S) * speed
            buf = self._mbuf
            buf.fill((0, 0, 0, 0))
            buf.blit(self.title, (-off, 0))
            buf.blit(self.title, (-off + tw + self._mgap, 0))
            if off > 0:
                buf.blit(self._mmask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            else:
                buf.blit(self._mmask_right(), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(buf, (self.text_x, self.title_y))
        else:
            surf.blit(self.title, ((S - self.title.get_width()) // 2, self.title_y))
        surf.blit(self.artist, ((S - self.artist.get_width()) // 2, self.artist_y))

    def _mmask_right(self):
        if not hasattr(self, "_mmask_r"):
            self._mmask_r = _edge_mask(self.text_w, self.title.get_height(),
                                       int(self.size * 0.05), left=False)
        return self._mmask_r

    def _draw_lyrics(self, surf) -> None:
        S = self.size
        clip = pygame.Rect(0, self.ly0, S, self.ly1 - self.ly0)
        surf.set_clip(clip)
        anchor = self.ly0 + int((self.ly1 - self.ly0) * 0.16)
        ys = self._offsets()
        idx = self.idx
        for i, y in enumerate(ys):
            yy = int(anchor + y - self.scroll)
            if yy > self.ly1:
                break
            if yy + self.h_act[i] < self.ly0:
                continue
            a = self.act[i]
            if i < idx:
                base = 70
            elif idx < 0:
                base = 150 - 18 * i
            else:
                base = 140 - 18 * (i - idx - 1)
            base = max(45, base)
            if a <= 0.01:
                s = self.l_in[i]
                s.set_alpha(base)
            elif a >= 0.99:
                s = self.l_act[i]
                s.set_alpha(255)
            else:   # transition : la ligne grandit (ou rétrécit) et s'éclaire
                big = self.l_act[i]
                k = (self.h_in[i] + (self.h_act[i] - self.h_in[i]) * a) / self.h_act[i]
                s = pygame.transform.smoothscale(
                    big, (max(1, int(big.get_width() * k)), max(1, int(big.get_height() * k))))
                s.set_alpha(int(base + (255 - base) * a))
            surf.blit(s, (self.lx, yy))
        surf.set_clip(None)
        surf.blit(self.fade_top, (0, self.ly0))
        surf.blit(self.fade_bot, (0, self.ly1 - self.fh))


def _edge_mask(w: int, h: int, fade: int, left: bool = True) -> pygame.Surface:
    """Masque blanc dont l'opacité s'annule sur les bords (défilement du titre)."""
    m = pygame.Surface((w, h), pygame.SRCALPHA)
    m.fill((255, 255, 255, 255))
    for i in range(fade):
        a = int(255 * i / fade)
        if left:
            pygame.draw.line(m, (255, 255, 255, a), (i, 0), (i, h))
        pygame.draw.line(m, (255, 255, 255, a), (w - 1 - i, 0), (w - 1 - i, h))
    return m


def _fade_strip(bg: pygame.Surface, y: int, h: int, top: bool) -> pygame.Surface:
    """Bande du fond dont l'opacité décroît : les paroles s'y estompent."""
    strip = pygame.Surface((bg.get_width(), h), pygame.SRCALPHA)
    strip.blit(bg, (0, 0), pygame.Rect(0, y, bg.get_width(), h))
    alpha = pygame.surfarray.pixels_alpha(strip)
    for j in range(h):
        t = j / max(1, h - 1)
        alpha[:, j] = int(255 * ((1 - t) if top else t) ** 1.3)
    del alpha
    return strip
