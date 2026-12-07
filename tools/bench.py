"""Mesures de performance, à lancer sur le Pi (sans arrêter l'écran) :

  cd /opt/enceinte && python3 /chemin/du/depot/tools/bench.py

Rendu hors écran (SDL « dummy ») : mesure le coût de calcul, pas l'envoi à
l'écran. Affiche les temps de construction, le temps moyen et le pire temps
par image de chaque scène, et la mémoire utilisée.
"""
from __future__ import annotations

import dataclasses
import os
import resource
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

SIZE = 600
FRAMES = 150


def ms(t0):
    return (time.perf_counter() - t0) * 1000


def frames(scene, surf, now_fn, n=FRAMES):
    times = []
    for i in range(n):
        t0 = time.perf_counter()
        scene.update(now_fn(i), 1 / 30)
        scene.draw(surf)
        times.append(ms(t0))
    times.sort()
    return statistics.mean(times), times[int(len(times) * 0.95)], times[-1]


def main():
    from enceinte.display.scenes.clock import ClockScene
    from enceinte.display.scenes.music import MusicScene
    from enceinte.media.fake_player import FakeLyrics, FakePlayer
    from enceinte.media.model import PAUSED
    from enceinte.media.service import MediaSnapshot

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1024, 600))
    surf = pygame.Surface((SIZE, SIZE))
    rows = []

    t0 = time.perf_counter()
    clock = ClockScene(SIZE)
    clock.update(datetime(2026, 12, 7, 10, 9), 0)
    rows.append(("Heure : construction du cadran", ms(t0)))
    t0 = time.perf_counter()
    clock.update(datetime(2026, 12, 7, 11, 0), 0)
    rows.append(("Heure : changement d'heure", ms(t0)))
    mean, p95, worst = frames(clock, surf, lambda i: datetime(2026, 12, 7, 11, i % 60))
    rows.append(("Heure : image (moy / 95 % / max)", f"{mean:.1f} / {p95:.1f} / {worst:.1f}"))

    player = FakePlayer(start_index=0, start_ms=30_000)
    st = player.snapshot()
    lyr = FakeLyrics().fetch(st.track)
    for lyrics in (True, False):
        snap = MediaSnapshot(st, player.cover_bytes(st.track), True, lyr, True, 1)
        scene = MusicScene(SIZE)
        t0 = time.perf_counter()
        scene.set_media(snap, lyrics_enabled=lyrics)
        label = "avec paroles" if lyrics else "sans paroles"
        rows.append((f"Musique {label} : construction", ms(t0)))
        mean, p95, worst = frames(scene, surf, lambda i: None)
        rows.append((f"Musique {label} : image (moy / 95 % / max)",
                     f"{mean:.1f} / {p95:.1f} / {worst:.1f}"))

    paused = dataclasses.replace(st, status=PAUSED)
    scene.set_media(MediaSnapshot(paused, snap.cover, True, lyr, True, 2), lyrics_enabled=True)
    mean, p95, worst = frames(scene, surf, lambda i: None, n=30)
    rows.append(("Pause (flou) : image (moy / 95 % / max)", f"{mean:.1f} / {p95:.1f} / {worst:.1f}"))

    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    rows.append(("Mémoire max (Mo)", f"{rss:.0f}"))

    budget = 1000 / 30
    print(f"Budget par image à 30 i/s : {budget:.1f} ms\n")
    for name, val in rows:
        v = f"{val:.0f} ms" if isinstance(val, float) else val
        print(f"{name:<44} {v}")
    pygame.quit()


if __name__ == "__main__":
    main()
