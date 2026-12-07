"""Canal de commande entre la télécommande (service web) et l'écran.

Socket Unix, une requête JSON par connexion, une ligne de réponse JSON :
  → {"cmd": "state"}                       ← {"ok": true, "state": {...}}
  → {"cmd": "set", "changes": {...}}       ← {"ok": true, "state": {...}}
  → {"cmd": "cover"}                       ← {"ok": true, "mime": "...", "data": "<base64>"}

L'écran possède l'état et les réglages ; la télécommande ne fait que relayer.
"""
from __future__ import annotations

import json
import os
import socket
from pathlib import Path

from . import ROOT


class DisplayUnavailable(Exception):
    """L'application d'écran ne répond pas (arrêtée, en redémarrage…)."""


def socket_path() -> Path:
    env = os.environ.get("ENCEINTE_SOCKET")
    if env:
        return Path(env)
    run = Path("/run/enceinte")
    if run.is_dir() and os.access(run, os.W_OK):
        return run / "ctl.sock"
    return ROOT / "data" / "ctl.sock"


def request(message: dict, path: Path | None = None, timeout: float = 2.0) -> dict:
    path = Path(path or socket_path())
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(path))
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
