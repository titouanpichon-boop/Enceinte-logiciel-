"""Rétroéclairage matériel, s'il existe (/sys/class/backlight).

Les écrans Waveshare 7" HDMI règlent en général leur rétroéclairage avec un
bouton ou un potentiomètre : aucun pilote n'apparaît alors, et l'application
assombrit l'image par logiciel. Si un pilote est présent (écran DSI, carte
compatible), il est utilisé. La règle udev installée rend le fichier
« brightness » accessible au groupe video.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path("/sys/class/backlight")


class Backlight:
    def __init__(self, root: Path = ROOT):
        self.path: Path | None = None
        self.max = 0
        try:
            for dev in sorted(root.iterdir()):
                b, m = dev / "brightness", dev / "max_brightness"
                if b.exists() and m.exists():
                    self.max = int(m.read_text().strip())
                    if self.max > 0:
                        self.path = b
                        break
        except OSError:
            self.path = None

    @property
    def available(self) -> bool:
        return self.path is not None

    def set(self, percent: int) -> bool:
        """Applique un pourcentage (5–100). Renvoie False en cas d'échec."""
        if not self.path:
            return False
        value = max(1, round(self.max * max(5, min(100, percent)) / 100))
        try:
            self.path.write_text(str(value))
            return True
        except OSError:
            return False
