"""Mise à jour automatique de la simulation sur PC.

À chaque lancement (tools/pc.py), avant de charger le logiciel : on demande à
GitHub le numéro de la dernière version ; s'il diffère de celui installé
(fichier VERSION), on télécharge l'archive, on remplace les fichiers du
logiciel sur place, on réinstalle les modules Python si leur liste a changé,
puis on relance. Sans Internet, ou si GitHub ne répond pas, on lance la
version installée, sans rien dire.

Pas de mise à jour automatique dans un dépôt git (développement) ni si
ENCEINTE_NO_UPDATE est défini.

Bibliothèque standard seulement : ce module doit marcher même si le reste du
logiciel est cassé ou trop ancien.
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPO = "titouanpichon-boop/Enceinte-logiciel-"
LATEST_URL = f"https://api.github.com/repos/{REPO}/commits/HEAD"
ZIP_URL = f"https://codeload.github.com/{REPO}/zip/HEAD"
MANAGED = ("enceinte", "tools", "assets", "system", "tests", "docs")   # dossiers remplacés en entier
REQUIREMENTS = "requirements-pc.txt"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def installed_version(root: Path) -> str | None:
    try:
        v = (Path(root) / "VERSION").read_text("ascii").strip()
        return v if SHA_RE.match(v) else None
    except OSError:
        return None


def can_update(root: Path) -> bool:
    return not (Path(root) / ".git").exists() and not os.environ.get("ENCEINTE_NO_UPDATE")


def _get(url: str, timeout: float, accept: str | None = None) -> bytes:
    headers = {"User-Agent": "enceinte-simulation"}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def latest_version(timeout: float = 4.0) -> str | None:
    """Numéro (commit) de la dernière version sur GitHub, ou None (hors ligne…)."""
    try:
        sha = _get(LATEST_URL, timeout, "application/vnd.github.sha").decode("ascii").strip()
    except (OSError, ValueError):
        return None
    return sha if SHA_RE.match(sha) else None


def update_available(root: Path) -> tuple[bool, str | None]:
    latest = latest_version()
    return bool(latest and latest != installed_version(root)), latest


def _digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _same(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def apply_zip(zip_path: Path, root: Path) -> str:
    """Remplace le logiciel de « root » par le contenu de l'archive GitHub.
    Les fichiers sont réécrits sur place (Windows interdit de renommer un
    dossier ouvert). Renvoie le numéro de version installé."""
    root = Path(root)
    with zipfile.ZipFile(zip_path) as z:
        sha = z.comment.decode("ascii", "ignore").strip()
        with tempfile.TemporaryDirectory(prefix="enceinte-maj-") as tmp:
            tmp = Path(tmp)
            for info in z.infolist():   # chemins sûrs uniquement
                name = info.filename
                if name.startswith("/") or ".." in Path(name).parts:
                    raise ValueError(f"archive suspecte : {name}")
            z.extractall(tmp)
            tops = [p for p in tmp.iterdir() if p.is_dir()]
            if len(tops) != 1 or not (tops[0] / "enceinte").is_dir():
                raise ValueError("archive inattendue")
            new = tops[0]
            new_files = {p.relative_to(new) for p in new.rglob("*") if p.is_file()}
            for rel in sorted(new_files):
                dest = root / rel
                if dest.is_file() and _same(new / rel, dest):
                    continue   # inchangé : on n'y touche pas (fichier peut-être ouvert)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(new / rel, dest)
            # fichiers disparus de la nouvelle version (dans nos dossiers seulement)
            for top in MANAGED:
                for p in sorted((root / top).rglob("*"), reverse=True) if (root / top).is_dir() else []:
                    rel = p.relative_to(root)
                    if "__pycache__" in rel.parts:
                        continue
                    try:
                        if p.is_file() and rel not in new_files:
                            p.unlink()
                        elif p.is_dir() and not any(p.iterdir()):
                            p.rmdir()
                    except OSError:
                        pass   # fichier ouvert (Windows) : tant pis, il est inutilisé
    if not SHA_RE.match(sha):
        sha = "0" * 40   # inconnu : on reprendra la dernière version au prochain lancement
    (root / "VERSION").write_text(sha + "\n", "ascii")
    return sha


def install_requirements(root: Path, python: str | None = None) -> bool:
    req = Path(root) / REQUIREMENTS
    if not req.is_file():
        return True
    exe = python or sys.executable
    if exe.lower().endswith("pythonw.exe"):   # pip a besoin d'une console : python.exe à côté
        cand = Path(exe).with_name("python.exe")
        exe = str(cand) if cand.exists() else exe
    r = subprocess.run([exe, "-m", "pip", "install", "--disable-pip-version-check", "--quiet",
                        "-r", str(req)], capture_output=True, creationflags=NO_WINDOW)
    return r.returncode == 0


DEFAULT_ZIP_SIZE = 4_500_000   # GitHub n'annonce pas la taille : estimation
SIZE_FILE = ".taille-archive"   # taille du dernier téléchargement (meilleure estimation)


def _download(url: str, on_progress, expected: int, timeout: float = 60) -> bytes:
    """Téléchargement par morceaux ; on_progress(fraction 0..1, estimée si la
    taille n'est pas annoncée)."""
    req = urllib.request.Request(url, headers={"User-Agent": "enceinte-simulation"})
    chunks, got = [], 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or 0) or expected
        while True:
            block = resp.read(64 * 1024)
            if not block:
                break
            chunks.append(block)
            got += len(block)
            on_progress(min(0.97, got / max(total, 1)))
    return b"".join(chunks)


