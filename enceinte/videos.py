"""Bibliothèque de vidéos affichables sur l'écran.

Une vidéo envoyée depuis la télécommande (souvent une vidéo d'iPhone : HEVC,
4K, 60 i/s, format portrait) est trop lourde pour le Pi Zero 2 W. Elle est
donc convertie une seule fois, à l'envoi, par ffmpeg :

- image réduite juste assez pour couvrir l'écran 600 × 1024 (1 Mpx au plus) ;
- 30 images/s au plus, H.264, sans le son ;
- bandes noires détectées (enregistrement d'écran, film) et ignorées ;
- une vignette JPEG pour la télécommande.

Le recadrage au format de l'écran se fait à la lecture (réglage « video_pos »), ce
qui permet de le changer instantanément sans reconvertir.

Fichiers, dans le dossier des vidéos (/var/lib/enceinte/videos sur le Pi) :
  <id>.json   description : nom, état (queued, converting, ready, error), progression…
  <id>.src    fichier reçu, supprimé après conversion
  <id>.mp4    vidéo convertie
  <id>.jpg    vignette
"""
from __future__ import annotations

import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from . import ROOT

ID_RE = re.compile(r"^[0-9a-f]{12}$")
MAX_FPS = 30
MAX_SECONDS = 600            # 10 minutes au plus
MIN_FREE_BYTES = 300 << 20   # place à garder libre sur la carte SD
QUEUED, CONVERTING, READY, ERROR = "queued", "converting", "ready", "error"
# Windows : pas de fenêtre noire pour chaque appel à ffmpeg
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def videos_dir() -> Path:
    env = os.environ.get("ENCEINTE_VIDEOS")
    if env:
        return Path(env)
    system = Path("/var/lib/enceinte")
    if system.is_dir() and os.access(system, os.W_OK):
        return system / "videos"
    return ROOT / "data" / "videos"


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def valid_id(vid) -> bool:
    return isinstance(vid, str) and bool(ID_RE.match(vid))


def clean_name(name: str) -> str:
    """Nom affiché : le nom du fichier sans extension, raccourci."""
    name = os.path.basename(str(name or "")).strip()
    name = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name)
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    return (name or "Vidéo")[:60]


