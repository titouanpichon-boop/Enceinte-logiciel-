import json

from enceinte.config import Config, DEFAULTS, square_rect


def test_defaults_when_missing(tmp_path):
    cfg = Config(tmp_path / "c.json")
    assert cfg.data == DEFAULTS


def test_persistence_roundtrip(tmp_path):
    p = tmp_path / "c.json"
    Config(p).update(mode="clock", lyrics=False, brightness=40)
    again = Config(p)
    assert again["mode"] == "clock"
    assert again["lyrics"] is False
    assert again["brightness"] == 40


def test_invalid_values_are_repaired(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"mode": "disco", "brightness": 900, "auto_delay_s": "x",
                             "square": {"size": "abc", "x": "12"}, "inconnu": 1}))
    cfg = Config(p)
    assert cfg["mode"] == "auto"
    assert cfg["brightness"] == 100
    assert cfg["auto_delay_s"] == 10
    assert cfg["square"]["size"] == 600
    assert cfg["square"]["x"] == 12
    assert "inconnu" not in cfg.data


def test_corrupt_file(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{pas du json")
    assert Config(p)["mode"] == "auto"


def test_square_centered_and_clamped():
    cfg = {"square": {"size": 600, "x": None, "y": None}}
    assert square_rect(cfg, 1024, 600) == (212, 0, 600, 600)
    cfg = {"square": {"size": 500, "x": 900, "y": 20}}
    assert square_rect(cfg, 1024, 600) == (524, 20, 500, 500)


def test_tile_color_validation(tmp_path):
    p = tmp_path / "c.json"
    cfg = Config(p)
    assert cfg.update(tile_color="e2b85a")["tile_color"] == "#E2B85A"
    assert cfg.update(tile_color="rouge")["tile_color"] == "#F3E7D3"


def test_bg_color_validation(tmp_path):
    cfg = Config(tmp_path / "c.json")
    assert cfg["bg_color"] == "#D8283A"
    assert cfg.update(bg_color="#14213d")["bg_color"] == "#14213D"
    assert cfg.update(bg_color=123)["bg_color"] == "#D8283A"
