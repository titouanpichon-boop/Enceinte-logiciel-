import io
import json
import urllib.error

from enceinte.media.lyrics import LrclibClient, parse_lrc
from enceinte.media.model import Track

LRC = """[ar:Quelqu'un]
[offset:+500]
[00:01.00]Première
[00:05.50][00:20.00]Refrain
[00:10.123]Troisième <00:11.00>mot
[01:02]Sans centièmes
"""


def test_parse_lrc_times_offset_and_repeats():
    lyr = parse_lrc(LRC)
    assert [t for t, _ in lyr.lines] == [500, 5000, 9623, 19500, 61500]
    assert [txt for _, txt in lyr.lines] == ["Première", "Refrain", "Troisième mot",
                                             "Refrain", "Sans centièmes"]


def test_parse_lrc_empty():
    assert parse_lrc("") is None
    assert parse_lrc("pas de temps ici") is None


def test_index_at():
    lyr = parse_lrc("[00:01.00]a\n[00:02.00]b\n[00:03.00]c")
    assert lyr.index_at(0) == -1
    assert lyr.index_at(1000) == 0
    assert lyr.index_at(2999) == 1
    assert lyr.index_at(99999) == 2


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_opener(routes, calls):
    def opener(req, timeout=None):
        url = req.full_url
        calls.append(url)
        for prefix, payload in routes.items():
            if prefix in url:
                if payload == 404:
                    raise urllib.error.HTTPError(url, 404, "nf", {}, None)
                return FakeResp(json.dumps(payload).encode())
        raise OSError("hors ligne")
    return opener


TRACK = Track("Titre", "Artiste", "Album", 180_000)


def test_lrclib_get_and_cache(tmp_path):
    calls = []
    opener = make_opener({"/api/get": {"syncedLyrics": "[00:01.00]Bonjour"}}, calls)
    c = LrclibClient(tmp_path, opener=opener)
    lyr = c.fetch(TRACK)
    assert lyr.lines == ((1000, "Bonjour"),)
    assert "duration=180" in calls[0] and "album_name=Album" in calls[0]
    # deuxième appel : depuis le cache, sans réseau
    c2 = LrclibClient(tmp_path, opener=make_opener({}, calls))
    assert c2.fetch(TRACK).lines == ((1000, "Bonjour"),)
    assert len(calls) == 1


def test_lrclib_search_fallback_checks_duration(tmp_path):
    calls = []
    results = [{"syncedLyrics": "[00:01.00]Mauvaise durée", "duration": 240},
               {"syncedLyrics": "[00:01.00]Bonne", "duration": 181}]
    opener = make_opener({"/api/get": 404, "/api/search": results}, calls)
    lyr = LrclibClient(tmp_path, opener=opener).fetch(TRACK)
    assert lyr.lines[0][1] == "Bonne"


def test_lrclib_not_found_is_cached_negative(tmp_path):
    calls = []
    opener = make_opener({"/api/get": 404, "/api/search": []}, calls)
    assert LrclibClient(tmp_path, opener=opener).fetch(TRACK) is None
    n = len(calls)
    assert LrclibClient(tmp_path, opener=opener).fetch(TRACK) is None
    assert len(calls) == n   # pas de nouvelle requête


def test_lrclib_offline_not_cached(tmp_path):
    calls = []
    assert LrclibClient(tmp_path, opener=make_opener({}, calls)).fetch(TRACK) is None
    assert not list(tmp_path.glob("*.json"))   # on réessaiera une fois en ligne


def test_plain_lyrics_only_means_none(tmp_path):
    opener = make_opener({"/api/get": {"plainLyrics": "texte", "syncedLyrics": None},
                          "/api/search": [{"plainLyrics": "texte"}]}, [])
    assert LrclibClient(tmp_path, opener=opener).fetch(TRACK) is None
