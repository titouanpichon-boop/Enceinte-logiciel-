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
