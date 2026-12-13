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

Spotify (liaison du compte, depuis la télécommande ouverte sur le PC) :
  GET  /api/spotify          {"linked", "user", "client_id", "redirect_uri"}
  POST /api/spotify          {"client_id": "…"} identifiant de l'appli Spotify
  GET  /spotify/login        redirige vers l'autorisation Spotify
  GET  /spotify/callback     retour de Spotify (enregistre les jetons)
  POST /api/spotify/unlink   délier le compte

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
import secrets
import threading
import time
import urllib.parse
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, request, send_file, send_from_directory

from .. import control, videos
from ..config import SCREEN_H, SCREEN_W, Config, MODES, default_path
from ..media import spotify

STATIC = Path(__file__).resolve().parent / "static"
SETTABLE = {"mode", "lyrics", "brightness", "auto_delay_s", "tile_color", "bg_color",
            "video", "video_pos", "auto_idle", "video_clock", "clock_style", "clock_24h", "saved_colors"}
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

    # -- Spotify ---------------------------------------------------------------
    store = spotify.TokenStore(spotify.token_path(Path(config_path) if config_path
                                                  else default_path()))
    app.config["spotify_store"] = store
    pending: dict[str, tuple[str, str, float]] = {}   # state → (verifier, redirect, heure)
    pending_lock = threading.Lock()

    def request_port() -> int:
        host = request.host or ""
        if host.startswith("[") or host.count(":") != 1:
            return 80
        try:
            return int(host.rsplit(":", 1)[1])
        except ValueError:
            return 80

    def is_loopback() -> bool:
        return (request.host or "").split(":")[0] in ("localhost", "127.0.0.1", "[::1]")

    @app.get("/api/spotify")
    def spotify_state():
        data = store.load()
        return jsonify(linked=bool(data.get("refresh_token")), user=data.get("user"),
                       client_id=data.get("client_id"), local=is_loopback(),
                       redirect_uri=spotify.redirect_uri(request_port()))

    @app.post("/api/spotify")
    def spotify_client():
        body = request.get_json(silent=True) or {}
        cid = (body.get("client_id") or "").strip()
        if not spotify.valid_client_id(cid):
            return jsonify(error="Client ID invalide : 32 caractères (chiffres et lettres a à f)"), 400
        data = store.load()
        if data.get("client_id") != cid:   # autre appli : anciens jetons inutilisables
            store.unlink()
        store.update(client_id=cid)
        return spotify_state()

    @app.post("/api/spotify/unlink")
    def spotify_unlink():
        store.unlink()
        return spotify_state()

    @app.get("/spotify/login")
    def spotify_login():
        cid = store.load().get("client_id")
        if not cid:
            return redirect("/?spotify=" + urllib.parse.quote("Indiquez d'abord le Client ID"))
        verifier, challenge = spotify.make_pkce()
        state = secrets.token_urlsafe(16)
        redir = spotify.redirect_uri(request_port())
        with pending_lock:
            now = time.time()
            for k in [k for k, v in pending.items() if now - v[2] > 600]:
                del pending[k]
            pending[state] = (verifier, redir, now)
        return redirect(spotify.authorize_url(cid, redir, state, challenge))

    @app.get(spotify.CALLBACK_PATH)
    def spotify_callback():
        with pending_lock:
            entry = pending.pop(request.args.get("state", ""), None)
        if request.args.get("error"):
            msg = "Liaison annulée" if request.args["error"] == "access_denied" \
                else "Spotify a refusé : " + request.args["error"]
        elif entry is None or not request.args.get("code"):
            msg = "Liaison expirée, recommencez"
        else:
            try:
                data = store.exchange(request.args["code"], entry[0], entry[1])
                return redirect("/?spotify=ok&user=" + urllib.parse.quote(data.get("user") or ""))
            except (spotify.SpotifyError, OSError) as e:
                msg = f"Échec de la liaison : {e}"
        return redirect("/?spotify=" + urllib.parse.quote(msg))

    # -- version / mise à jour (simulation sur PC) -----------------------------
    @app.get("/api/version")
    def version():
        info = app.config.get("version_info") or {}
        cur, latest = info.get("current"), info.get("latest")
        return jsonify(current=cur[:7] if cur else None, latest=latest[:7] if latest else None,
                       available=bool(info.get("available")),
                       supported=bool(info.get("supported") and app.config.get("restart")),
                       progress=info.get("progress"), last=info.get("last"),
                       started=info.get("started"))

    @app.post("/api/update")
    def update_now():
        restart = app.config.get("restart")
        if not restart or not is_loopback():
            return jsonify(error="mise à jour possible seulement depuis le PC de la simulation"), 403
        restart()   # en tâche de fond ; progression dans GET /api/version
        return jsonify(ok=True), 202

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
