"""Scène Heure : cadran coussin, mosaïque bombée de l'heure, aiguilles."""
from __future__ import annotations

import threading

import pygame

from ... import timeutil
from ..watch import face, hands
from .base import Scene


class ClockScene(Scene):
    def __init__(self, size: int):
        super().__init__(size)
        self.background = face.build_background(size)
        self.box = face.dial_box(size)
        self._dials: dict[str, pygame.Surface] = {}
        self._lock = threading.Lock()
        self._prefetching: str | None = None
        self._last_key = None
        self._now = None
        self._shadow = pygame.Surface((size, size), pygame.SRCALPHA)

    # -- cache des cadrans (un par heure affichée) --------------------------
    @staticmethod
    def _dial_key(hour24: int) -> str:
        return f"{timeutil.hour12(hour24)}|{timeutil.meridiem(hour24)}"

    def _build(self, key: str) -> pygame.Surface:
        text, mer = key.split("|")
        surf = face.build_dial(self.size, text, mer)
        with self._lock:
            self._dials[key] = surf
            # on garde au plus l'heure courante et la suivante
            while len(self._dials) > 2:
                self._dials.pop(next(iter(self._dials)))
        return surf

    def dial_for(self, hour24: int) -> pygame.Surface:
        key = self._dial_key(hour24)
        with self._lock:
            surf = self._dials.get(key)
        return surf if surf is not None else self._build(key)

    def _prefetch(self, hour24: int) -> None:
        key = self._dial_key(hour24)
        with self._lock:
            if key in self._dials or self._prefetching == key:
                return
            self._prefetching = key
        threading.Thread(target=self._build, args=(key,), daemon=True).start()

    # -- boucle --------------------------------------------------------------
    def update(self, now, dt: float) -> bool:
        self._now = now
        if now.minute >= 58:
            self._prefetch((now.hour + 1) % 24)
        # redessin quand l'aiguille des minutes a bougé d'environ 0,1° (1 s)
        key = (now.hour, now.minute, now.second)
        if key != self._last_key:
            self._last_key = key
            return True
        return False

    def draw(self, surf: pygame.Surface) -> None:
        now = self._now
        size = self.size
        surf.blit(self.background, (0, 0))
        surf.blit(self.dial_for(now.hour), self.box.topleft)

        h_ang, m_ang = timeutil.hand_angles(now.hour, now.minute, now.second)
        c = size / 2
        s = size / 600.0
        hour_len, hour_w = 128 * s, 34 * s
        min_len, min_w = 196 * s, 24 * s
        tail = 8 * s

        # ombre portée douce (deux passes décalées)
        sh = self._shadow
        sh.fill((0, 0, 0, 0))
        for off in ((5 * s, 7 * s),):
            hands.draw_hand_shadow(sh, c, c, h_ang, hour_len, hour_w, tail, off)
            hands.draw_hand_shadow(sh, c, c, m_ang, min_len, min_w, tail, off)
        small = pygame.transform.smoothscale(sh, (size // 6, size // 6))
        soft = pygame.transform.smoothscale(small, (size, size))
        soft.fill((255, 255, 255, 80), special_flags=pygame.BLEND_RGBA_MULT)
        surf.blit(soft, (0, 0))

        hands.draw_hand(surf, c, c, h_ang, hour_len, hour_w, tail)
        hands.draw_hand(surf, c, c, m_ang, min_len, min_w, tail)
        hands.draw_hub(surf, c, c, size)
