"""Scène « Vidéo » : une vidéo choisie, en boucle, dans le carré.

Le décodage est fait par ffmpeg dans un processus séparé, qui envoie des
images brutes RGB déjà recadrées à la taille du carré. Un fil lit ces images
au rythme de la vidéo ; la boucle d'affichage reprend la plus récente. Le
tube se remplit vite : ffmpeg attend alors qu'on lise, et ne consomme donc
pas plus de processeur que nécessaire. ffmpeg est arrêté quand la scène
n'est plus affichée.
"""
from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

import pygame

from ... import videos
from .. import fonts
from .base import Scene


class VideoStream:
    """Lecture en boucle d'un fichier vidéo, images RGB size × size."""

    def __init__(self, path: Path, size: int, pos: int = 50, content=None):
        self.path, self.size, self.pos, self.content = Path(path), size, pos, content
        self._frame: bytes | None = None
        self._seq = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self.error: str | None = None
        self._thread = threading.Thread(target=self._run, name="video", daemon=True)
        self._thread.start()

    def _command(self) -> tuple[list[str], float, int]:
        info = videos.probe(self.path)
        side, x, y, out = videos.crop_box(info["width"], info["height"], self.size, self.pos,
                                         self.content)
        fps = info["fps"] if 0 < info["fps"] <= 60 else 30.0
        vf = f"crop={side}:{side}:{x}:{y}"
        if out != side:
            vf += f",scale={out}:{out}:flags=bilinear"
        if out != self.size:   # vidéo plus petite que le carré : agrandie
            vf += f",scale={self.size}:{self.size}:flags=bilinear"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "2",
               "-stream_loop", "-1", "-i", str(self.path), "-an",
               "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
        return cmd, fps, self.size

    def _run(self) -> None:
        try:
            cmd, fps, S = self._command()
            frame_bytes = S * S * 3
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, bufsize=0)
            pipe = self._proc.stdout
            period = 1.0 / fps
            t_next = time.monotonic()
            while not self._stop.is_set():
                buf = bytearray(frame_bytes)
                view, got = memoryview(buf), 0
                while got < frame_bytes:
                    n = pipe.readinto(view[got:])   # type: ignore[union-attr]
                    if not n:
                        raise EOFError("lecture interrompue")
                    got += n
                with self._lock:
                    self._frame = bytes(buf)
                    self._seq += 1
                t_next += period
                delay = t_next - time.monotonic()
                if delay > 0:
                    self._stop.wait(delay)
                elif delay < -0.5:          # trop en retard : on ne rattrape pas
                    t_next = time.monotonic()
        except Exception as e:
            if not self._stop.is_set():
                self.error = str(e) or type(e).__name__
        finally:
            self._kill()

    def _kill(self) -> None:
        p = self._proc
        if p and p.poll() is None:
            p.kill()
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                pass

    def latest(self) -> tuple[int, bytes | None]:
        with self._lock:
            return self._seq, self._frame

    def close(self) -> None:
        self._stop.set()
        self._kill()
        self._thread.join(2)


class VideoScene(Scene):
    def __init__(self, size: int, library: videos.Library | None = None):
        super().__init__(size)
        self.library = library or videos.Library(size=size)
        self.video_id: str | None = None
        self.pos = 50
        self._path: Path | None = None
        self._stream: VideoStream | None = None
        self._seq = 0
        self._surf = pygame.Surface((size, size))
        self._surf.fill((0, 0, 0))
        self._checked = 0.0
        self._message: str | None = None
        self._drawn_message = False
        self._ffmpeg = videos.ffmpeg_available()

    # -- choix de la vidéo ---------------------------------------------------
    def configure(self, video_id: str | None, pos: int) -> None:
        if video_id != self.video_id or pos != self.pos:
            if video_id != self.video_id:
                self._surf.fill((0, 0, 0))   # pas d'image de l'ancienne vidéo
            self.video_id, self.pos = video_id, pos
            self._checked = 0.0
            self._restart()

    @property
    def available(self) -> bool:
        """Une vidéo prête est choisie (vérifié au plus toutes les 2 s)."""
        now = time.monotonic()
        if now - self._checked > 2.0:
            self._checked = now
            path = self.library.video_path(self.video_id) if self.video_id else None
            if path != self._path:
                self._path = path
                self._restart()
        return self._path is not None and self._ffmpeg

    def _restart(self) -> None:
        was_playing = self._stream is not None
        self.stop()
        if was_playing:
            self._start()

    def _start(self) -> None:
        if self._stream is None and self._path is not None:
            meta = self.library.get(self.video_id) or {}
            self._stream = VideoStream(self._path, self.size, self.pos, meta.get("content"))
            self._seq = 0

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None

    # -- scène ---------------------------------------------------------------
    def enter(self) -> None:
        self.available   # noqa: B018 (met à jour le chemin)
        self._start()
        self._drawn_message = False

    def leave(self) -> None:
        self.stop()

    def update(self, now, dt: float) -> bool:
        s = self._stream
        if s is None:
            if not self._drawn_message:
                self._drawn_message = True
                self._message = "Aucune vidéo"
                return True
            return False
        if s.error:
            self._message = "Vidéo illisible"
            self.stop()
            self._drawn_message = False
            return False
        seq, frame = s.latest()
        if seq == self._seq or frame is None:
            return False
        self._seq = seq
        self._message = None
        img = pygame.image.frombuffer(frame, (self.size, self.size), "RGB")
        self._surf.blit(img, (0, 0))
        return True

    def draw(self, surf: pygame.Surface) -> None:
        if self._message and self._stream is None:
            S = self.size
            surf.fill((14, 14, 16))
            txt = fonts.get("bold", int(S * 0.045)).render(self._message, True, (235, 235, 238))
            txt.set_alpha(190)
            surf.blit(txt, txt.get_rect(center=(S / 2, S / 2)))
            return
        surf.blit(self._surf, (0, 0))
