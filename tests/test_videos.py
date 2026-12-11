"""Vidéos : conversion, bibliothèque, API de la télécommande, lecture à l'écran."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import subprocess
import threading
import time

import pytest

from enceinte import modes, videos
from enceinte.config import Config
from enceinte.media.model import PAUSED, PLAYING, STOPPED, PlayerState, Track

needs_ffmpeg = pytest.mark.skipif(not videos.ffmpeg_available(), reason="ffmpeg absent")


def make_video(path, w=96, h=208, bars=0, seconds=1.0, rate=30):
    """Petite vidéo portrait de test, avec des bandes noires en haut et en bas."""
    vf = f"pad={w}:{h + 2 * bars}:0:{bars}:black" if bars else "null"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=size={w}x{h}:rate={rate}:duration={seconds}",
                    "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


# -- calculs ------------------------------------------------------------------
def test_crop_box_portrait_and_landscape():
    assert videos.crop_box(600, 1296, 600, 50) == (600, 0, 348, 600)
    assert videos.crop_box(600, 1296, 600, 0) == (600, 0, 0, 600)
    assert videos.crop_box(600, 1296, 600, 100) == (600, 0, 696, 600)
    assert videos.crop_box(1066, 600, 600, 50) == (600, 233, 0, 600)
    assert videos.crop_box(300, 400, 600, 50) == (300, 0, 50, 300)   # plus petite que le carré
    # zone utile sans bandes noires : le carré reste dedans
    assert videos.crop_box(600, 1296, 600, 100, [600, 1140, 0, 78]) == (600, 0, 618, 600)
    assert videos.crop_box(600, 1296, 600, 0, [600, 1140, 0, 78]) == (600, 0, 78, 600)
    assert videos.crop_box(600, 1296, 600, 50, [9999, 1, 0, 0]) == (600, 0, 348, 600)  # ignorée
    # écran en hauteur 600 × 1024
    assert videos.crop_rect(600, 1296, 600, 1024, 50) == (600, 1024, 0, 136)
    assert videos.crop_rect(600, 1296, 600, 1024, 100, [600, 1140, 0, 78]) == (600, 1024, 0, 194)
    assert videos.crop_rect(1332, 750, 600, 1024, 0) == (438, 750, 0, 0)
    assert videos.target_size(1776, 3840, 600, 1024) == (600, 1296)   # vidéo d'iPhone
    assert videos.target_size(1920, 1080, 600, 1024) == (1332, 750)   # paysage : 1 Mpx max
    assert videos.target_size(96, 208, 600, 1024) == (96, 208)        # jamais agrandie


def test_clean_name_and_ids():
    assert videos.clean_name("IMG_1234.MOV") == "IMG_1234"
    assert videos.clean_name("../../etc/passwd") == "passwd"
    assert videos.clean_name("") == "Vidéo"
    assert videos.valid_id("0123456789ab") and not videos.valid_id("../x")


def test_config_video_settings(tmp_path):
    cfg = Config(tmp_path / "c.json")
    assert cfg["video"] is None and cfg["video_pos"] == 50 and cfg["auto_idle"] == "clock"
    d = cfg.update(video="0123456789ab", video_pos=140, auto_idle="video", mode="video")
    assert (d["video"], d["video_pos"], d["auto_idle"], d["mode"]) == ("0123456789ab", 100, "video", "video")
    d = cfg.update(video="../../x", video_pos="abc", auto_idle="disco")
    assert (d["video"], d["video_pos"], d["auto_idle"]) == (None, 50, "clock")


# -- modes --------------------------------------------------------------------
T = Track("Titre", "Artiste")
PLAY, PAUSE, NONE = PlayerState(PLAYING, T), PlayerState(PAUSED, T), PlayerState(STOPPED, None)


def test_next_mode_includes_video_only_when_ready():
    assert modes.next_mode("auto") == "clock"
    assert modes.next_mode("auto", video=True) == "video"
    assert modes.next_mode("video", video=True) == "clock"
    assert modes.next_mode("video") == "clock"


def test_video_mode_and_auto_idle():
    c = modes.ModeController(0)
    assert c.scene("video", PLAY, 0, video=True) == "video"
    assert c.scene("video", PLAY, 0, video=False) == "clock"     # pas de vidéo prête
    assert c.scene("auto", NONE, 1, idle="video", video=True) == "video"
    assert c.scene("auto", PLAY, 2, idle="video", video=True) == "music"
    assert c.scene("auto", PAUSE, 3, idle="video", video=True) == "video"
    assert c.scene("auto", NONE, 4, idle="video", video=False) == "clock"


# -- bibliothèque -------------------------------------------------------------
@needs_ffmpeg
def test_library_converts_and_detects_bars(tmp_path):
    src = make_video(tmp_path / "in.mp4", bars=24, rate=60)
    lib = videos.Library(tmp_path / "lib", size=600)
    ready = []
    lib.on_ready = ready.append
    with open(src, "rb") as f:
        meta = lib.add(f, "Mon film.MOV")
    lib.wait()
    m = lib.get(meta["id"])
    assert m["status"] == "ready" and m["name"] == "Mon film" and m["progress"] == 100
    assert m["fps"] == 30                                    # 60 i/s ramené à 30
    assert (m["width"], m["height"]) == (96, 256)            # jamais agrandie
    assert m["content"] == [96, 208, 0, 24]                  # bandes noires trouvées
    assert lib.video_path(meta["id"]) and lib.thumb_path(meta["id"])
    assert not (tmp_path / "lib" / f"{meta['id']}.src").exists()   # original supprimé
    assert ready == [meta["id"]]
    assert lib.delete(meta["id"]) and lib.list() == []
    assert not list((tmp_path / "lib").glob(meta["id"] + "*"))


@needs_ffmpeg
def test_library_rejects_non_video(tmp_path):
    lib = videos.Library(tmp_path, size=600)
    import io
    meta = lib.add(io.BytesIO(b"ceci n'est pas une video" * 100), "faux.mov")
    lib.wait()
    m = lib.get(meta["id"])
    assert m["status"] == "error" and m["error"]
    assert lib.video_path(meta["id"]) is None


@needs_ffmpeg
def test_library_resumes_interrupted_conversion(tmp_path):
    lib = videos.Library(tmp_path, size=600)
    make_video(tmp_path / "x.mp4").rename(tmp_path / "abcdef012345.src")
    lib._write_meta({"id": "abcdef012345", "name": "x", "status": "converting", "progress": 40})
    lib._write_meta({"id": "abcdef0123ff", "name": "y", "status": "queued"})   # fichier perdu
    lib.resume()
    lib.wait()
    assert lib.get("abcdef012345")["status"] == "ready"
    assert lib.get("abcdef0123ff")["status"] == "error"


# -- télécommande + écran ------------------------------------------------------
@pytest.fixture()
def running(tmp_path):
    from enceinte.display.app import DisplayApp, parse_args
    from enceinte.remote.server import create_app

    sock, cfg, lib = tmp_path / "ctl.sock", tmp_path / "c.json", tmp_path / "videos"
    app = DisplayApp(parse_args(["--dev", "--config", str(cfg), "--socket", str(sock),
                                 "--videos", str(lib), "--player", "none"]))
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            app.step(1 / 30)
            time.sleep(1 / 30)

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    time.sleep(0.2)
    flask_app = create_app(str(sock), str(cfg), str(lib))
    yield app, flask_app.test_client(), flask_app.config["library"], tmp_path
    stop.set()
    t.join(2)
    app.close()


@needs_ffmpeg
def test_upload_select_play_delete(running):
    app, web, lib, tmp = running
    data = make_video(tmp / "clip.mp4", bars=24).read_bytes()
    r = web.post("/api/videos?name=Champignons.mov", data=data,
                 content_type="application/octet-stream")
    assert r.status_code == 201
    vid = r.get_json()["id"]
    assert r.get_json()["status"] == "queued"
    lib.wait()
    time.sleep(0.2)
    listing = web.get("/api/videos").get_json()
    assert listing["ffmpeg"] is True
    v = listing["videos"][0]
    assert v["name"] == "Champignons" and v["status"] == "ready" and v["thumb"]
    assert web.get(v["thumb"]).mimetype == "image/jpeg"
    # première vidéo prête : choisie automatiquement
    assert web.get("/api/state").get_json()["video"] == vid

    r = web.post("/api/settings", json={"mode": "video", "video_pos": 100})
    assert r.status_code == 200 and r.get_json()["scene"] == "video"
    seq0 = app.video_scene._seq
    time.sleep(0.6)
    assert app.current == "video" and app.video_scene._seq > seq0   # des images arrivent
    # le carré n'affiche pas les bandes noires, même cadré tout en bas
    assert app.canvas.get_size() == (600, 1024)               # écran en hauteur
    px = app.canvas.get_at((app.w // 2, app.h - 3))
    assert max(px[:3]) > 30

    assert web.post("/api/settings", json={"video": "ffffffffffff"}).status_code == 400
    assert web.patch(f"/api/videos/{vid}", json={"name": "Forêt"}).get_json()["name"] == "Forêt"
    assert web.delete(f"/api/videos/{vid}").status_code == 204
    assert web.delete(f"/api/videos/{vid}").status_code == 404
    time.sleep(2.5)                     # l'écran s'en aperçoit (vérification toutes les 2 s)
    assert app.current == "clock"


def test_upload_without_ffmpeg(running, monkeypatch):
    _, web, _, _ = running
    monkeypatch.setattr(videos, "ffmpeg_available", lambda: False)
    r = web.post("/api/videos?name=a.mov", data=b"x", content_type="application/octet-stream")
    assert r.status_code == 503


def test_clock_label_on_video(tmp_path):
    import pygame
    from datetime import datetime

    from enceinte.display.scenes.video import VideoScene

    pygame.display.init()
    pygame.font.init()
    scene = VideoScene(300, videos.Library(tmp_path, size=300))
    scene._stream = None
    assert scene.update(datetime(2026, 12, 8, 15, 42), 0)       # première heure
    assert scene._label == "3:42 p.m."
    scene._drawn_message = True
    assert not scene.update(datetime(2026, 12, 8, 15, 42, 30), 0)  # même minute
    assert scene.update(datetime(2026, 12, 8, 15, 43), 0)          # minute suivante
    scene._message = None
    surf = pygame.Surface((300, 300))
    scene.draw(surf)
    # du texte clair en bas, sur une image noire
    bottom = pygame.surfarray.array3d(surf)[:, 260:290]
    assert bottom.max() > 200
    scene.set_clock(False)
    scene.draw(surf)
    assert pygame.surfarray.array3d(surf)[:, 260:290].max() < 10


def test_config_video_clock(tmp_path):
    cfg = Config(tmp_path / "c.json")
    assert cfg["video_clock"] is True
    assert cfg.update(video_clock=0)["video_clock"] is False
