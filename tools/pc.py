"""Simulation complète sur PC (Windows 11, macOS, Linux) : écran + télécommande.

  python tools/pc.py              (Windows : py tools\\pc.py, ou double-clic sur
                                   lancer-sur-pc.bat)

Ouvre la fenêtre de l'écran (1024 × 600, faux lecteur de musique), démarre la
télécommande sur http://localhost:8080 et l'ouvre dans le navigateur. Les
vidéos envoyées sont converties par ffmpeg s'il est installé. Fermer la
fenêtre de l'écran arrête tout.

Options : --port 8080 · --lan (télécommande joignable depuis le téléphone,
même Wi-Fi) · --no-browser · --online (vraies pochettes et paroles) ·
--time 9:58 --speed 120 (heure simulée).
"""
from __future__ import annotations

import argparse
import socket
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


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
    args = p.parse_args(argv)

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

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    url = f"http://localhost:{args.port}"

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
    main()
