"""Spotify : PKCE, jetons, morceau en cours, liaison par la télécommande."""
import base64
import hashlib
import json
import time
import urllib.parse

from enceinte.media import spotify
from enceinte.media.fake_player import FakePlayer
from enceinte.media.model import PLAYING, PAUSED, STOPPED

CID = "0123456789abcdef0123456789abcdef"

PLAYING_JS = {
    "is_playing": True, "progress_ms": 61000,
    "item": {"type": "track", "name": "Nuit blanche", "duration_ms": 200000,
             "artists": [{"name": "A"}, {"name": "B"}],
             "album": {"name": "Album", "images": [
                 {"url": "https://i/640", "width": 640}, {"url": "https://i/300", "width": 300},
                 {"url": "https://i/64", "width": 64}]}},
}


class FakeHttp:
    """Spotify simulé : répond selon l'URL, garde la trace des appels."""

    def __init__(self):
        self.calls = []
        self.playing = (200, PLAYING_JS)
        self.expired_once = False

    def __call__(self, method, url, data=None, token=None, timeout=8.0):
        self.calls.append((method, url, data, token))
        if url == spotify.TOKEN_URL:
            if data["grant_type"] == "authorization_code":
                return 200, {"access_token": "A1", "refresh_token": "R1", "expires_in": 3600}
            if data["refresh_token"] == "mort":
                return 400, {"error": "invalid_grant"}
            return 200, {"access_token": "A2", "expires_in": 3600}
        if url.endswith("/me"):
            return 200, {"display_name": "Titou"}
        if "currently-playing" in url:
            if self.expired_once and token == "A1":
                return 401, {"error": {"status": 401}}
            return self.playing
        return 204, None


def test_pkce_and_authorize_url():
    verifier, challenge = spotify.make_pkce()
    assert 43 <= len(verifier) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    assert challenge == expected.decode()
    url = spotify.authorize_url(CID, spotify.redirect_uri(8080), "etat", challenge)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["redirect_uri"] == ["http://127.0.0.1:8080/spotify/callback"]   # pas localhost
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == [CID]
    assert "user-read-currently-playing" in q["scope"][0]


def test_parse_playing():
    st, url = spotify.parse_playing(200, PLAYING_JS, 5.0)
    assert st.status == PLAYING and st.position_ms == 61000 and st.updated == 5.0
    assert (st.track.title, st.track.artist, st.track.album) == ("Nuit blanche", "A, B", "Album")
    assert url == "https://i/300"                      # assez grande, pas la plus lourde
    st, url = spotify.parse_playing(200, dict(PLAYING_JS, is_playing=False), 0)
    assert st.status == PAUSED
    st, url = spotify.parse_playing(204, None, 0)
    assert st.status == STOPPED and url is None


def test_tokens_exchange_refresh_and_revoked(tmp_path):
    http = FakeHttp()
    store = spotify.TokenStore(tmp_path / "spotify.json", http)
    assert store.access_token() is None and not store.linked
    store.update(client_id=CID)
    data = store.exchange("code", "verif", spotify.redirect_uri(8080))
    assert data["user"] == "Titou" and store.linked
    assert store.access_token() == "A1"                       # encore valide
    store.update(expires_at=time.time() - 1)
    assert store.access_token() == "A2"                       # renouvelé
    assert json.loads((tmp_path / "spotify.json").read_text())["refresh_token"] == "R1"
    store.update(refresh_token="mort", expires_at=0)
    assert store.access_token() is None and not store.linked  # accès retiré : délié


def test_player_and_auto_switch(tmp_path):
    http = FakeHttp()
    store = spotify.TokenStore(tmp_path / "spotify.json", http)
    sp = spotify.SpotifyPlayer(store, start=False)
    fake = FakePlayer()
    auto = spotify.AutoPlayer(sp, fake)
    sp.poll_once()
    assert not sp.linked and auto.source == "other"
    assert auto.snapshot().track.title == fake.snapshot().track.title

    store.update(client_id=CID, access_token="A1", refresh_token="R1",
                 expires_at=time.time() + 3600)
    http.expired_once = True                                  # jeton refusé → renouvelé
    sp.poll_once()
    assert sp.linked and auto.source == "spotify"
    assert auto.snapshot().track.title == "Nuit blanche"
    assert sp._cover_urls[auto.snapshot().track.key] == "https://i/300"
    # enceinte : le Bluetooth reste prioritaire quand il joue
    assert spotify.AutoPlayer(sp, fake, prefer_other=True).source == "other"


def test_remote_link_flow(tmp_path, monkeypatch):
    from enceinte.remote.server import create_app

    app = create_app(str(tmp_path / "ctl.sock"), str(tmp_path / "c.json"), str(tmp_path / "v"))
    http = FakeHttp()
    app.config["spotify_store"]._http = http
    web = app.test_client()
    base = {"base_url": "http://localhost:8080"}

    s = web.get("/api/spotify", **base).get_json()
    assert s["linked"] is False and s["local"] is True
    assert s["redirect_uri"] == "http://127.0.0.1:8080/spotify/callback"
    assert web.post("/api/spotify", json={"client_id": "abc"}, **base).status_code == 400
    assert web.post("/api/spotify", json={"client_id": CID}, **base).get_json()["client_id"] == CID

    r = web.get("/spotify/login", **base)
    assert r.status_code == 302 and r.location.startswith(spotify.AUTH_URL)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(r.location).query)
    state = q["state"][0]

    # mauvais « state » : refusé
    r = web.get("/spotify/callback?code=x&state=faux", base_url="http://127.0.0.1:8080")
    assert "expir" in urllib.parse.unquote(r.location)
    r = web.get(f"/spotify/callback?code=bon&state={state}", base_url="http://127.0.0.1:8080")
    assert r.location.startswith("/?spotify=ok")
    exch = [c for c in http.calls if c[2] and c[2].get("grant_type") == "authorization_code"][0]
    assert exch[2]["redirect_uri"] == "http://127.0.0.1:8080/spotify/callback"
    s = web.get("/api/spotify", **base).get_json()
    assert s["linked"] and s["user"] == "Titou"

    # depuis le téléphone (autre adresse) : pas de liaison possible
    assert web.get("/api/spotify", base_url="http://enceinte.local").get_json()["local"] is False
    assert web.post("/api/spotify/unlink", **base).get_json()["linked"] is False
