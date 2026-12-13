"""Simulation complète sur PC (Windows 11, macOS, Linux) : écran + télécommande.

  python tools/pc.py

Sous Windows, le plus simple est le script simulateur.ps1 (une commande à
coller, voir le README) : il installe tout et crée l'icône « Enceinte
(simulation) » sur le Bureau, qui lance ce fichier.

Ouvre la fenêtre de l'écran (600 × 1024, en hauteur, faux lecteur de musique), démarre la
télécommande sur http://localhost:8080 et l'ouvre dans le navigateur. Les
vidéos envoyées sont converties par ffmpeg s'il est installé. Fermer la
fenêtre de l'écran arrête tout.

Mise à jour automatique : à chaque lancement, la dernière version est
téléchargée si besoin (voir tools/miseajour.py). La télécommande propose
aussi « Mettre à jour maintenant » quand une version sort pendant que la
simulation tourne.

Options : --port 8080 · --lan (télécommande joignable depuis le téléphone,
même Wi-Fi) · --no-browser · --online (vraies pochettes et paroles) ·
--time 9:58 --speed 120 (heure simulée).
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

import miseajour  # noqa: E402  (même dossier ; bibliothèque standard seulement)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WINDOWS = os.name == "nt"


def data_dir() -> Path:
    """Réglages, vidéos et cache de la simulation. Sous Windows, hors du dossier
    du logiciel (%LOCALAPPDATA%\\Enceinte\\donnees) : une mise à jour ne les
    efface pas."""
    if WINDOWS and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "Enceinte" / "donnees"
    return ROOT / "data"


def setup_environment(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ENCEINTE_CONFIG", str(data / "config.json"))
    os.environ.setdefault("ENCEINTE_CACHE", str(data / "cache"))
    os.environ.setdefault("ENCEINTE_VIDEOS", str(data / "videos"))
    if WINDOWS:   # ffmpeg installé par winget, même si le PATH n'est pas encore à jour
        links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links"
        if links.is_dir() and str(links) not in os.environ.get("PATH", ""):
            os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + str(links)
    if sys.stdout is None or sys.stderr is None:   # lancé sans console (pythonw)
        log = open(data / "journal.txt", "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def relaunch(argv, extra) -> None:
    """Relance ce programme (nouveau code) dans un autre processus."""
    args, skip = [], False
    for a in (sys.argv[1:] if argv is None else argv):
        if skip:
            skip = False
        elif a in ("--apply", "--wait-pid"):
            skip = True        # et sa valeur
        elif a not in ("--wait", "--no-update") and not a.startswith(("--apply=", "--wait-pid=")):
            args.append(a)
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *args, *extra],
                     cwd=str(ROOT), creationflags=miseajour.NO_WINDOW)


RESULT_FILE = "derniere-mise-a-jour.json"


def write_result(data: Path, sha: str | None) -> None:
    """Résultat de l'installation, pour que la télécommande l'affiche."""
    import json
    try:
        (data / RESULT_FILE).write_text(json.dumps(
            {"ok": bool(sha), "error": None if sha else miseajour.last_error,
             "version": sha[:7] if sha else None, "time": time.time()}), "utf-8")
    except OSError:
        pass


def read_result(data: Path) -> dict | None:
    """Lit (et efface) le résultat de la dernière installation, s'il est récent."""
    import json
    p = data / RESULT_FILE
    try:
        res = json.loads(p.read_text("utf-8"))
        p.unlink()
    except (OSError, ValueError):
        return None
    return res if isinstance(res, dict) and time.time() - res.get("time", 0) < 600 else None


