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
    app = DisplayApp(parse_args(["--dev", "--config", str(tmp_path / "c.json")]))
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
        app.media.close()


def test_mode_is_persisted(tmp_path):
    cfg = tmp_path / "c.json"
    app = DisplayApp(parse_args(["--dev", "--config", str(cfg)]))
    app.set_mode("music")
    app.media.close()
    app2 = DisplayApp(parse_args(["--dev", "--config", str(cfg)]))
    assert app2.cfg["mode"] == "music"
    app2.media.close()
