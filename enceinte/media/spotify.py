"""Compte Spotify : morceau en cours, pochette, lecture / pause.

Liaison du compte (une fois, depuis la télécommande ouverte sur le PC) :
autorisation OAuth « PKCE » de Spotify, sans secret. Il faut une appli
Spotify personnelle (developer.spotify.com/dashboard) dont on donne le
« Client ID », avec l'adresse de retour http://127.0.0.1:8080/spotify/callback
(Spotify n'accepte pas « localhost », seulement l'adresse 127.0.0.1).

Les jetons sont gardés dans spotify.json, à côté des réglages. L'écran lit ce
fichier et interroge Spotify toutes les 2 s (« currently-playing »).

Bibliothèque standard seulement (urllib), pour ne rien ajouter à installer.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .model import PAUSED, PLAYING, STOPPED, PlayerState, Track

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "user-read-currently-playing user-read-playback-state user-modify-playback-state"
CALLBACK_PATH = "/spotify/callback"
POLL_S = 2.0


def redirect_uri(port: int) -> str:
    """Adresse de retour à déclarer dans l'appli Spotify."""
    return f"http://127.0.0.1:{port}{CALLBACK_PATH}"


def token_path(config_path: Path) -> Path:
    return Path(config_path).parent / "spotify.json"


def valid_client_id(value) -> bool:
    return isinstance(value, str) and len(value) == 32 and all(
        c in "0123456789abcdefABCDEF" for c in value)


# -- PKCE ---------------------------------------------------------------------
def make_pkce() -> tuple[str, str]:
    """(code_verifier, code_challenge) selon la RFC 7636 (méthode S256)."""
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def authorize_url(client_id: str, redirect: str, state: str, challenge: str) -> str:
    q = urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": redirect,
        "code_challenge_method": "S256", "code_challenge": challenge,
        "scope": SCOPES, "state": state,
    })
    return f"{AUTH_URL}?{q}"


# -- HTTP ---------------------------------------------------------------------
class SpotifyError(Exception):
    def __init__(self, status: int, message: str = ""):
        super().__init__(message or f"Spotify a répondu {status}")
        self.status = status


def _http(method: str, url: str, data: dict | None = None, token: str | None = None,
          timeout: float = 8.0) -> tuple[int, dict | None]:
    """Requête HTTP ; renvoie (statut, JSON ou None). Erreur réseau : OSError."""
    body = headers = None
    headers = {"Accept": "application/json"}
    if data is not None:
        body = urllib.parse.urlencode(data).encode("ascii")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif method in ("PUT", "POST"):
        body = b""
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    try:
        return status, (json.loads(raw) if raw else None)
    except ValueError:
        return status, None


# -- jetons -------------------------------------------------------------------
class TokenStore:
    """spotify.json : client_id, jetons d'accès et de renouvellement, nom."""

    def __init__(self, path: Path, http=None):
        self.path = Path(path)
        self._http = http or _http
        self._lock = threading.Lock()

    def load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".spotify-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)

    def update(self, **changes) -> dict:
        with self._lock:
            data = self.load()
            data.update(changes)
            self.save(data)
            return data

    @property
    def linked(self) -> bool:
        d = self.load()
        return bool(d.get("client_id") and d.get("refresh_token"))

    def unlink(self) -> None:
        with self._lock:
            data = self.load()
            for k in ("access_token", "refresh_token", "expires_at", "user"):
                data.pop(k, None)
            self.save(data)

    def exchange(self, code: str, verifier: str, redirect: str) -> dict:
        """Code d'autorisation → jetons (fin de la liaison)."""
        data = self.load()
        status, js = self._http("POST", TOKEN_URL, {
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect,
            "client_id": data.get("client_id", ""), "code_verifier": verifier})
        if status != 200 or not js or "access_token" not in js:
            raise SpotifyError(status, (js or {}).get("error_description", ""))
        data = self.update(access_token=js["access_token"],
                           refresh_token=js.get("refresh_token", ""),
                           expires_at=time.time() + int(js.get("expires_in", 3600)) - 60)
        try:   # nom du compte, pour l'afficher dans la télécommande
            s, me = self._http("GET", f"{API}/me", token=data["access_token"])
            if s == 200 and me:
                data = self.update(user=me.get("display_name") or me.get("id") or "")
        except OSError:
            pass
        return data

    def access_token(self, force_refresh: bool = False) -> str | None:
        """Jeton valide (renouvelé si besoin), ou None si le compte n'est pas lié."""
        with self._lock:
            data = self.load()
            if not data.get("refresh_token") or not data.get("client_id"):
                return None
            if not force_refresh and data.get("access_token") and \
                    time.time() < float(data.get("expires_at", 0)):
                return data["access_token"]
            status, js = self._http("POST", TOKEN_URL, {
                "grant_type": "refresh_token", "refresh_token": data["refresh_token"],
                "client_id": data["client_id"]})
            if status == 400 and js and js.get("error") == "invalid_grant":
                for k in ("access_token", "refresh_token", "expires_at"):
                    data.pop(k, None)   # accès retiré dans Spotify : délié
                self.save(data)
                return None
            if status != 200 or not js or "access_token" not in js:
                raise SpotifyError(status)
            data.update(access_token=js["access_token"],
                        expires_at=time.time() + int(js.get("expires_in", 3600)) - 60)
            if js.get("refresh_token"):
                data["refresh_token"] = js["refresh_token"]
            self.save(data)
            return data["access_token"]


