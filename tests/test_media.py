import io
import json
import time

from enceinte.media.covers import ItunesCovers
from enceinte.media.fake_player import FakeLyrics, FakePlayer, TRACKS, demo_cover
from enceinte.media.model import PAUSED, PLAYING, STOPPED, PlayerState, Track
from enceinte.media.service import MediaService


def test_position_extrapolation():
    t = Track("a", "b", "", 10_000)
    st = PlayerState(PLAYING, t, 1000, updated=100.0)
    assert st.position_at(101.5) == 2500
    assert st.position_at(200.0) == 10_000           # bornée à la durée
    paused = PlayerState(PAUSED, t, 1000, updated=100.0)
    assert paused.position_at(150.0) == 1000


def test_track_key_ignores_case_and_duration():
    assert Track("Titre", "Art", "Alb", 1000).key == Track("titre ", "ART", "alb", 2000).key


def test_fake_player_advances_and_commands():
    p = FakePlayer(speed=1000.0)
    first = p.snapshot().track
    time.sleep(0.2)                                  # 200 s simulées : morceau suivant
    assert p.snapshot().track != first
    p.toggle()
    assert p.snapshot().status == PAUSED
    p.stop()
    st = p.snapshot()
    assert st.status == STOPPED and not st.has_track
    p.next()
    assert p.snapshot().status == PLAYING


def test_demo_cover_is_png():
    assert demo_cover(0, 32)[:8] == b"\x89PNG\r\n\x1a\n"


def test_fake_lyrics():
    assert FakeLyrics().fetch(TRACKS[0][0]) is not None
    assert FakeLyrics().fetch(TRACKS[1][0]) is None


def _wait(svc, cond, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        snap = svc.poll()
        if cond(snap):
            return snap
        time.sleep(0.01)
    raise AssertionError("délai dépassé")


class OneTrackPlayer:
    def __init__(self, track, cover=None):
        self.track, self.cover = track, cover

    def snapshot(self):
        return PlayerState(PLAYING if self.track else STOPPED, self.track, 0)

    def cover_bytes(self, track):
        return self.cover


class Finder:
    def __init__(self, result):
        self.result, self.calls = result, 0

    def fetch(self, track):
        self.calls += 1
        return self.result


def test_service_prefers_player_cover_then_online():
    t = Track("A", "B")
    finder = Finder(b"online")
    svc = MediaService(OneTrackPlayer(t, b"bip"), Finder(None), finder)
    snap = _wait(svc, lambda s: s.cover_done and s.lyrics_done)
    assert snap.cover == b"bip" and finder.calls == 0
    svc2 = MediaService(OneTrackPlayer(t, None), Finder(None), Finder(b"online"))
    assert _wait(svc2, lambda s: s.cover_done).cover == b"online"


def test_service_version_changes_with_track():
    player = OneTrackPlayer(Track("A", "B"))
    svc = MediaService(player, Finder("lyr"), Finder(None))
    s1 = _wait(svc, lambda s: s.lyrics_done)
    assert s1.lyrics == "lyr"
    player.track = Track("C", "D")
    s2 = svc.poll()
    assert s2.version > s1.version and not s2.lyrics_done   # résultats remis à zéro
    player.track = None
    assert svc.poll().cover is None


def test_service_survives_failing_source():
    class Boom:
        def fetch(self, track):
            raise RuntimeError("panne")

    svc = MediaService(OneTrackPlayer(Track("A", "B")), Boom(), Boom())
    snap = _wait(svc, lambda s: s.cover_done and s.lyrics_done)
    assert snap.cover is None and snap.lyrics is None


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_itunes_cover_match_and_cache(tmp_path):
    calls = []

    def opener(req, timeout=None):
        calls.append(req.full_url)
        if "search" in req.full_url:
            return Resp(json.dumps({"results": [
                {"artistName": "Autre", "trackName": "Rien", "artworkUrl100": "http://x/a/100x100bb.jpg"},
                {"artistName": "Les Ondes Calmes", "trackName": "Lumière d'hiver (Remastered)",
                 "artworkUrl100": "http://x/b/100x100bb.jpg"}]}).encode())
        return Resp(b"JPEGDATA")

    c = ItunesCovers(tmp_path, opener=opener)
    t = Track("Lumière d'hiver", "Les Ondes Calmes")
    assert c.fetch(t) == b"JPEGDATA"
    assert calls[-1] == "http://x/b/600x600bb.jpg"
    n = len(calls)
    assert ItunesCovers(tmp_path, opener=opener).fetch(t) == b"JPEGDATA"
    assert len(calls) == n


def test_itunes_no_match(tmp_path):
    def opener(req, timeout=None):
        return Resp(json.dumps({"results": [
            {"artistName": "X", "trackName": "Y", "artworkUrl100": "u"}]}).encode())

    assert ItunesCovers(tmp_path, opener=opener).fetch(Track("A", "B")) is None
