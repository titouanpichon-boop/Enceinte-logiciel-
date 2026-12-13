"""Application d'écran plein écran (pygame / SDL2).

Sur le Pi : SDL_VIDEODRIVER=kmsdrm (posé par le service systemd), pas de
serveur X, curseur masqué. Sur PC : `python3 -m enceinte.display --dev`
ouvre une fenêtre 600 × 1024 (écran en hauteur) avec le faux lecteur.

Touches de développement : Espace lecture/pause · N morceau suivant ·
S arrêt · M mode suivant · V vidéo · L paroles oui/non · +/- luminosité ·
Échap/Q quitter.
Appui (tactile ou clic) sur l'écran : mode suivant.

La télécommande (service web séparé) pilote l'écran par un socket Unix, ou
une connexion TCP locale sous Windows (voir enceinte/control.py) ; les
changements sont appliqués dans la boucle.
"""
from __future__ import annotations

import argparse
import os
import signal
import time
import zlib
from datetime import datetime, timedelta

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from .. import modes, timeutil  # noqa: E402
from ..config import Config, cache_dir, screen_rotation  # noqa: E402
from ..control import socket_path  # noqa: E402
from ..media.model import NullPlayer  # noqa: E402
from ..media.service import MediaService  # noqa: E402
from ..videos import Library  # noqa: E402
from . import fonts  # noqa: E402
from .backlight import Backlight  # noqa: E402
from .control_server import ControlServer  # noqa: E402
from .fader import Fader  # noqa: E402
from .scenes.clock import ClockScene  # noqa: E402
from .scenes.idle import IdleScene  # noqa: E402
from .scenes.music import MusicScene  # noqa: E402
from .scenes.tileclock import TileClockScene  # noqa: E402
from .scenes.video import VideoScene  # noqa: E402

FPS = 30
TOAST_S = 1.6
TAP_DEBOUNCE_S = 0.5
SAVE_DELAY_S = 1.5   # regroupe les écritures sur la carte SD (curseur de luminosité…)
REMOTE_KEYS = {"mode", "lyrics", "brightness", "auto_delay_s", "tile_color", "bg_color",
               "video", "video_pos", "auto_idle", "video_clock", "clock_style", "clock_24h", "saved_colors"}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Écran de l'enceinte")
    p.add_argument("--dev", action="store_true", help="fenêtre 600×1024 et faux lecteur")
    p.add_argument("--size", default="600x1024", help="taille de l'écran simulé en --dev")
    p.add_argument("--player", choices=["fake", "bluez", "none"], default=None,
                   help="source des métadonnées (défaut : fake en --dev, bluez sinon)")
    p.add_argument("--online", action="store_true",
                   help="avec le faux lecteur : pochettes et paroles en ligne")
    p.add_argument("--time", default=None, help="heure simulée HH:MM (dev)")
    p.add_argument("--speed", type=float, default=1.0, help="accélère le temps simulé (dev)")
    p.add_argument("--config", default=None, help="chemin du fichier de réglages")
    p.add_argument("--socket", default=None, help="socket de commande (télécommande)")
    p.add_argument("--videos", default=None, help="dossier des vidéos")
    p.add_argument("--debug", action="store_true", help="affiche le temps de rendu")
    return p.parse_args(argv)


class SimClock:
    """Horloge réelle, ou simulée (départ choisi, vitesse réglable) en dev."""

    def __init__(self, tz: str, start: str | None, speed: float):
        self.tz, self.speed = tz, speed
        self.t0 = time.monotonic()
        if start:
            h, m = (int(x) for x in start.split(":")[:2])
            base = timeutil.now(tz)
            self.start = base.replace(hour=h, minute=m, second=0, microsecond=0)
        elif speed != 1.0:
            self.start = timeutil.now(tz)
        else:
            self.start = None

    def now(self) -> datetime:
        if self.start is None:
            return timeutil.now(self.tz)
        return self.start + timedelta(seconds=(time.monotonic() - self.t0) * self.speed)


