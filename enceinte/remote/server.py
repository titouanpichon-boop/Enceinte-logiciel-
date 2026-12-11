"""Serveur de la télécommande (http://enceinte.local).

API :
  GET  /api/state            état complet (mode, réglages, morceau)
  GET  /api/mode             {"mode": "auto"}
  POST /api/mode             {"mode": "clock" | "music" | "auto"}
  POST /api/settings         {"lyrics", "brightness", "auto_delay_s", "tile_color", "bg_color", "mode"}
  GET  /api/cover            pochette en cours (image) ou 404
  GET  /api/videos           vidéos de l'enceinte (état de conversion, progression)
  POST /api/videos?name=…    envoi d'une vidéo (corps = le fichier brut)
  PATCH /api/videos/<id>     {"name": "…"} renommer
  DELETE /api/videos/<id>    supprimer
  GET  /api/videos/<id>/thumb  vignette JPEG

Réglages vidéo (POST /api/settings) : "video" (identifiant ou null),
"video_pos" (cadrage 0..100), "auto_idle" ("clock" ou "video"),
"video_clock" (heure en bas de la vidéo, true/false), et le mode
"video".

Si l'écran ne répond pas, les réglages sont écrits directement dans le
fichier de configuration (l'écran les lira à son redémarrage) et la réponse
indique "display": false.

Lancement : python3 -m enceinte.remote [--port 8080]
"""
from __future__ import annotations

import argparse
import base64
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

from .. import control, videos
from ..config import SCREEN_H, SCREEN_W, Config, MODES

STATIC = Path(__file__).resolve().parent / "static"
SETTABLE = {"mode", "lyrics", "brightness", "auto_delay_s", "tile_color", "bg_color",
            "video", "video_pos", "auto_idle", "video_clock"}
MAX_UPLOAD = 1 << 30   # 1 Go


