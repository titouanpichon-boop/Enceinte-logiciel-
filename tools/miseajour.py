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
import os
import re
import shutil
import subprocess
import sys
import tempfile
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


def update(root: Path, progress=None) -> str | None:
    """Télécharge et installe la dernière version. Renvoie son numéro, ou None
    en cas d'échec (la version installée reste utilisable)."""
    root = Path(root)
    say = progress or (lambda text: None)
    before = _digest(root / REQUIREMENTS)
    say("Téléchargement de la nouvelle version…")
    try:
        data = _get(ZIP_URL, timeout=60)
    except OSError:
        return None
    with tempfile.TemporaryDirectory(prefix="enceinte-zip-") as tmp:
        zp = Path(tmp) / "logiciel.zip"
        zp.write_bytes(data)
        say("Installation…")
        try:
            sha = apply_zip(zp, root)
        except (OSError, ValueError, zipfile.BadZipFile):
            return None
    if _digest(root / REQUIREMENTS) != before:
        say("Mise à jour des modules Python…")
        install_requirements(root)
    return sha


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

    def __call__(self, text: str) -> None:
        if not self.ok:
            print(text, flush=True)
            return
        pg = self.pg
        pg.event.pump()
        self.win.fill((24, 24, 28))
        title = self.font.render("Mise à jour de l'enceinte", True, (240, 240, 240))
        sub = self.font.render(text, True, (170, 170, 180))
        self.win.blit(title, (24, 30))
        self.win.blit(sub, (24, 72))
        pg.display.flip()

    def close(self) -> None:
        if self.ok:
            self.pg.display.quit()
