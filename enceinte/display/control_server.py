"""Serveur du canal de commande, côté écran.

Les requêtes arrivent dans un fil séparé ; les modifications sont mises en
file et appliquées par la boucle d'affichage (au plus une image plus tard,
~33 ms), qui seule touche aux scènes. La lecture de l'état se fait sur un
instantané publié à chaque image.
"""
from __future__ import annotations

import base64
import json
import os
import queue
import socketserver
import threading
from pathlib import Path

from ..control import resolve


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        server: ControlServer = self.server.owner  # type: ignore[attr-defined]
        try:
            line = self.rfile.readline(1 << 16)
            msg = json.loads(line.decode("utf-8"))
            reply = server.dispatch(msg)
        except Exception as e:   # requête invalide : réponse d'erreur, jamais de plantage
            reply = {"ok": False, "error": str(e)}
        self.wfile.write(json.dumps(reply).encode("utf-8") + b"\n")


if hasattr(socketserver, "UnixStreamServer"):
    class _UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True
else:   # Windows
    _UnixServer = None  # type: ignore[assignment,misc]


class _TCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


class ControlServer:
    def __init__(self, path):
        self.addr = resolve(path)
        self.path = self.addr if isinstance(self.addr, Path) else None
        self.port: int | None = None
        self._pending: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._state: dict = {}
        self._cover: tuple[str, bytes] | None = None
        self._srv = None

    # -- côté boucle d'affichage --------------------------------------------
    def publish(self, state: dict, cover: bytes | None) -> None:
        with self._lock:
            self._state = state
            if cover:
                mime = "image/png" if cover[:4] == b"\x89PNG" else "image/jpeg"
                self._cover = (mime, cover)
            else:
                self._cover = None

    def pending(self):
        """Modifications en attente : liste de (changes, événement, boîte réponse)."""
        out = []
        while True:
            try:
                out.append(self._pending.get_nowait())
            except queue.Empty:
                return out

    # -- côté fil réseau -----------------------------------------------------
    def dispatch(self, msg: dict) -> dict:
        cmd = msg.get("cmd")
        if cmd == "state":
            with self._lock:
                return {"ok": True, "state": self._state}
        if cmd == "cover":
            with self._lock:
                cover = self._cover
            if not cover:
                return {"ok": True, "mime": None, "data": None}
            return {"ok": True, "mime": cover[0], "data": base64.b64encode(cover[1]).decode()}
        if cmd == "set":
            changes = msg.get("changes")
            if not isinstance(changes, dict):
                raise ValueError("changes doit être un objet")
            done = threading.Event()
            box: dict = {}
            self._pending.put((changes, done, box))
            if not done.wait(3.0):
                raise TimeoutError("l'écran n'a pas répondu à temps")
            if "error" in box:
                raise ValueError(box["error"])
            with self._lock:
                return {"ok": True, "state": self._state}
        raise ValueError(f"commande inconnue : {cmd!r}")

    # -- cycle de vie --------------------------------------------------------
    def start(self) -> None:
        if self.path is None:   # TCP local (Windows) : jamais joignable depuis le réseau
            self._srv = _TCPServer(self.addr, _Handler)
            self.port = self._srv.server_address[1]
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self.path.unlink()   # socket restant d'un ancien lancement
            except FileNotFoundError:
                pass
            self._srv = _UnixServer(str(self.path), _Handler)
            os.chmod(self.path, 0o660)
        self._srv.owner = self  # type: ignore[attr-defined]
        threading.Thread(target=self._srv.serve_forever, name="control", daemon=True).start()

    def stop(self) -> None:
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
            if self.path is not None:
                try:
                    self.path.unlink()
                except FileNotFoundError:
                    pass