def already_running(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def show_error(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    if WINDOWS:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "Enceinte (simulation)", 0x10)
        except Exception:
            pass


def update_running_instance(port: int) -> bool:
    """La simulation tourne déjà (fenêtre ouverte, peut-être cachée) : si une
    nouvelle version existe, on lui demande de se mettre à jour elle-même
    (même chose que le bouton « Mettre à jour maintenant »)."""
    import json
    import urllib.request
    available, latest = miseajour.update_available(ROOT)
    if not available:
        return False
    base = f"http://127.0.0.1:{port}"
    try:
        req = urllib.request.Request(base + "/api/update", data=b"", method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            ok = resp.status == 202
        print("Mise à jour de la simulation ouverte…" if ok else "Mise à jour refusée")
        return ok
    except OSError:
        # ancienne version sans mise à jour depuis la télécommande : rien à faire ici
        print("La simulation ouverte ne peut pas se mettre à jour : fermez-la puis rouvrez l'icône.")
        return False


def local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))   # aucune donnée envoyée
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Simulation de l'enceinte sur PC")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--lan", action="store_true", help="télécommande accessible depuis le Wi-Fi")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--online", action="store_true")
    p.add_argument("--time", default=None)
    p.add_argument("--speed", default=None)
    p.add_argument("--no-update", action="store_true", help="pas de mise à jour automatique")
    p.add_argument("--wait", action="store_true", help=argparse.SUPPRESS)  # relance après mise à jour
    p.add_argument("--apply", default=None, help=argparse.SUPPRESS)       # archive à installer
    p.add_argument("--wait-pid", type=int, default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    data = data_dir()
    setup_environment(data)
    url = f"http://localhost:{args.port}"
    if args.wait:   # relance demandée par la télécommande : l'ancienne fenêtre se ferme
        end = time.monotonic() + 20
        while already_running(args.port) and time.monotonic() < end:
            time.sleep(0.3)
    if args.apply:   # mise à jour téléchargée par la télécommande : installée maintenant,
        zp = Path(args.apply)   # l'ancienne fenêtre étant fermée (fichiers libérés)
        splash = miseajour.Splash()
        splash("Fermeture de l'ancienne version…", 0.95)
        if args.wait_pid:
            miseajour.wait_process_exit(args.wait_pid)
        sha = miseajour.install(zp, ROOT, splash, start=0.95)
        write_result(data, sha)
        if not sha:
            splash(f"Échec : {miseajour.last_error}. Lancement de la version actuelle…", None)
            time.sleep(2.5)
        splash.close()
        try:
            zp.unlink()
        except OSError:
            pass
        if sha:   # relance sur le nouveau code (pc.py compris)
            relaunch(argv, extra=["--no-update"])
            return
    if already_running(args.port):   # déjà lancée : on montre la télécommande…
        print(f"La simulation tourne déjà : {url}")
        if not args.no_update and miseajour.can_update(ROOT):
            update_running_instance(args.port)   # … et on la met à jour si besoin
        if not args.no_browser:
            webbrowser.open(url)
        return

    if not args.no_update and miseajour.can_update(ROOT):
        available, _ = miseajour.update_available(ROOT)
        if available:
            splash = miseajour.Splash()
            sha = miseajour.update(ROOT, splash)
            splash(("Version " + sha[:7] + " installée, lancement…") if sha
                   else f"Échec ({miseajour.last_error}) : version actuelle…", None)
            time.sleep(0.8)
            splash.close()
            if sha:   # relance avec le nouveau code
                relaunch(argv, extra=["--no-update"])
                return

    from enceinte import videos
    from enceinte.display.app import DisplayApp, parse_args
    from enceinte.remote.server import MAX_UPLOAD, create_app

    disp_args = ["--dev"]
    if args.online:
        disp_args.append("--online")
    if args.time:
        disp_args += ["--time", args.time]
    if args.speed:
        disp_args += ["--speed", args.speed]
    display = DisplayApp(parse_args(disp_args))   # démarre aussi le canal de commande
    web = create_app()
    last = read_result(data)   # résultat de la dernière mise à jour (télécommande)
    web.config["version_info"] = {"current": miseajour.installed_version(ROOT), "last": last,
                                  "started": round(time.time(), 3),
                                  "latest": None, "available": False,
                                  "supported": miseajour.can_update(ROOT)}

    def check_updates():   # nouvelle version pendant que la simulation tourne ?
        while True:
            if miseajour.can_update(ROOT):
                available, latest = miseajour.update_available(ROOT)
                web.config["version_info"].update(latest=latest, available=available)
            time.sleep(30 * 60)

    def restart():
        """« Mettre à jour maintenant » : téléchargement et installation ici même
        (la télécommande suit la progression), puis relance sur le nouveau code."""
        info = web.config["version_info"]
        if info.get("progress") and not info["progress"].get("error"):
            return   # déjà en cours

        def report(text, frac):
            info["progress"] = {"text": text, "pct": int(frac * 100), "error": None}

        def work():
            # téléchargement ici (la télécommande suit la barre) ; l'installation
            # se fait après la fermeture de l'écran : sous Windows, un fichier
            # ouvert (polices…) ne peut pas être remplacé
            zp = data / "mise-a-jour.zip"
            if not miseajour.download(zp, ROOT, report, sha=info.get("latest")):
                info["progress"] = {"text": f"Échec du téléchargement ({miseajour.last_error}).",
                                    "pct": 0, "error": True}
                return
            info["progress"] = {"text": "Redémarrage…", "pct": 100, "error": None}
            time.sleep(0.6)   # le temps que la télécommande affiche 100 %
            relaunch(argv, extra=["--wait", "--no-browser", "--no-update", "--apply", str(zp),
                                  "--wait-pid", str(os.getpid())])
            display.running = False

        threading.Thread(target=work, name="maj", daemon=True).start()

    web.config["restart"] = restart
    threading.Thread(target=check_updates, name="maj", daemon=True).start()

    host = "0.0.0.0" if args.lan else "127.0.0.1"

    def serve():
        try:
            from waitress import serve as wserve
            wserve(web, host=host, port=args.port, threads=4, ident="enceinte",
                   max_request_body_size=MAX_UPLOAD)
        except ImportError:
            web.run(host=host, port=args.port, threaded=True)

    threading.Thread(target=serve, name="remote", daemon=True).start()
    print(f"\nTélécommande : {url}")
    if args.lan:
        print(f"Depuis le téléphone (même Wi-Fi) : http://{local_ip()}:{args.port}")
    if not videos.ffmpeg_available():
        print("ffmpeg absent : les vidéos ne pourront pas être converties "
              "(Windows : winget install Gyan.FFmpeg, puis rouvrir la fenêtre).")
    print("Fermer la fenêtre de l'écran pour tout arrêter.\n", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    display.run()   # boucle pygame dans le fil principal


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        traceback.print_exc()
        show_error("La simulation n'a pas pu démarrer.\n\n"
                   + traceback.format_exc(limit=3)
                   + f"\nJournal : {data_dir() / 'journal.txt'}")
        sys.exit(1)
