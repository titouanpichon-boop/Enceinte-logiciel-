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
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

SIZE, HEIGHT = 600, 1024   # écran en hauteur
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


def bench_video(surf, seconds: float = 6.0):
    """Lecture vidéo : une vidéo de l'enceinte si possible, sinon une mire."""
    import shutil
    import tempfile

    from enceinte import videos
    from enceinte.display.scenes.video import VideoScene

    if not videos.ffmpeg_available():
        return [("Vidéo", "ffmpeg absent")]
    lib = videos.Library(size=SIZE, height=HEIGHT)
    ready = [m for m in lib.list() if m.get("status") == videos.READY]
    tmp = None
    if not ready:   # mire 600 × 1296, 30 i/s, comme une vidéo convertie de téléphone
        tmp = Path(tempfile.mkdtemp())
        lib = videos.Library(tmp, size=SIZE, height=HEIGHT)
        src = tmp / "mire.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=600x1296:rate=30:duration=5", "-c:v", "libx264",
                        "-preset", "veryfast", "-pix_fmt", "yuv420p", str(src)], check=True)
        with open(src, "rb") as f:
            meta = lib.add(f, "mire")
        lib.wait(300)
        ready = [lib.get(meta["id"])]
    name = ready[0]["name"]
    scene = VideoScene(SIZE, lib, height=HEIGHT)
    scene.configure(ready[0]["id"], 50)
    c0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    scene.enter()
    times, shown = [], 0
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.perf_counter()
        if scene.update(None, 1 / 30):
            scene.draw(surf)
            shown += 1
            times.append(ms(t0))
        time.sleep(1 / 60)
    scene.stop()
    c1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    cpu = (c1.ru_utime - c0.ru_utime) + (c1.ru_stime - c0.ru_stime)
    rows = [(f"Vidéo « {name[:20]} » : images/s affichées", f"{shown / seconds:.1f}"),
            ("Vidéo : ffmpeg, % d'un cœur", f"{cpu / seconds * 100:.0f} %")]
    if times:
        times.sort()
        rows.append(("Vidéo : image (moy / 95 % / max)",
                     f"{statistics.mean(times):.1f} / {times[int(len(times) * 0.95)]:.1f} / {times[-1]:.1f}"))
    return rows


def main():
    from enceinte.display.scenes.clock import ClockScene
    from enceinte.display.scenes.music import MusicScene
    from enceinte.media.fake_player import FakeLyrics, FakePlayer
    from enceinte.media.model import PAUSED
    from enceinte.media.service import MediaSnapshot

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((600, 1024))
    surf = pygame.Surface((SIZE, HEIGHT))
    rows = []

    t0 = time.perf_counter()
    clock = ClockScene(SIZE, height=HEIGHT)
    clock.update(datetime(2026, 12, 7, 10, 9), 0)
    rows.append(("Heure : construction du cadran", ms(t0)))
    t0 = time.perf_counter()
    clock.update(datetime(2026, 12, 7, 11, 0), 0)
    rows.append(("Heure : changement d'heure", ms(t0)))
    mean, p95, worst = frames(clock, surf, lambda i: datetime(2026, 12, 7, 11, i % 60))
    rows.append(("Heure : image (moy / 95 % / max)", f"{mean:.1f} / {p95:.1f} / {worst:.1f}"))

    from enceinte.display.scenes.tileclock import TileClockScene
    tc = TileClockScene(SIZE, height=HEIGHT)
    t0 = time.perf_counter()
    tc._build(tc._key())
    rows.append(("Heure 03:42 : construction des tuiles", ms(t0)))
    tc.enter()
    mean, p95, worst = frames(tc, surf, lambda i: datetime(2026, 12, 7, 15, 42, i % 60,
                                                         (i * 33_000) % 1_000_000))
    rows.append(("Heure 03:42 animée : image (moy / 95 % / max)",
                 f"{mean:.1f} / {p95:.1f} / {worst:.1f}"))

    player = FakePlayer(start_index=0, start_ms=30_000)
    st = player.snapshot()
    lyr = FakeLyrics().fetch(st.track)
    for lyrics in (True, False):
        snap = MediaSnapshot(st, player.cover_bytes(st.track), True, lyr, True, 1)
        scene = MusicScene(SIZE, HEIGHT)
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

    rows.extend(bench_video(surf))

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
