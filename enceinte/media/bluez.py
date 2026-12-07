"""Métadonnées de lecture Bluetooth via BlueZ (D-Bus système).

Le téléphone (source A2DP + cible AVRCP) expose un lecteur
org.bluez.MediaPlayer1 : Track (Title, Artist, Album, Duration), Status
(playing, paused, stopped…) et Position (ms).

On interroge BlueZ toutes les 0,5 s (GetManagedObjects : un seul appel, très
léger) plutôt que d'écouter les signaux : pas de boucle GLib à faire tourner
dans l'application d'écran, et une reconnexion du téléphone est gérée
naturellement.

Position : BlueZ ne la met à jour que quand le téléphone la notifie
(changement d'état, de morceau, déplacement). Tant que la valeur brute ne
change pas, on garde l'instant de référence pour que l'extrapolation
(PlayerState.position_at) continue d'avancer.

Pochette : AVRCP BIP (propriété ImgHandle) n'est pas proposée par les
iPhone ; elle demanderait en plus obexd dans une session D-Bus utilisateur.
La pochette vient donc de la recherche en ligne (covers.py).
"""
from __future__ import annotations

import threading
import time

from .model import PAUSED, PLAYING, STOPPED, PlayerState, Track

PLAYER_IFACE = "org.bluez.MediaPlayer1"
DEVICE_IFACE = "org.bluez.Device1"
POLL_S = 0.5

_STATUS = {
    "playing": PLAYING, "forward-seek": PLAYING, "reverse-seek": PLAYING,
    "paused": PAUSED,
    "stopped": STOPPED, "error": STOPPED,
}


def pick_player(objects: dict) -> tuple[str, dict] | None:
    """Choisit le lecteur à afficher parmi les objets BlueZ.

    Priorité au lecteur d'un appareil connecté qui joue, puis à un lecteur
    en pause, puis au premier venu.
    """
    candidates = []
    for path, ifaces in objects.items():
        player = ifaces.get(PLAYER_IFACE)
        if player is None:
            continue
        dev_path = str(player.get("Device", path.rsplit("/", 1)[0]))
        dev = objects.get(dev_path, {}).get(DEVICE_IFACE, {})
        if dev and not bool(dev.get("Connected", True)):
            continue
        status = _STATUS.get(str(player.get("Status", "")).lower(), STOPPED)
        rank = {PLAYING: 0, PAUSED: 1}.get(status, 2)
        candidates.append((rank, str(path), player))
    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1]))
    _, path, player = candidates[0]
    return path, player


def track_from(props: dict) -> Track | None:
    t = props.get("Track") or {}
    title = str(t.get("Title", "") or "").strip()
    if not title:
        return None
    return Track(title=title,
                 artist=str(t.get("Artist", "") or "").strip(),
                 album=str(t.get("Album", "") or "").strip(),
                 duration_ms=int(t.get("Duration", 0) or 0))


class PositionTracker:
    """Transforme les relevés BlueZ successifs en PlayerState extrapolable."""

    def __init__(self):
        self._raw = None
        self._state = PlayerState()

    def feed(self, path: str | None, props: dict | None, now: float) -> PlayerState:
        if not props:
            self._raw = None
            self._state = PlayerState(STOPPED, None, 0, now)
            return self._state
        status = _STATUS.get(str(props.get("Status", "")).lower(), STOPPED)
        track = track_from(props)
        pos = int(props.get("Position", 0) or 0)
        raw = (path, status, track, pos)
        if raw != self._raw:          # nouvelle information : nouvelle référence
            self._raw = raw
            self._state = PlayerState(status, track, pos, now)
        return self._state


class BluezPlayer:
    """Source de métadonnées réelle. Nécessite python3-dbus."""

    def __init__(self, bus=None, poll_s: float = POLL_S):
        if bus is None:
            import dbus   # paquet python3-dbus

            bus = dbus.SystemBus()
        self._bus = bus
        self._manager = None
        self._poll_s = poll_s
        self._tracker = PositionTracker()
        self._lock = threading.Lock()
        self._state = PlayerState()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="bluez", daemon=True)
        self._thread.start()

    def _objects(self) -> dict:
        if self._manager is None:
            import dbus

            obj = self._bus.get_object("org.bluez", "/")
            self._manager = dbus.Interface(obj, "org.freedesktop.DBus.ObjectManager")
        return self._manager.GetManagedObjects()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                found = pick_player(self._objects())
            except Exception:   # BlueZ redémarre, D-Bus indisponible… on réessaie
                self._manager = None
                found = None
            path, props = found if found else (None, None)
            state = self._tracker.feed(path, props, time.monotonic())
            with self._lock:
                self._state = state
            self._stop.wait(self._poll_s)

    def snapshot(self) -> PlayerState:
        with self._lock:
            return self._state

    def cover_bytes(self, track: Track) -> bytes | None:
        return None   # voir l'en-tête : recherche en ligne à la place

    def close(self) -> None:
        self._stop.set()