last_error: str | None = None   # raison du dernier échec, en clair


def _say(progress, text, frac):
    if progress:
        try:
            progress(text, frac)
        except TypeError:      # ancien appel : progress(texte)
            progress(text)


def _explain(e: BaseException) -> str:
    if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32):
        return "fichier du logiciel encore utilisé"
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "pas de connexion à GitHub"
    return str(e) or type(e).__name__


def download(dest: Path, root: Path, progress=None, share: float = 0.95,
             sha: str | None = None) -> bool:
    """Télécharge la dernière version (ou la version « sha », précisément :
    juste après une publication, l'archive « HEAD » de GitHub peut être
    encore l'ancienne) dans le fichier « dest » (progression de 0 à share).
    False en cas d'échec (raison dans last_error)."""
    global last_error
    try:
        expected = int((Path(root) / SIZE_FILE).read_text().strip())
    except (OSError, ValueError):
        expected = DEFAULT_ZIP_SIZE
    _say(progress, "Téléchargement…", 0.0)
    try:
        data = _get_zip(lambda f: _say(progress, "Téléchargement…", share * f), expected,
                        sha if sha and SHA_RE.match(sha) else None)
        zipfile.ZipFile(io.BytesIO(data)).testzip()
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(data)
    except (OSError, zipfile.BadZipFile) as e:
        last_error = _explain(e)
        return False
    try:
        (Path(root) / SIZE_FILE).write_text(str(len(data)))
    except OSError:
        pass
    return True


def install(zip_path: Path, root: Path, progress=None, start: float = 0.0,
            tries: int = 20) -> str | None:
    """Installe une archive déjà téléchargée. Réessaie quelques secondes si un
    fichier est encore ouvert (Windows, juste après la fermeture de l'écran).
    Renvoie le numéro de version, ou None (raison dans last_error)."""
    global last_error
    root = Path(root)
    before = _digest(root / REQUIREMENTS)
    _say(progress, "Installation…", max(start, 0.0))
    for i in range(tries):
        try:
            sha = apply_zip(zip_path, root)
            break
        except PermissionError as e:   # fichier encore ouvert : on attend un peu
            last_error = _explain(e)
            time.sleep(0.5)
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            last_error = _explain(e)
            return None
    else:
        return None
    if _digest(root / REQUIREMENTS) != before:
        _say(progress, "Mise à jour des modules Python…", max(start, 0.9))
        install_requirements(root)
    _say(progress, "Terminé", 1.0)
    return sha


def update(root: Path, progress=None) -> str | None:
    """Télécharge et installe la dernière version (au lancement, avant que le
    logiciel n'ouvre ses fichiers). Renvoie son numéro, ou None en cas
    d'échec (la version installée reste utilisable).

    progress(texte, fraction) : fraction de 0 à 1, pour une barre de progression."""
    latest = latest_version()
    with tempfile.TemporaryDirectory(prefix="enceinte-zip-") as tmp:
        zp = Path(tmp) / "logiciel.zip"
        if not download(zp, root, progress, share=0.80, sha=latest):
            return None
        return install(zp, root, progress, start=0.82)


def _get_zip(on_progress, expected: int, sha: str | None = None) -> bytes:
    url = f"https://codeload.github.com/{REPO}/zip/{sha}" if sha else ZIP_URL
    return _download(url, on_progress, expected)


def wait_process_exit(pid: int, timeout: float = 20.0) -> None:
    """Attend la fin d'un processus (l'ancienne fenêtre) : sous Windows, ses
    fichiers ne sont libérés qu'à ce moment-là."""
    end = time.monotonic() + timeout
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x00100000, False, int(pid))   # SYNCHRONIZE
            if h:
                k32.WaitForSingleObject(h, int(timeout * 1000))
                k32.CloseHandle(h)
            time.sleep(0.3)
            return
        except Exception:
            pass
    while time.monotonic() < end:
        try:
            os.kill(int(pid), 0)
        except (OSError, ValueError):
            return
        time.sleep(0.2)


class Splash:
    """Petite fenêtre « Mise à jour… » (pygame), si possible."""

    def __init__(self):
        self.ok = False
        try:
            os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
            import pygame
            pygame.display.init()
            pygame.font.init()
            pygame.display.set_caption("Enceinte — mise à jour")
            self.pg = pygame
            self.win = pygame.display.set_mode((460, 130))
            self.font = pygame.font.Font(None, 30)
            self.ok = True
        except Exception:
            pass

    def __call__(self, text: str, frac: float | None = None) -> None:
        if not self.ok:
            print(text if frac is None else f"{text} {int(frac * 100)} %", flush=True)
            return
        pg = self.pg
        pg.event.pump()
        self.win.fill((24, 24, 28))
        title = self.font.render("Mise à jour de l'enceinte", True, (240, 240, 240))
        sub = self.font.render(text, True, (170, 170, 180))
        self.win.blit(title, (24, 22))
        self.win.blit(sub, (24, 56))
        if frac is not None:   # barre de progression
            bar = pg.Rect(24, 96, 412, 10)
            pg.draw.rect(self.win, (58, 58, 66), bar, border_radius=5)
            fill = bar.copy()
            fill.width = max(10, int(bar.width * max(0.0, min(1.0, frac))))
            pg.draw.rect(self.win, (216, 40, 58), fill, border_radius=5)
            pct = self.font.render(f"{int(frac * 100)} %", True, (170, 170, 180))
            self.win.blit(pct, (436 - pct.get_width(), 56))
        pg.display.flip()

    def close(self) -> None:
        if self.ok:
            self.pg.display.quit()