def probe(path: Path) -> dict:
    """Largeur, hauteur (après rotation), images/s et durée d'une vidéo."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,avg_frame_rate,r_frame_rate:"
         "stream_side_data=rotation:stream_tags=rotate:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=NO_WINDOW, timeout=60)
    if out.returncode != 0:
        raise ValueError("fichier vidéo illisible")
    data = json.loads(out.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise ValueError("aucune image dans ce fichier")
    s = streams[0]
    w, h = int(s.get("width") or 0), int(s.get("height") or 0)
    rot = 0
    for sd in s.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    rot = rot or int((s.get("tags") or {}).get("rotate", 0) or 0)
    if abs(rot) % 180 == 90:
        w, h = h, w
    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        num, _, den = str(s.get(key) or "0/0").partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        if fps > 0:
            break
    try:
        duration = float((data.get("format") or {}).get("duration") or 0)
    except ValueError:
        duration = 0.0
    if w <= 0 or h <= 0:
        raise ValueError("dimensions de la vidéo inconnues")
    return {"width": w, "height": h, "fps": fps, "duration": duration}


def crop_box(w: int, h: int, size: int, pos: int,
             content: list | tuple | None = None) -> tuple[int, int, int, int]:
    """Carré (côté, x, y) découpé dans une image w × h, et le côté de sortie.

    « pos » (0 à 100) place le carré le long du grand côté : 0 = haut (ou
    gauche), 50 = centre, 100 = bas (ou droite). « content » : zone utile
    [largeur, hauteur, x, y] sans les bandes noires.
    """
    cx, cy = 0, 0
    if content:
        cw, ch, cx, cy = (int(v) for v in content)
        if 0 < cw <= w and 0 < ch <= h and cx + cw <= w and cy + ch <= h:
            w, h = cw, ch
        else:
            cx, cy = 0, 0
    side = min(w, h)
    pos = max(0, min(100, int(pos)))
    x = (w - side) * pos // 100
    y = (h - side) * pos // 100
    return side, cx + x, cy + y, min(size, side)


MAX_PIXELS = 1_000_000   # image convertie : 1 Mpx au plus (décodage sur le Pi Zero)


def target_size(w: int, h: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    """Taille de la vidéo convertie : juste assez pour couvrir l'écran
    (jamais agrandie), 1 Mpx au plus, dimensions paires."""
    s = min(1.0, max(screen_w / w, screen_h / h))
    if w * h * s * s > MAX_PIXELS:
        s = (MAX_PIXELS / (w * h)) ** 0.5
    tw, th = max(2, round(w * s)), max(2, round(h * s))
    return tw - tw % 2, th - th % 2


def crop_rect(w: int, h: int, out_w: int, out_h: int, pos: int,
              content: list | tuple | None = None) -> tuple[int, int, int, int]:
    """Zone (largeur, hauteur, x, y) découpée dans une image w × h au format
    de l'écran out_w × out_h. « pos » (0 à 100) la place le long du côté où
    l'image dépasse : 0 = haut (ou gauche), 50 = centre, 100 = bas (ou
    droite). « content » : zone utile sans les bandes noires."""
    cx, cy = 0, 0
    if content:
        cw, ch, cx, cy = (int(v) for v in content)
        if 0 < cw <= w and 0 < ch <= h and cx + cw <= w and cy + ch <= h:
            w, h = cw, ch
        else:
            cx, cy = 0, 0
    aspect = out_w / out_h
    if w / h > aspect:      # trop large : on coupe à gauche et à droite
        rw, rh = int(round(h * aspect)), h
    else:                   # trop haute : on coupe en haut et en bas
        rw, rh = w, int(round(w / aspect))
    rw, rh = rw - rw % 2, rh - rh % 2
    pos = max(0, min(100, int(pos)))
    return rw, rh, cx + (w - rw) * pos // 100, cy + (h - rh) * pos // 100


def detect_bars(path: Path, w: int, h: int) -> list[int] | None:
    """Zone utile [largeur, hauteur, x, y] si la vidéo a des bandes noires."""
    try:
        out = subprocess.run(
            ["ffmpeg", "-nostdin", "-i", str(path), "-an",
             "-vf", "cropdetect=limit=20:round=2:reset=0", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=NO_WINDOW, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", out.stderr)
    if not found:
        return None
    cw, ch, cx, cy = (int(v) for v in found[-1])
    # on ne garde que des bandes nettes (≥ 3 %), jamais une image presque vide
    if cw < w * 0.5 or ch < h * 0.5 or (cw > w * 0.97 and ch > h * 0.97):
        return None
    return [cw, ch, cx, cy]


class Library:
    """Vidéos stockées sur l'enceinte. Utilisée par la télécommande (envoi,
    conversion, suppression) et par l'écran (chemin de la vidéo choisie)."""

    def __init__(self, root: Path | None = None, size: int = 600, height: int | None = None):
        self.root = Path(root) if root else videos_dir()
        self.size = size                                  # largeur de l'écran
        self.height = size if height is None else height  # hauteur de l'écran
        self._lock = threading.Lock()
        self._jobs: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self.on_ready: Callable[[str], None] | None = None

    # -- lecture -------------------------------------------------------------
    def _meta_path(self, vid: str) -> Path:
        return self.root / f"{vid}.json"

    def get(self, vid: str) -> dict | None:
        if not valid_id(vid):
            return None
        try:
            with open(self._meta_path(vid), encoding="utf-8") as f:
                meta = json.load(f)
            return meta if isinstance(meta, dict) else None
        except (OSError, ValueError):
            return None

    def list(self) -> list[dict]:
        out = []
        if self.root.is_dir():
            for p in self.root.glob("*.json"):
                meta = self.get(p.stem)
                if meta:
                    out.append(meta)
        out.sort(key=lambda m: m.get("added", 0), reverse=True)
        return out

    def video_path(self, vid: str) -> Path | None:
        """Fichier prêt à lire, ou None."""
        meta = self.get(vid) if vid else None
        if not meta or meta.get("status") != READY:
            return None
        p = self.root / f"{vid}.mp4"
        return p if p.is_file() else None

    def thumb_path(self, vid: str) -> Path | None:
        p = self.root / f"{vid}.jpg" if valid_id(vid) else None
        return p if p and p.is_file() else None

    # -- écriture ------------------------------------------------------------
    def _write_meta(self, meta: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.root, prefix=".meta-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        os.replace(tmp, self._meta_path(meta["id"]))

    def _update(self, vid: str, **changes) -> dict | None:
        with self._lock:
            meta = self.get(vid)
            if meta is None:
                return None
            meta.update(changes)
            self._write_meta(meta)
            return meta

    def free_bytes(self) -> int:
        self.root.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.root).free

    def add(self, stream, name: str, length: int | None = None,
            chunk: int = 1 << 20) -> dict:
        """Enregistre un fichier reçu (flux binaire) et le met en file de conversion."""
        if length is not None and length > self.free_bytes() - MIN_FREE_BYTES:
            raise OSError("plus assez de place sur la carte SD")
        self.root.mkdir(parents=True, exist_ok=True)
        vid = secrets.token_hex(6)
        src = self.root / f"{vid}.src"
        total = 0
        try:
            with open(src, "wb") as f:
                while True:
                    block = stream.read(chunk)
                    if not block:
                        break
                    total += len(block)
                    f.write(block)
        except BaseException:
            src.unlink(missing_ok=True)
            raise
        if total == 0:
            src.unlink(missing_ok=True)
            raise ValueError("fichier vide")
        meta = {"id": vid, "name": clean_name(name), "status": QUEUED, "progress": 0,
                "added": time.time(), "bytes": total}
        with self._lock:
            self._write_meta(meta)
        self._jobs.put(vid)
        self._ensure_worker()
        return meta

    def delete(self, vid: str) -> bool:
        if not self.get(vid):
            return False
        with self._lock:
            self._meta_path(vid).unlink(missing_ok=True)
        if self._current == vid and self._proc:
            self._proc.kill()   # conversion en cours : arrêtée
        left = []
        for ext in ("src", "mp4", "jpg", "tmp.mp4"):
            p = self.root / f"{vid}.{ext}"
            try:
                p.unlink(missing_ok=True)
            except OSError:   # Windows : fichier encore ouvert (lecture en cours)
                left.append(p)
        if left:
            threading.Thread(target=self._unlink_later, args=(left,), daemon=True).start()
        return True

    @staticmethod
    def _unlink_later(paths: list, tries: int = 30) -> None:
        """Réessaie pendant ~30 s : l'écran lâche la vidéo dans les 2 s."""
        for _ in range(tries):
            time.sleep(1)
            for p in list(paths):
                try:
                    p.unlink(missing_ok=True)
                    paths.remove(p)
                except OSError:
                    pass
            if not paths:
                return

    def rename(self, vid: str, name: str) -> dict | None:
        return self._update(vid, name=clean_name(name))

    def resume(self) -> None:
        """Au démarrage : reprend les conversions interrompues (coupure…)."""
        for meta in self.list():
            if meta.get("status") in (QUEUED, CONVERTING):
                if (self.root / f"{meta['id']}.src").is_file():
                    self._update(meta["id"], status=QUEUED, progress=0)
                    self._jobs.put(meta["id"])
                else:
                    self._update(meta["id"], status=ERROR, error="fichier reçu perdu")
        if not self._jobs.empty():
            self._ensure_worker()

    # -- conversion ----------------------------------------------------------
    _current: str | None = None

    def _ensure_worker(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._worker = threading.Thread(target=self._work, name="videos", daemon=True)
        self._worker.start()

    def _work(self) -> None:
        while True:
            try:
                vid = self._jobs.get(timeout=5)
            except queue.Empty:
                return
            self._current = vid
            try:
                if self.get(vid):
                    self.convert(vid)
                    if self.on_ready and self.video_path(vid):
                        try:
                            self.on_ready(vid)
                        except Exception as e:   # sélection automatique : non bloquant
                            print(f"vidéo {vid} : {e}", flush=True)
            finally:
                self._current = None

    def wait(self, timeout: float = 120) -> None:
        """Attend la fin des conversions (tests)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self._jobs.empty() and self._current is None:
                return
            time.sleep(0.05)
        raise TimeoutError("conversion trop longue")

    def convert(self, vid: str) -> None:
        src = self.root / f"{vid}.src"
        tmp = self.root / f"{vid}.tmp.mp4"
        out = self.root / f"{vid}.mp4"
        try:
            if not ffmpeg_available():
                raise ValueError("ffmpeg n'est pas installé")
            info = probe(src)
            w, h = info["width"], info["height"]
            fps = min(MAX_FPS, info["fps"]) if info["fps"] > 0 else MAX_FPS
            duration = min(info["duration"], MAX_SECONDS) if info["duration"] > 0 else 0
            tw, th = target_size(w, h, self.size, self.height)
            self._update(vid, status=CONVERTING, progress=0, width=tw, height=th,
                         fps=round(fps, 3), duration=round(duration, 2),
                         source=f"{info['width']}×{info['height']} {info['fps']:.0f} i/s")
            cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
                   "-i", str(src), "-t", str(MAX_SECONDS), "-map", "0:v:0", "-an", "-sn",
                   "-vf", f"fps={fps:.3f},scale={tw}:{th}:flags=lanczos,format=yuv420p",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                   "-g", str(int(round(fps * 2))), "-movflags", "+faststart",
                   "-progress", "pipe:1", "-nostats", str(tmp)]
            if shutil.which("nice"):
                cmd = ["nice", "-n", "15"] + cmd
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding="utf-8", errors="replace",
                                          creationflags=NO_WINDOW)
            last = 0.0
            for line in self._proc.stdout:   # type: ignore[union-attr]
                key, _, val = line.strip().partition("=")
                if key == "out_time_us" and duration > 0 and val.isdigit():
                    pct = min(99, int(int(val) / 1e6 / duration * 100))
                    if time.monotonic() - last > 1:
                        last = time.monotonic()
                        if self._update(vid, progress=pct) is None:
                            break   # supprimée pendant la conversion
            err = self._proc.stderr.read() if self._proc.stderr else ""  # type: ignore[union-attr]
            code = self._proc.wait()
            if self.get(vid) is None:   # supprimée pendant la conversion
                tmp.unlink(missing_ok=True)
                src.unlink(missing_ok=True)
                return
            if code != 0 or not tmp.is_file():
                raise ValueError("conversion impossible" + (f" : {err.strip()[-200:]}" if err.strip() else ""))
            os.replace(tmp, out)
            content = detect_bars(out, tw, th)
            self._make_thumb(vid, out, duration, content)
            self._update(vid, status=READY, progress=100, error=None, content=content)
            src.unlink(missing_ok=True)
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            tmp.unlink(missing_ok=True)
            src.unlink(missing_ok=True)
            self._update(vid, status=ERROR, error=str(e))
        finally:
            self._proc = None

    def _make_thumb(self, vid: str, video: Path, duration: float,
                    content: list | None = None) -> None:
        at = f"{min(1.0, duration / 3):.2f}" if duration else "0"
        vf = "scale=240:-2"
        if content:
            vf = "crop={}:{}:{}:{},".format(*content) + vf
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", at, "-i", str(video),
                        "-frames:v", "1", "-vf", vf, "-q:v", "4",
                        str(self.root / f"{vid}.jpg")],
                       capture_output=True, timeout=60, creationflags=NO_WINDOW)
