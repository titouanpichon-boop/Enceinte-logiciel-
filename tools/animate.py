"""GIF animé du défilement des paroles (faux lecteur), pour la documentation.

  python3 tools/animate.py --track 0 --start 28 --seconds 9 -o docs/captures/paroles.gif
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from PIL import Image  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--track", type=int, default=0)
    p.add_argument("--start", type=float, default=28.0)
    p.add_argument("--seconds", type=float, default=9.0)
    p.add_argument("--fps", type=int, default=15)
    p.add_argument("--size", default="360x614", help="largeur×hauteur du GIF")
    p.add_argument("-o", "--out", default="docs/captures/paroles.gif")
    args = p.parse_args()
    w, h = (int(v) for v in args.size.lower().split("x"))

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))
    from enceinte.display.scenes.music import MusicScene
    from enceinte.media.fake_player import FakeLyrics, FakePlayer
    from enceinte.media.service import MediaSnapshot

    player = FakePlayer(start_index=args.track, start_ms=int(args.start * 1000))
    st0 = dataclasses.replace(player.snapshot(), rate=0.0)
    cover = player.cover_bytes(st0.track)
    lyr = FakeLyrics().fetch(st0.track)
    scene = MusicScene(w, h)
    surf = pygame.Surface((w, h))
    frames = []
    dt = 1 / args.fps
    for i in range(int(args.seconds * args.fps)):
        st = dataclasses.replace(st0, position_ms=int((args.start + i * dt) * 1000))
        scene.set_media(MediaSnapshot(st, cover, True, lyr, True, 1))
        scene.update(None, dt)
        scene.draw(surf)
        raw = pygame.image.tostring(surf, "RGB")
        frames.append(Image.frombytes("RGB", surf.get_size(), raw).quantize(128))
    frames[0].save(args.out, save_all=True, append_images=frames[1:],
                   duration=int(1000 * dt), loop=0, optimize=True)
    print(args.out, len(frames), "images")


if __name__ == "__main__":
    main()
