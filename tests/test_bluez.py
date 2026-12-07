from enceinte.media.bluez import PositionTracker, pick_player, track_from
from enceinte.media.model import PAUSED, PLAYING, STOPPED

DEV = "/org/bluez/hci0/dev_AA_BB"
DEV2 = "/org/bluez/hci0/dev_CC_DD"


def player(status, title="Titre", pos=1000, device=DEV):
    return {"org.bluez.MediaPlayer1": {
        "Status": status, "Position": pos, "Device": device,
        "Track": {"Title": title, "Artist": "Artiste", "Album": "Album", "Duration": 200000}}}


def device(connected=True):
    return {"org.bluez.Device1": {"Connected": connected, "Alias": "iPhone"}}


def test_track_from():
    t = track_from(player("playing")["org.bluez.MediaPlayer1"])
    assert (t.title, t.artist, t.album, t.duration_ms) == ("Titre", "Artiste", "Album", 200000)
    assert track_from({"Track": {"Title": "  "}}) is None
    assert track_from({}) is None


def test_pick_player_prefers_playing_and_connected():
    objs = {DEV: device(), DEV + "/player0": player("paused", "A"),
            DEV2: device(), DEV2 + "/player0": player("playing", "B", device=DEV2)}
    path, props = pick_player(objs)
    assert props["Track"]["Title"] == "B"
    objs[DEV2] = device(connected=False)
    assert pick_player(objs)[1]["Track"]["Title"] == "A"
    assert pick_player({DEV: device()}) is None


def test_tracker_keeps_reference_while_position_unchanged():
    tr = PositionTracker()
    p = player("playing", pos=10_000)["org.bluez.MediaPlayer1"]
    s1 = tr.feed("/p", p, now=100.0)
    s2 = tr.feed("/p", p, now=105.0)          # même relevé 5 s plus tard
    assert s2 is s1
    assert s2.position_at(105.0) == 15_000     # l'extrapolation continue
    p2 = dict(p, Position=30_000)              # le téléphone renvoie une position
    s3 = tr.feed("/p", p2, now=106.0)
    assert s3.position_at(106.0) == 30_000


def test_tracker_status_changes():
    tr = PositionTracker()
    p = player("playing", pos=0)["org.bluez.MediaPlayer1"]
    tr.feed("/p", p, now=0.0)
    s = tr.feed("/p", dict(p, Status="paused"), now=3.0)
    assert s.status == PAUSED and s.position_at(10.0) == 0
    assert tr.feed("/p", dict(p, Status="forward-seek"), now=4.0).status == PLAYING
    assert tr.feed(None, None, now=5.0).status == STOPPED