# -- lecteur ------------------------------------------------------------------
def parse_playing(status: int, js: dict | None, now: float) -> tuple[PlayerState, str | None]:
    """Réponse de /me/player/currently-playing → (état, URL de la pochette)."""
    if status == 204 or not js or not js.get("item"):
        return PlayerState(STOPPED, None, 0, now), None
    item = js["item"]
    if item.get("type") == "episode":   # podcast
        artist = (item.get("show") or {}).get("name", "")
        album, images = artist, item.get("images") or []
    else:
        artist = ", ".join(a.get("name", "") for a in item.get("artists") or [] if a.get("name"))
        album_js = item.get("album") or {}
        album, images = album_js.get("name", ""), album_js.get("images") or []
    track = Track(item.get("name", ""), artist, album, int(item.get("duration_ms") or 0))
    status_ = PLAYING if js.get("is_playing") else PAUSED
    # la plus petite image d'au moins 300 px (les images sont triées par taille)
    url = None
    for img in sorted(images, key=lambda i: i.get("width") or 0):
        url = img.get("url")
        if (img.get("width") or 0) >= 300:
            break
    return PlayerState(status_, track, int(js.get("progress_ms") or 0), now), url


class SpotifyPlayer:
    """Ce qui joue sur le compte Spotify (téléphone, PC, enceinte connectée…)."""

    def __init__(self, store: TokenStore, poll_s: float = POLL_S, start: bool = True):
        self.store = store
        self.poll_s = poll_s
        self._lock = threading.Lock()
        self._state = PlayerState()
        self._cover_urls: dict[tuple, str] = {}
        self._covers: dict[str, bytes] = {}
        self._stop = threading.Event()
        self.linked = False
        self.error: str | None = None
        self._thread = None
        if start:
            self._thread = threading.Thread(target=self._run, name="spotify", daemon=True)
            self._thread.start()

    def poll_once(self) -> None:
        token = self.store.access_token()
        self.linked = token is not None
        if token is None:
            with self._lock:
                self._state = PlayerState()
            return
        url = f"{API}/me/player/currently-playing?additional_types=track,episode"
        status, js = self.store._http("GET", url, token=token)
        if status == 401:
            token = self.store.access_token(force_refresh=True)
            if token is None:
                self.linked = False
                return
            status, js = self.store._http("GET", url, token=token)
        if status in (200, 204):
            state, cover = parse_playing(status, js, time.monotonic())
            with self._lock:
                self._state = state
                if state.has_track and cover:
                    self._cover_urls[state.track.key] = cover
            self.error = None
        elif status == 403:
            self.error = "accès refusé par Spotify (compte Premium du propriétaire de l'appli ?)"
        elif status == 429:
            self.error = "trop de requêtes, Spotify demande d'attendre"
            self._stop.wait(10)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.poll_once()
            except (OSError, SpotifyError, ValueError) as e:   # réseau coupé…
                self.error = str(e)
            self._stop.wait(self.poll_s if self.linked else 3.0)

    def snapshot(self) -> PlayerState:
        with self._lock:
            return self._state

    def cover_bytes(self, track: Track) -> bytes | None:
        with self._lock:
            url = self._cover_urls.get(track.key)
        if not url:
            return None
        if url not in self._covers:
            req = urllib.request.Request(url, headers={"User-Agent": "enceinte"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                self._covers[url] = resp.read()
            while len(self._covers) > 20:
                self._covers.pop(next(iter(self._covers)))
        return self._covers[url]

    # -- commandes (compte Premium nécessaire côté Spotify) --
    def _command(self, method: str, path: str) -> None:
        token = self.store.access_token()
        if token:
            self.store._http(method, f"{API}/me/player/{path}", token=token)
            self._stop.wait(0.3)
            self.poll_once()

    def toggle(self) -> None:
        self._command("PUT", "pause" if self.snapshot().playing else "play")

    def next(self) -> None:
        self._command("POST", "next")

    def stop(self) -> None:
        self._command("PUT", "pause")

    def close(self) -> None:
        self._stop.set()


class AutoPlayer:
    """Choisit la source affichée : Spotify une fois le compte lié, sinon
    l'autre source (faux lecteur sur PC, Bluetooth sur l'enceinte).

    prefer_other=True (enceinte) : le Bluetooth reste prioritaire quand il
    joue quelque chose, Spotify prend le relais sinon."""

    def __init__(self, spotify: SpotifyPlayer, other, prefer_other: bool = False):
        self.spotify, self.other, self.prefer_other = spotify, other, prefer_other

    def _active(self):
        if not self.spotify.linked:
            return self.other
        if self.prefer_other and self.other.snapshot().has_track:
            return self.other
        return self.spotify

    @property
    def source(self) -> str:
        return "spotify" if self._active() is self.spotify else "other"

    def snapshot(self) -> PlayerState:
        return self._active().snapshot()

    def cover_bytes(self, track: Track) -> bytes | None:
        src = self._active()
        data = src.cover_bytes(track)
        if data is None and src is not self.spotify and self.spotify.linked:
            data = self.spotify.cover_bytes(track)
        return data

    def __getattr__(self, name):   # toggle / next / stop de la source active
        if name in ("toggle", "next", "stop"):
            target = self._active()
            if hasattr(target, name):
                return getattr(target, name)
        raise AttributeError(name)

    def close(self) -> None:
        self.spotify.close()
        if hasattr(self.other, "close"):
            self.other.close()


class SourceLyrics:
    """Paroles selon la source du morceau : en ligne (LRCLIB) pour Spotify,
    le fournisseur habituel pour l'autre source."""

    def __init__(self, player: AutoPlayer, spotify_provider, other_provider):
        self.player, self.spotify_provider, self.other_provider = \
            player, spotify_provider, other_provider

    def fetch(self, track: Track):
        p = self.spotify_provider if self.player.source == "spotify" else self.other_provider
        return p.fetch(track) if p is not None else None
