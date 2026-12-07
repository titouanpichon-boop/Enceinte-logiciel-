"""Application d'écran plein écran (pygame / SDL2).

Sur le Pi : SDL_VIDEODRIVER=kmsdrm (posé par le service systemd), pas de
serveur X, curseur masqué. Sur PC : `python3 -m enceinte.display --dev`
ouvre une fenêtre 1024 × 600.

Étape 1 : seule la scène Heure existe. Les scènes Musique, le mode Auto,
les fondus et la télécommande arrivent aux étapes suivantes.
"""
from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timedelta

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from .. import timeutil  # noqa: E402
from ..config import Config, square_rect  # noqa: E402
from .scenes.clock import ClockScene  # noqa: E402

FPS = 30


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Écran de l'enceinte")
    p.add_argument("--dev", action="store_true", help="fenêtre 1024×600 sur PC")
    p.add_argument("--size", default="1024x600", help="taille de la fenêtre en --dev")
    p.add_argument("--time", default=None, help="heure simulée HH:MM (dev)")
    p.add_argument("--speed", type=float, default=1.0, help="accélère le temps simulé (dev)")
    p.add_argument("--config", default=None, help="chemin du fichier de réglages")
    p.add_argument("--debug", action="store_true", help="affiche i/s et temps de rendu")
    return p.parse_args(argv)


class SimClock:
    """Horloge réelle, ou simulée (départ choisi, vitesse réglable) en dev."""

    def __init__(self, tz: str, start: str | None, speed: float):
        self.tz, self.speed = tz, speed
        self.t0 = time.monotonic()
        if start:
            h, m = (int(x) for x in start.split(":")[:2])
            base = timeutil.now(tz)
            self.start = base.replace(hour=h, minute=m, second=0, microsecond=0)
        elif speed != 1.0:
            self.start = timeutil.now(tz)
        else:
            self.start = None

    def now(self) -> datetime:
        if self.start is None:
            return timeutil.now(self.tz)
        return self.start + timedelta(seconds=(time.monotonic() - self.t0) * self.speed)


def open_screen(dev: bool, size: str) -> pygame.Surface:
    pygame.display.init()
    pygame.font.init()
    if dev:
        w, h = (int(v) for v in size.lower().split("x"))
        pygame.display.set_caption("Enceinte — simulation")
        return pygame.display.set_mode((w, h))
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.mouse.set_visible(False)
    return screen


def main(argv=None) -> None:
    args = parse_args(argv)
    cfg = Config(args.config)
    screen = open_screen(args.dev, args.size)
    sw, sh = screen.get_size()
    sx, sy, size, _ = square_rect(cfg.data, sw, sh)
    square = pygame.Surface((size, size))
    dim = pygame.Surface((size, size))
    dim.fill((0, 0, 0))

    clock_src = SimClock(cfg["timezone"], args.time, args.speed)
    scene = ClockScene(size, cfg["tile_color"], cfg["bg_color"])
    screen.fill((0, 0, 0))
    pygame.display.flip()

    tick = pygame.time.Clock()
    last = time.monotonic()
    running = True
    force = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_q):
                running = False
        now_m = time.monotonic()
        dt, last = now_m - last, now_m
        if scene.update(clock_src.now(), dt) or force:
            force = False
            t0 = time.perf_counter()
            scene.draw(square)
            b = cfg["brightness"]
            if b < 100:  # assombrissement logiciel
                dim.set_alpha(int(255 * (1 - b / 100)))
                square.blit(dim, (0, 0))
            screen.blit(square, (sx, sy))
            pygame.display.update(pygame.Rect(sx, sy, size, size))
            if args.debug:
                print(f"rendu {1000 * (time.perf_counter() - t0):.1f} ms, "
                      f"{tick.get_fps():.0f} i/s", flush=True)
        tick.tick(FPS)
    pygame.quit()


if __name__ == "__main__":
    main()
