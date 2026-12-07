"""Serveur de la télécommande (http://enceinte.local).

API :
  GET  /api/state            état complet (mode, réglages, morceau)
  GET  /api/mode             {"mode": "auto"}
  POST /api/mode             {"mode": "clock" | "music" | "auto"}
  POST /api/settings         {"lyrics", "brightness", "auto_delay_s", "tile_color", "bg_color", "mode"}
  GET  /api/cover            pochette en cours (image) ou 404

Si l'écran ne répond pas, les réglages sont écrits directement dans le
fichier de configuration (l'écran les lira à son redémarrage) et la réponse
indique "display": false.

Lancement : python3 -m enceinte.remote [--port 8080]
"""
from __future__ import annotations

import argparse
import base64
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

from .. import control
from ..config import Config, MODES

STATIC = Path(__file__).resolve().parent / "static"
SETTABLE = {"mode", "lyrics", "brightness", "auto_delay_s", "tile_color", "bg_color"}


def create_app(socket=None, config_path=None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json.ensure_ascii = False  # type: ignore[attr-defined]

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
            return jsonify(error="mode attendu : clock, music ou auto"), 400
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
    args = p.parse_args(argv)
    app = create_app(args.socket, args.config)
    try:
        from waitress import serve   # paquet python3-waitress sur le Pi
        serve(app, host=args.host, port=args.port, threads=4, ident="enceinte")
    except ImportError:
        app.run(host=args.host, port=args.port, threaded=True)


if __name__ == "__main__":
    main()
