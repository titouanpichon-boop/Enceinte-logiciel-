"""Capture de l'écran sans écran (SDL « dummy »), pour vérifier le rendu.

Exemples :
  python3 tools/capture.py clock --time 10:09 -o docs/captures/heure-10h09.png
  python3 tools/capture.py clock --time 21:05 --color "#E2B85A" --bg "#14213D"
  python3 tools/capture.py music --track 0 --pos 33 -o paroles.png   # avec paroles
  python3 tools/capture.py music --track 0 --pos 33 --no-lyrics      # sans paroles
  python3 tools/capture.py music --track 1                           # titre long, sans pochette
  python3 tools/capture.py idle
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402


def build_clock(args):
    from enceinte.display.scenes.clock import ClockScene

    if args.time:
        parts = [int(x) for x in args.time.split(":")] + [0]
        now = datetime(2026, 12, 7, parts[0], parts[1], parts[2])
    else:
        now = datetime.now()
    colors = {k: v for k, v in (("tile_color", args.color), ("bg_color", args.bg)) if v}
    if args.hour_only:   # ancien style : le chiffre de l'heure seul
        scene = ClockScene(args.w, height=args.h, **colors)
        scene.update(now, 0)
    else:                # « 03:42 » en tuiles animées
        from enceinte.display.scenes.tileclock import TileClockScene
        scene = TileClockScene(args.w, height=args.h, use_24h=args.h24, **colors)
        scene.settle(now)
    return scene, f"clock-{now:%H%M}"


def build_music(args):
    from enceinte.display.scenes.music import MusicScene
    from enceinte.media.fake_player import FakeLyrics, FakePlayer
    from enceinte.media.model import PAUSED, PLAYING
    from enceinte.media.service import MediaSnapshot

    player = FakePlayer(start_index=args.track, start_ms=int(args.pos * 1000),
                        status=PAUSED if args.paused else PLAYING)
    st = dataclasses.replace(player.snapshot(), rate=0.0)   # position figée
    lyr = FakeLyrics().fetch(st.track)
    snap = MediaSnapshot(st, player.cover_bytes(st.track), True, lyr, True, 1)
    scene = MusicScene(args.w, args.h)
    scene.set_media(snap, lyrics_enabled=not args.no_lyrics)
    for _ in range(90):              # laisse l'animation se poser (3 s à 30 i/s)
        scene.update(None, 1 / 30)
    return scene, f"music-{args.track}"


def build_idle(args):
    from enceinte.display.scenes.idle import IdleScene

    scene = IdleScene(args.w, args.h)
    scene.update(None, 0)
    return scene, "idle"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("scene", choices=["clock", "music", "idle"])
    p.add_argument("--time", default=None, help="HH:MM[:SS] (clock)")
    p.add_argument("--size", default="600x1024", help="largeur×hauteur de l'écran")
    p.add_argument("--color", default=None, help="couleur des tuiles #RRGGBB (clock)")
    p.add_argument("--hour-only", action="store_true", help="clock : chiffre de l'heure seul")
    p.add_argument("--24h", dest="h24", action="store_true", help="clock : format 24 h")
    p.add_argument("--bg", default=None, help="couleur du fond #RRGGBB (clock)")
    p.add_argument("--track", type=int, default=0, help="morceau du faux lecteur (music)")
    p.add_argument("--pos", type=float, default=30.0, help="position en secondes (music)")
    p.add_argument("--no-lyrics", action="store_true", help="désactive les paroles (music)")
    p.add_argument("--paused", action="store_true", help="morceau en pause (music)")
    p.add_argument("-o", "--out", default=None)
    args = p.parse_args()
    args.w, args.h = (int(v) for v in args.size.lower().split("x"))

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))

    t0 = time.perf_counter()
    scene, name = {"clock": build_clock, "music": build_music, "idle": build_idle}[args.scene](args)
    surf = pygame.Surface((args.w, args.h))
    scene.draw(surf)
    t1 = time.perf_counter()
    for _ in range(10):
        scene.draw(surf)
    t2 = time.perf_counter()
    out = args.out or f"docs/captures/{name}.png"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, out)
    print(f"{out}  préparation {1000 * (t1 - t0):.0f} ms, rendu d'une image {100 * (t2 - t1):.1f} ms")


if __name__ == "__main__":
    main()
