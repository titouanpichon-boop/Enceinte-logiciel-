"""Télécommande : API REST de bout en bout (serveur web ↔ socket ↔ écran)."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import threading
import time

import pytest

from enceinte import control
from enceinte.display.app import DisplayApp, parse_args
from enceinte.remote.server import create_app


@pytest.fixture()
def running(tmp_path):
    sock = tmp_path / "ctl.sock"
    cfg = tmp_path / "c.json"
    app = DisplayApp(parse_args(["--dev", "--config", str(cfg), "--socket", str(sock)]))
    stop = threading.Event()

    def loop():   # boucle d'affichage simulée (30 i/s)
        while not stop.is_set():
            app.step(1 / 30)
            time.sleep(1 / 30)

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    time.sleep(0.2)
    web = create_app(str(sock), str(cfg)).test_client()
    yield app, web, cfg
    stop.set()
    t.join(2)
    app.close()


def test_state(running):
    app, web, _ = running
    r = web.get("/api/state")
    assert r.status_code == 200
    s = r.get_json()
    assert s["display"] is True and s["mode"] == "auto" and s["scene"] == "music"
    assert s["player"]["title"] == "Lumière d'hiver" and s["player"]["has_lyrics"]


def test_set_mode_reacts_quickly(running):
    app, web, _ = running
    t0 = time.monotonic()
    r = web.post("/api/mode", json={"mode": "clock"})
    assert r.status_code == 200
    assert time.monotonic() - t0 < 1.0              # l'écran réagit en moins d'une seconde
    assert r.get_json()["mode"] == "clock"
    assert r.get_json()["scene"] == "clock"
    assert web.get("/api/mode").get_json() == {"mode": "clock"}


def test_settings_validation(running):
    app, web, _ = running
    assert web.post("/api/mode", json={"mode": "disco"}).status_code == 400
    assert web.post("/api/mode", json={}).status_code == 400
    assert web.post("/api/settings", json={"square": {"size": 10}}).status_code == 400
    assert web.post("/api/settings", data="pas du json").status_code == 400
    r = web.post("/api/settings", json={"brightness": 500, "lyrics": False,
                                        "tile_color": "#e2b85a", "bg_color": "#14213D"})
    s = r.get_json()
    assert s["brightness"] == 100 and s["lyrics"] is False and s["tile_color"] == "#E2B85A"
    assert app.scenes["clock"].bg_color == "#14213D"   # l'écran de l'heure suit


def test_settings_are_saved_after_delay(running):
    app, web, cfg = running
    web.post("/api/settings", json={"brightness": 42})
    time.sleep(2.0)
    import json
    assert json.loads(cfg.read_text())["brightness"] == 42


def test_cover(running):
    app, web, _ = running
    r = web.get("/api/cover")
    assert r.status_code == 200 and r.mimetype == "image/png"


def test_pwa_files(running):
    _, web, _ = running
    assert b"apple-mobile-web-app-capable" in web.get("/").data
    m = web.get("/manifest.webmanifest")
    assert m.mimetype == "application/manifest+json"
    assert m.get_json()["display"] == "standalone"
    for f in ("/app.js", "/style.css", "/sw.js", "/icons/icon-192.png",
              "/icons/icon-512.png", "/icons/apple-touch-icon.png", "/icons/icon-maskable-512.png"):
        assert web.get(f).status_code == 200, f
    assert web.get("/../config.py").status_code == 404


def test_no_external_resources():
    from enceinte.remote.server import STATIC
    import re
    for f in ("index.html", "app.js", "style.css", "sw.js", "manifest.webmanifest"):
        txt = (STATIC / f).read_text("utf-8")
        # un lien cliquable (<a href>) ou un texte n'est pas une ressource chargée
        txt = re.sub(r'<a href="https://[^"]+"', "<a", txt)
        loaded = re.search(r"""(src|href)\s*=\s*["']https?://|url\(\s*["']?https?://"""
                           r"""|(fetch|open|importScripts)\(\s*["'`]https?://""", txt)
        assert not loaded, f


def test_display_offline_writes_config(tmp_path):
    cfg = tmp_path / "c.json"
    web = create_app(str(tmp_path / "absent.sock"), str(cfg)).test_client()
    r = web.get("/api/state")
    assert r.status_code == 503 and r.get_json()["display"] is False
    r = web.post("/api/mode", json={"mode": "music"})
    assert r.status_code == 202
    from enceinte.config import Config
    assert Config(cfg)["mode"] == "music"


def test_control_rejects_bad_requests(running):
    app, _, _ = running
    sock = app.control.path
    with pytest.raises(ValueError):
        control.request({"cmd": "inconnue"}, sock)
    with pytest.raises(ValueError):
        control.request({"cmd": "set", "changes": "x"}, sock)
    with pytest.raises(ValueError):
        control.request({"cmd": "set", "changes": {"timezone": "UTC"}}, sock)


def test_hidden_attribute_always_hides():
    """Un élément « hidden » en display: flex restait visible (carte de mise à jour)."""
    from enceinte.remote.server import STATIC
    import re
    css = (STATIC / "style.css").read_text("utf-8")
    assert re.search(r"\[hidden\]\s*\{\s*display:\s*none\s*!important", css)