def make_media(args, kind: str, config_path=None) -> tuple[object, MediaService]:
    from ..media.covers import ItunesCovers
    from ..media.lyrics import LrclibClient
    from ..media.spotify import AutoPlayer, SourceLyrics, SpotifyPlayer, TokenStore, token_path

    cache = cache_dir()
    online_lyrics = LrclibClient(cache / "lyrics")
    online_covers = ItunesCovers(cache / "covers")
    # compte Spotify : pris en compte dès qu'il est lié (télécommande)
    spotify = SpotifyPlayer(TokenStore(token_path(config_path))) if config_path else None
    if kind == "fake":
        from ..media.fake_player import FakeLyrics, FakePlayer

        fake = FakePlayer()
        fake_lyrics = online_lyrics if args.online else FakeLyrics()
        covers = online_covers if args.online else None
        if spotify is None:
            return fake, MediaService(fake, fake_lyrics, covers)
        player = AutoPlayer(spotify, fake)
        # morceaux Spotify : pochette fournie par Spotify, paroles en ligne
        return player, MediaService(player, SourceLyrics(player, online_lyrics, fake_lyrics),
                                    covers)
    if kind == "bluez":
        try:
            from ..media.bluez import BluezPlayer  # étape 4
            player = BluezPlayer()
        except Exception as e:  # pas encore disponible / pas de D-Bus
            print(f"BlueZ indisponible ({e}) : aucune source de lecture", flush=True)
            player = NullPlayer()
        if spotify is not None:   # Bluetooth prioritaire, Spotify sinon
            player = AutoPlayer(spotify, player, prefer_other=True)
    else:
        player = NullPlayer()
    return player, MediaService(player, online_lyrics, online_covers)


def open_screen(dev: bool, size: str) -> tuple[pygame.Surface, float]:
    """Ouvre l'écran. En --dev : fenêtre de la taille de l'écran simulé,
    réduite (échelle < 1) si le bureau du PC n'est pas assez grand."""
    pygame.display.init()
    pygame.font.init()
    if dev:
        w, h = (int(v) for v in size.lower().split("x"))
        scale = 1.0
        try:
            dw, dh = pygame.display.get_desktop_sizes()[0]
            scale = min(1.0, (dh - 110) / h, (dw - 40) / w)   # barre des tâches, titre
        except (pygame.error, IndexError, AttributeError):
            pass
        pygame.display.set_caption("Enceinte — simulation")
        win = pygame.display.set_mode((max(1, round(w * scale)), max(1, round(h * scale))))
        return win, scale
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.mouse.set_visible(False)
    return screen, 1.0


