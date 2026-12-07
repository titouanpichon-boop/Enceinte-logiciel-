"""Capture du carré sans écran (SDL « dummy »), pour vérifier le rendu.

Exemples :
  python3 tools/capture.py clock --time 10:09 -o docs/captures/heure-10h09.png
  python3 tools/capture.py clock --time 21:05 --color "#E2B85A" --bg "#14213D"
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("scene", choices=["clock"])
    p.add_argument("--time", default=None, help="HH:MM[:SS]")
    p.add_argument("--size", type=int, default=600)
    p.add_argument("--color", default=None, help="couleur des tuiles #RRGGBB")
    p.add_argument("--bg", default=None, help="couleur du fond #RRGGBB")
    p.add_argument("-o", "--out", default=None)
    args = p.parse_args()

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))
    if args.time:
        parts = [int(x) for x in args.time.split(":")] + [0]
        now = datetime(2026, 12, 7, parts[0], parts[1], parts[2])
    else:
        now = datetime.now()

    from enceinte.display.scenes.clock import ClockScene

    t0 = time.perf_counter()
    colors = {k: v for k, v in (("tile_color", args.color), ("bg_color", args.bg)) if v}
    scene = ClockScene(args.size, **colors)
    t1 = time.perf_counter()
    scene.update(now, 0)
    surf = pygame.Surface((args.size, args.size))
    scene.draw(surf)
    t2 = time.perf_counter()
    t3 = time.perf_counter()
    for _ in range(10):
        scene.draw(surf)
    t4 = time.perf_counter()
    out = args.out or f"docs/captures/{args.scene}-{now:%H%M}.png"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, out)
    print(f"{out}  init {1000*(t1-t0):.0f} ms, 1er rendu (calcul de l'image) "
          f"{1000*(t2-t1):.0f} ms, rendu courant {100*(t4-t3):.1f} ms")


if __name__ == "__main__":
    main()
