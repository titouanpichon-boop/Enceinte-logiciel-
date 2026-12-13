"""Réglages persistants (fichier JSON).

Emplacement : variable ENCEINTE_CONFIG, sinon /var/lib/enceinte/config.json
si le dossier existe (Pi), sinon ./data/config.json (PC de développement).
L'écriture est atomique (fichier temporaire puis rename) pour survivre à une
coupure de courant.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from pathlib import Path

from . import ROOT

MODES = ("clock", "music", "auto", "video")
AUTO_IDLE = ("clock", "video")

DEFAULTS: dict = {
    "mode": "auto",           # clock | music | auto | video
    "lyrics": True,           # afficher les paroles si trouvées
    "brightness": 100,        # 5..100 %
    "auto_delay_s": 10,       # mode Auto : délai avant de revenir à l'heure
    "timezone": "Europe/Paris",
    "tile_color": "#F3E7D3",  # couleur des tuiles du chiffre de l'heure
    "bg_color": "#D8283A",    # couleur du fond de l'écran de l'heure
    "video": None,            # vidéo choisie (identifiant, voir enceinte/videos.py)
    "video_pos": 50,          # cadrage de la vidéo à l'écran, 0..100 (50 = centre)
    "auto_idle": "clock",     # mode Auto sans musique : clock (heure) ou video
    "video_clock": True,      # heure en petit en bas de la vidéo
    "clock_style": "hhmm",    # écran de l'heure : hhmm (« 03:42 » animé) ou hour (« 3 » seul)
    "clock_24h": False,       # format 24 h (« 15:42 ») au lieu de 12 h (« 03:42 p.m. »)
    "saved_colors": [],       # couleurs de l'heure gardées : [{"tile": "#…", "bg": "#…"}]
    # orientation : « auto » = écran en hauteur (600 × 1024) ; sinon angle
    # dont l'écran est tourné dans le sens horaire (0, 90, 180, 270)
    "rotation": "auto",
}
ROTATIONS = (0, 90, 180, 270)
MAX_SAVED_COLORS = 12


def _color(value) -> str | None:
    """« #rrggbb » ou « rrggbb » → « #RRGGBB », sinon None."""
    if isinstance(value, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", value.strip()):
        return "#" + value.strip().lstrip("#").upper()
    return None
CLOCK_STYLES = ("hhmm", "hour")
SCREEN_W, SCREEN_H = 600, 1024   # image affichée : écran 7" posé en hauteur


def default_path() -> Path:
    env = os.environ.get("ENCEINTE_CONFIG")
    if env:
        return Path(env)
    system = Path("/var/lib/enceinte")
    if system.is_dir() and os.access(system, os.W_OK):
        return system / "config.json"
    return ROOT / "data" / "config.json"


def cache_dir() -> Path:
    """Cache des pochettes et paroles : /var/cache/enceinte sur le Pi."""
    env = os.environ.get("ENCEINTE_CACHE")
    if env:
        return Path(env)
    system = Path("/var/cache/enceinte")
    if system.is_dir() and os.access(system, os.W_OK):
        return system
    return ROOT / "data" / "cache"


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key not in out:
            continue  # clé inconnue : ignorée
        if isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def validate(cfg: dict) -> dict:
    """Ramène chaque valeur dans un domaine valide (jamais d'exception)."""
    cfg = _merge(DEFAULTS, cfg)
    if cfg["mode"] not in MODES:
        cfg["mode"] = DEFAULTS["mode"]
    cfg["lyrics"] = bool(cfg["lyrics"])
    try:
        cfg["brightness"] = max(5, min(100, int(cfg["brightness"])))
    except (TypeError, ValueError):
        cfg["brightness"] = DEFAULTS["brightness"]
    try:
        cfg["auto_delay_s"] = max(0, min(600, int(cfg["auto_delay_s"])))
    except (TypeError, ValueError):
        cfg["auto_delay_s"] = DEFAULTS["auto_delay_s"]
    for key in ("tile_color", "bg_color"):
        c = cfg[key]
        if isinstance(c, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", c.strip()):
            cfg[key] = "#" + c.strip().lstrip("#").upper()
        else:
            cfg[key] = DEFAULTS[key]
    v = cfg["video"]
    cfg["video"] = v if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{12}", v) else None
    try:
        cfg["video_pos"] = max(0, min(100, int(cfg["video_pos"])))
    except (TypeError, ValueError):
        cfg["video_pos"] = DEFAULTS["video_pos"]
    cfg["video_clock"] = bool(cfg["video_clock"])
    cfg["clock_24h"] = bool(cfg["clock_24h"])
    saved, seen = [], set()
    for item in cfg["saved_colors"] if isinstance(cfg["saved_colors"], list) else []:
        if not isinstance(item, dict):
            continue
        tile, bg = _color(item.get("tile")), _color(item.get("bg"))
        if tile and bg and (tile, bg) not in seen:
            seen.add((tile, bg))
            saved.append({"tile": tile, "bg": bg})
    cfg["saved_colors"] = saved[-MAX_SAVED_COLORS:]
    if cfg["clock_style"] not in CLOCK_STYLES:
        cfg["clock_style"] = DEFAULTS["clock_style"]
    if cfg["auto_idle"] not in AUTO_IDLE:
        cfg["auto_idle"] = DEFAULTS["auto_idle"]
    rot = cfg["rotation"]
    if rot != "auto":
        try:
            rot = int(rot) % 360
        except (TypeError, ValueError):
            rot = "auto"
        cfg["rotation"] = rot if rot in ROTATIONS else "auto"
    return cfg


class Config:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else default_path()
        self.data = self._load()

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raw = {}
        except (OSError, ValueError):
            raw = {}
        return validate(raw)

    def __getitem__(self, key):
        return self.data[key]

    def update(self, persist: bool = True, **changes) -> dict:
        """Applique des changements, valide, enregistre (sauf persist=False :
        l'appelant enregistrera plus tard). Renvoie les données."""
        self.data = validate(_merge(self.data, changes))
        if persist:
            self.save()
        return self.data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".config-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def screen_rotation(cfg: dict, screen_w: int, screen_h: int) -> int:
    """Angle (sens horaire) dont l'image doit être tournée pour l'écran.
    « auto » : écran affiché en hauteur ; un écran posé en largeur (1024 × 600)
    est considéré comme tourné d'un quart de tour."""
    rot = cfg["rotation"]
    if rot == "auto":
        return 90 if screen_w > screen_h else 0
    return int(rot)