class DisplayApp:
    def __init__(self, args):
        self.args = args
        self.cfg = Config(args.config)
        self.screen, self.scale = open_screen(args.dev, args.size)
        if args.dev:   # simulation : l'image a déjà le format voulu
            self.rotation = 0
            W, H = (int(v) for v in args.size.lower().split("x"))
        else:          # écran 1024 × 600 posé en hauteur : image tournée
            sw, sh = self.screen.get_size()
            self.rotation = screen_rotation(self.cfg.data, sw, sh)
            W, H = (sh, sw) if self.rotation in (90, 270) else (sw, sh)
        self.w, self.h = W, H
        self.size = W   # unité de mise en page (largeur)
        S = W
        self.canvas = pygame.Surface((W, H))
        self.dim = pygame.Surface((W, H))
        self.clock_src = SimClock(self.cfg["timezone"], args.time, args.speed)
        kind = args.player or ("fake" if args.dev else "bluez")
        self.player, self.media = make_media(args, kind, self.cfg.path)
        self.ctrl = modes.ModeController(self.cfg["auto_delay_s"])
        self.scenes = {
            modes.CLOCK: self._make_clock(),
            modes.MUSIC: MusicScene(S, H),
            modes.IDLE: IdleScene(S, H),
            modes.VIDEO: VideoScene(S, Library(args.videos, size=S, height=H), height=H),
        }
        self.video_scene.configure(self.cfg["video"], self.cfg["video_pos"])
        self.video_scene.set_clock(self.cfg["video_clock"])
        self.scenes[modes.CLOCK].prepare(self.clock_src.now().hour)
        self.current: str | None = None
        self.fader = Fader(W, H)
        self.toast: tuple[pygame.Surface, float] | None = None
        self.running = True
        self._save_at: float | None = None
        self._last_tap = 0.0
        self._cover_id: tuple[int, str] = (0, "")
        self.control = ControlServer(args.socket or socket_path())
        self.control.start()
        # rétroéclairage matériel s'il existe (jamais en simulation)
        self.backlight = Backlight() if not args.dev else None
        self._hw_brightness = None
        self._apply_backlight()

    def _make_clock(self):
        """Écran de l'heure selon le réglage : « 03:42 » animé, ou « 3 » seul."""
        c = self.cfg
        if c["clock_style"] == "hhmm":
            return TileClockScene(self.w, c["tile_color"], c["bg_color"], height=self.h,
                                  use_24h=c["clock_24h"])
        return ClockScene(self.w, c["tile_color"], c["bg_color"], height=self.h)

    @property
    def video_scene(self) -> VideoScene:
        return self.scenes[modes.VIDEO]

    # -- commandes (appui écran, clavier ; télécommande à l'étape 3) --------
    def set_mode(self, mode: str) -> None:
        self.cfg.update(mode=mode)
        self.show_toast(modes.LABELS[self.cfg["mode"]])

    def apply_changes(self, changes: dict) -> None:
        """Changements venus de la télécommande (validés par Config)."""
        unknown = set(changes) - REMOTE_KEYS
        if unknown:
            raise ValueError(f"réglage non modifiable : {', '.join(sorted(unknown))}")
        if "mode" in changes and changes["mode"] not in modes.MODES:
            raise ValueError(f"mode inconnu : {changes['mode']!r}")
        before = dict(self.cfg.data)
        self.cfg.update(persist=False, **changes)
        self._save_at = time.monotonic() + SAVE_DELAY_S
        after = self.cfg.data
        if after["mode"] != before["mode"]:
            self.show_toast(modes.LABELS[after["mode"]])
        if after["clock_style"] != before["clock_style"]:
            self.scenes[modes.CLOCK] = self._make_clock()
            self.scenes[modes.CLOCK].prepare(self.clock_src.now().hour)
            if self.current == modes.CLOCK:
                self.fader.start(self.canvas)
                self.scenes[modes.CLOCK].enter()
            self._force = True
        elif (after["tile_color"], after["bg_color"]) != (before["tile_color"], before["bg_color"]):
            self.scenes[modes.CLOCK].set_colors(after["tile_color"], after["bg_color"])
        if after["clock_24h"] != before["clock_24h"] and hasattr(self.scenes[modes.CLOCK], "set_24h"):
            self.scenes[modes.CLOCK].set_24h(after["clock_24h"])
            self._force = True
        if (after["video"], after["video_pos"]) != (before["video"], before["video_pos"]):
            self.video_scene.configure(after["video"], after["video_pos"])
        if after["video_clock"] != before["video_clock"]:
            self.video_scene.set_clock(after["video_clock"])
            self._force = True
        if after["brightness"] != before["brightness"]:
            self._apply_backlight()
            self._force = True

    def _apply_backlight(self) -> None:
        b = self.cfg["brightness"]
        if self.backlight and self.backlight.available and b != self._hw_brightness:
            if self.backlight.set(b):
                self._hw_brightness = b
            else:
                self.backlight = None   # pas les droits : repli logiciel

    @property
    def software_dim(self) -> bool:
        return not (self.backlight and self.backlight.available)

    def state(self, snap) -> dict:
        cfg = self.cfg.data
        now = self.clock_src.now()
        out = {k: cfg[k] for k in sorted(REMOTE_KEYS)}
        out.update(scene=self.current, time=timeutil.short_label(now.hour, now.minute),
                   display=True, player=None)
        st = snap.state
        if st.has_track:
            t = st.track
            if snap.cover is not None and self._cover_id[0] != id(snap.cover):
                self._cover_id = (id(snap.cover), f"{zlib.crc32(snap.cover):08x}")
            out["player"] = {
                "status": st.status, "title": t.title, "artist": t.artist, "album": t.album,
                "duration_ms": t.duration_ms, "position_ms": st.position_at(),
                "has_lyrics": snap.lyrics is not None,
                "cover": self._cover_id[1] if snap.cover is not None else None,
                "source": getattr(self.player, "source", None),
            }
        return out

    def show_toast(self, label: str) -> None:
        S = self.size
        font = fonts.get("bold", int(S * 0.034))
        txt = font.render(label, True, (255, 255, 255))
        pad_x, pad_y = int(S * 0.035), int(S * 0.014)
        pill = pygame.Surface((txt.get_width() + 2 * pad_x, txt.get_height() + 2 * pad_y),
                              pygame.SRCALPHA)
        pygame.draw.rect(pill, (0, 0, 0, 150), pill.get_rect(), border_radius=pill.get_height() // 2)
        pill.blit(txt, (pad_x, pad_y))
        self.toast = (pill, time.monotonic())

    def handle_events(self) -> None:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.running = False
            elif ev.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                # un toucher produit aussi un clic simulé (ev.touch) : un seul compte,
                # et un délai évite les doubles appuis
                if ev.type == pygame.MOUSEBUTTONDOWN and getattr(ev, "touch", False):
                    continue
                now = time.monotonic()
                if now - self._last_tap >= TAP_DEBOUNCE_S:
                    self._last_tap = now
                    self.set_mode(modes.next_mode(self.cfg["mode"], self.video_scene.available))
            elif ev.type == pygame.KEYDOWN:
                k = ev.key
                if k in (pygame.K_ESCAPE, pygame.K_q):
                    self.running = False
                elif k == pygame.K_m:
                    self.set_mode(modes.next_mode(self.cfg["mode"], self.video_scene.available))
                elif k == pygame.K_v:
                    self.set_mode(modes.VIDEO)
                elif k == pygame.K_l:
                    self.cfg.update(lyrics=not self.cfg["lyrics"])
                    self.show_toast("Paroles " + ("oui" if self.cfg["lyrics"] else "non"))
                elif k in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
                    self.cfg.update(brightness=self.cfg["brightness"] + 10)
                    self._apply_backlight()
                    self.show_toast(f"Luminosité {self.cfg['brightness']} %")
                elif k in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    self.cfg.update(brightness=self.cfg["brightness"] - 10)
                    self._apply_backlight()
                    self.show_toast(f"Luminosité {self.cfg['brightness']} %")
                elif hasattr(self.player, "toggle"):
                    if k == pygame.K_SPACE:
                        self.player.toggle()
                    elif k == pygame.K_n:
                        self.player.next()
                    elif k == pygame.K_s:
                        self.player.stop()

    # -- boucle --------------------------------------------------------------
    def step(self, dt: float) -> bool:
        """Une image : choisit la scène, l'anime, dessine si besoin."""
        replies = []
        for changes, done, box in self.control.pending():
            try:
                self.apply_changes(changes)
            except (ValueError, TypeError) as e:
                box["error"] = str(e)
            replies.append(done)
        if self._save_at is not None and time.monotonic() >= self._save_at:
            self._save_at = None
            self.cfg.save()
        try:
            return self._step(dt)
        finally:
            for done in replies:
                done.set()

    def _step(self, dt: float) -> bool:
        snap = self.media.poll()
        self.ctrl.auto_delay_s = self.cfg["auto_delay_s"]
        target = self.ctrl.scene(self.cfg["mode"], snap.state, time.monotonic(),
                                 idle=self.cfg["auto_idle"], video=self.video_scene.available)
        music = self.scenes[modes.MUSIC]
        music.set_media(snap, self.cfg["lyrics"])

        force, self._force = getattr(self, "_force", False), False
        if target != self.current:
            if self.current is not None:
                self.fader.start(self.canvas)
                self.scenes[self.current].leave()
            self.current = target
            self.scenes[target].enter()
            force = True
        elif target == modes.MUSIC and music.wants_fade:
            self.fader.start(self.canvas)   # nouveau morceau : fondu enchaîné
            force = True
        music.wants_fade = False

        self.control.publish(self.state(snap), snap.cover)
        scene = self.scenes[target]
        dirty = scene.update(self.clock_src.now(), dt) or force
        toast_on = self.toast is not None
        if toast_on and time.monotonic() - self.toast[1] > TOAST_S:
            self.toast = None
            dirty = True
        if not (dirty or self.fader.active or toast_on):
            return False

        scene.draw(self.canvas)
        self.fader.apply(self.canvas)
        if self.toast:
            pill, t0 = self.toast
            age = time.monotonic() - t0
            pill.set_alpha(int(255 * min(1.0, (TOAST_S - age) / 0.3)))
            self.canvas.blit(pill, pill.get_rect(midtop=(self.w // 2, int(self.size * 0.04))))
        b = self.cfg["brightness"]
        if b < 100 and self.software_dim:   # pas de rétroéclairage pilotable
            self.dim.set_alpha(int(255 * (1 - b / 100)))
            self.canvas.blit(self.dim, (0, 0))
        self.present()
        return True

    def present(self) -> None:
        """Envoie l'image à l'écran : tournée (écran posé en hauteur) ou
        réduite (fenêtre de simulation sur un petit écran de PC)."""
        if self.rotation:
            # écran tourné de N° dans le sens horaire : image tournée d'autant
            # dans l'autre sens (pygame tourne dans le sens antihoraire)
            self.screen.blit(pygame.transform.rotate(self.canvas, self.rotation), (0, 0))
        elif self.scale != 1.0:
            pygame.transform.smoothscale(self.canvas, self.screen.get_size(), self.screen)
        else:
            self.screen.blit(self.canvas, (0, 0))
        pygame.display.flip()

    def run(self) -> None:
        # arrêt demandé par systemd : on sort proprement (réglages enregistrés)
        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "running", False))
        self.screen.fill((0, 0, 0))
        pygame.display.flip()
        tick = pygame.time.Clock()
        last = time.monotonic()
        while self.running:
            self.handle_events()
            now = time.monotonic()
            dt, last = now - last, now
            t0 = time.perf_counter()
            drew = self.step(dt)
            if drew and self.args.debug:
                print(f"{self.current}: {1000 * (time.perf_counter() - t0):.1f} ms, "
                      f"{tick.get_fps():.0f} i/s", flush=True)
            tick.tick(FPS)
        self.close()
        pygame.quit()

    def close(self) -> None:
        if self._save_at is not None:
            self.cfg.save()
        self.control.stop()
        self.media.close()
        if hasattr(self.player, "close"):
            self.player.close()
        self.video_scene.stop()


def main(argv=None) -> None:
    DisplayApp(parse_args(argv)).run()


if __name__ == "__main__":
    main()