def create_app(socket=None, config_path=None, videos_root=None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json.ensure_ascii = False  # type: ignore[attr-defined]
    library = videos.Library(videos_root, size=SCREEN_W, height=SCREEN_H)
    app.config["library"] = library

    def ask(message: dict) -> dict:
        return control.request(message, socket)

    def offline_state() -> dict:
        cfg = Config(config_path).data
        out = {k: cfg[k] for k in sorted(SETTABLE)}
        out.update(display=False, scene=None, player=None, time=None)
        return out

    def apply(changes: dict):
        if not isinstance(changes, dict) or not changes:
            return jsonify(error="corps JSON attendu"), 400
        unknown = set(changes) - SETTABLE
        if unknown:
            return jsonify(error=f"réglage inconnu : {', '.join(sorted(unknown))}"), 400
        if "mode" in changes and changes["mode"] not in MODES:
            return jsonify(error="mode attendu : clock, music, auto ou video"), 400
        if "video" in changes and changes["video"] is not None \
                and not library.video_path(changes["video"]):
            return jsonify(error="vidéo inconnue ou pas encore prête"), 400
        try:
            return jsonify(ask({"cmd": "set", "changes": changes})["state"])
        except control.DisplayUnavailable:
            Config(config_path).update(**changes)
            return jsonify(offline_state()), 202
        except ValueError as e:
            return jsonify(error=str(e)), 400

    # -- API -----------------------------------------------------------------
    @app.get("/api/state")
    def state():
        try:
            return jsonify(ask({"cmd": "state"})["state"])
        except control.DisplayUnavailable:
            return jsonify(offline_state()), 503

    @app.get("/api/mode")
    def get_mode():
        try:
            mode = ask({"cmd": "state"})["state"]["mode"]
        except control.DisplayUnavailable:
            mode = Config(config_path)["mode"]
        return jsonify(mode=mode)

    @app.post("/api/mode")
    def set_mode():
        body = request.get_json(silent=True) or {}
        if "mode" not in body:
            return jsonify(error="champ « mode » attendu"), 400
        return apply({"mode": body["mode"]})

    @app.post("/api/settings")
    def settings():
        return apply(request.get_json(silent=True))

    @app.get("/api/cover")
    def cover():
        try:
            reply = ask({"cmd": "cover"})
        except control.DisplayUnavailable:
            return Response(status=503)
        if not reply.get("data"):
            return Response(status=404)
        resp = Response(base64.b64decode(reply["data"]), mimetype=reply["mime"])
        resp.headers["Cache-Control"] = "max-age=86400"   # l'URL change avec la pochette
        return resp

    # -- vidéos --------------------------------------------------------------
    def select_if_none(vid: str) -> None:
        """Première vidéo prête : choisie automatiquement."""
        try:
            current = ask({"cmd": "state"})["state"].get("video")
        except control.DisplayUnavailable:
            current = Config(config_path)["video"]
        if not current or not library.video_path(current):
            apply_quiet({"video": vid})

    def apply_quiet(changes: dict) -> None:
        try:
            ask({"cmd": "set", "changes": changes})
        except control.DisplayUnavailable:
            Config(config_path).update(**changes)

    library.on_ready = select_if_none
    library.resume()

    def video_json(meta: dict) -> dict:
        out = {k: meta.get(k) for k in ("id", "name", "status", "progress", "error",
                                         "duration", "width", "height")}
        out["thumb"] = f"/api/videos/{meta['id']}/thumb" if library.thumb_path(meta["id"]) else None
        return out

    @app.get("/api/videos")
    def list_videos():
        return jsonify(videos=[video_json(m) for m in library.list()],
                       ffmpeg=videos.ffmpeg_available())

    @app.post("/api/videos")
    def upload_video():
        if not videos.ffmpeg_available():
            return jsonify(error="ffmpeg n'est pas installé sur l'enceinte"), 503
        length = request.content_length
        if length is not None and length > MAX_UPLOAD:
            return jsonify(error="vidéo trop lourde (1 Go au plus)"), 413
        name = request.args.get("name") or request.headers.get("X-Filename") or "Vidéo"
        try:
            meta = library.add(request.stream, name, length)
        except ValueError as e:
            return jsonify(error=str(e)), 400
        except OSError as e:
            return jsonify(error=str(e)), 507
        return jsonify(video_json(meta)), 201

    @app.patch("/api/videos/<vid>")
    def rename_video(vid):
        body = request.get_json(silent=True) or {}
        if not isinstance(body.get("name"), str):
            return jsonify(error="champ « name » attendu"), 400
        meta = library.rename(vid, body["name"])
        return (jsonify(video_json(meta)), 200) if meta else (jsonify(error="vidéo inconnue"), 404)

    @app.delete("/api/videos/<vid>")
    def delete_video(vid):
        if not library.delete(vid):
            return jsonify(error="vidéo inconnue"), 404
        return Response(status=204)

    @app.get("/api/videos/<vid>/thumb")
    def video_thumb(vid):
        p = library.thumb_path(vid)
        if not p:
            return Response(status=404)
        resp = send_file(p, mimetype="image/jpeg")
        resp.headers["Cache-Control"] = "max-age=86400"
        return resp

    # -- PWA (fichiers statiques, aucune ressource externe) -----------------
    @app.get("/")
    def index():
        resp = send_from_directory(STATIC, "index.html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.get("/<path:name>")
    def static_file(name):
        resp = send_from_directory(STATIC, name)
        if name in ("sw.js", "manifest.webmanifest", "app.js", "style.css"):
            resp.headers["Cache-Control"] = "no-cache"
        if name == "manifest.webmanifest":
            resp.mimetype = "application/manifest+json"
        return resp

    return app


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Télécommande de l'enceinte")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=80)
    p.add_argument("--socket", default=None, help="socket de commande de l'écran")
    p.add_argument("--config", default=None, help="fichier de réglages (secours)")
    p.add_argument("--videos", default=None, help="dossier des vidéos")
    args = p.parse_args(argv)
    app = create_app(args.socket, args.config, args.videos)
    try:
        from waitress import serve   # paquet python3-waitress sur le Pi
        serve(app, host=args.host, port=args.port, threads=4, ident="enceinte",
              max_request_body_size=MAX_UPLOAD)
    except ImportError:
        app.run(host=args.host, port=args.port, threaded=True)


if __name__ == "__main__":
    main()
