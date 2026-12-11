"""Intégration : l'application complète, sans écran, avec le faux lecteur."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import time

from enceinte.display.app import DisplayApp, parse_args


def run(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.step(1 / 30)
        time.sleep(1 / 60)


def test_auto_mode_switches_between_music_and_clock(tmp_path):
    app = DisplayApp(parse_args(["--dev", "--config", str(tmp_path / "c.json"),
                                 "--socket", str(tmp_path / "s.sock")]))
    try:
        app.cfg.update(mode="auto", auto_delay_s=0)
        run(app, 0.3)
        assert app.current == "music"
        app.player.toggle()            # pause
        run(app, 0.3)
        assert app.current == "clock"
        app.set_mode("music")
        run(app, 0.2)
        assert app.current == "music"  # morceau en pause affiché
        app.player.stop()
        run(app, 0.2)
        assert app.current == "idle"
        app.set_mode("clock")
        run(app, 0.2)
        assert app.current == "clock"
    finally:
        app.close()


def test_mode_is_persisted(tmp_path):
    cfg = tmp_path / "c.json"
    sock = str(tmp_path / "s.sock")
    app = DisplayApp(parse_args(["--dev", "--config", str(cfg), "--socket", sock]))
    app.set_mode("music")
    app.close()
    app2 = DisplayApp(parse_args(["--dev", "--config", str(cfg), "--socket", sock]))
    assert app2.cfg["mode"] == "music"
    app2.close()


def test_touch_counts_once(tmp_path):
    import pygame
    app = DisplayApp(parse_args(["--dev", "--config", str(tmp_path / "c.json"),
                                 "--socket", str(tmp_path / "s.sock")]))
    try:
        app.cfg.update(mode="clock")
        # un toucher : FINGERDOWN + clic simulé (touch=True)
        pygame.event.post(pygame.event.Event(pygame.FINGERDOWN, x=0.5, y=0.5, touch_id=1, finger_id=0))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(500, 300), button=1, touch=True))
        app.handle_events()
        assert app.cfg["mode"] == "music"
        # un second appui trop rapproché est ignoré
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(500, 300), button=1, touch=False))
        app.handle_events()
        assert app.cfg["mode"] == "music"
        app._last_tap -= 1
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(500, 300), button=1, touch=False))
        app.handle_events()
        assert app.cfg["mode"] == "auto"
    finally:
        app.close()


def test_portrait_canvas_rotated_for_landscape_screen(tmp_path):
    import pygame
    app = DisplayApp(parse_args(["--dev", "--config", str(tmp_path / "c.json"),
                                 "--socket", str(tmp_path / "s.sock")]))
    try:
        assert (app.w, app.h) == (600, 1024)          # écran en hauteur
        # vrai écran 1024 × 600 posé en hauteur (tourné de 90° dans le sens horaire)
        app.screen, app.rotation = pygame.Surface((1024, 600)), 90
        app.canvas.fill((0, 0, 0))
        app.canvas.fill((255, 0, 0), pygame.Rect(0, 0, 10, 10))   # coin haut gauche
        app.present()
        assert app.screen.get_at((2, 597))[:3] == (255, 0, 0)    # → coin bas gauche
        assert app.screen.get_at((1020, 2))[:3] == (0, 0, 0)
    finally:
        app.close()
