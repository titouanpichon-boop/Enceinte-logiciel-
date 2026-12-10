"""Canal de commande entre la télécommande (service web) et l'écran.

Socket Unix, une requête JSON par connexion, une ligne de réponse JSON :
  → {"cmd": "state"}                       ← {"ok": true, "state": {...}}
  → {"cmd": "set", "changes": {...}}       ← {"ok": true, "state": {...}}
  → {"cmd": "cover"}                       ← {"ok": true, "mime": "...", "data": "<base64>"}

L'écran possède l'état et les réglages ; la télécommande ne fait que relayer.

Sous Windows (pas de socket Unix dans Python), le canal passe par une
connexion TCP locale, 127.0.0.1:8765 par défaut (ENCEINTE_CONTROL_PORT).
Une adresse « tcp:PORT » force aussi ce mode.
"""
from __future__ import annotations

import json
import os
import re
import socket
from pathlib import Path

from . import ROOT


class DisplayUnavailable(Exception):
    """L'application d'écran ne répond pas (arrêtée, en redémarrage…)."""


DEFAULT_PORT = 8765


def tcp_mode() -> bool:
    return not hasattr(socket, "AF_UNIX") or os.environ.get("ENCEINTE_CONTROL") == "tcp"


def resolve(path=None):
    """Adresse du canal : chemin du socket Unix, ou ("127.0.0.1", port) en TCP."""
    m = re.fullmatch(r"tcp:(\d+)", str(path)) if path else None
    if m:
        return ("127.0.0.1", int(m.group(1)))
    if tcp_mode():
        return ("127.0.0.1", int(os.environ.get("ENCEINTE_CONTROL_PORT", DEFAULT_PORT)))
    return Path(path or socket_path())


def socket_path() -> Path:
    env = os.environ.get("ENCEINTE_SOCKET")
    if env:
        return Path(env)
    run = Path("/run/enceinte")
    if run.is_dir() and os.access(run, os.W_OK):
        return run / "ctl.sock"
    return ROOT / "data" / "ctl.sock"


def request(message: dict, path: Path | None = None, timeout: float = 2.0) -> dict:
    addr = resolve(path)
    family = socket.AF_INET if isinstance(addr, tuple) else socket.AF_UNIX
    try:
        with socket.socket(family, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(addr if isinstance(addr, tuple) else str(addr))
            s.sendall(json.dumps(message).encode("utf-8") + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
    except OSError as e:
        raise DisplayUnavailable(str(e)) from e
    try:
        reply = json.loads(buf.decode("utf-8"))
    except ValueError as e:
        raise DisplayUnavailable("réponse illisible") from e
    if not reply.get("ok"):
        raise ValueError(reply.get("error", "erreur"))
    return reply
