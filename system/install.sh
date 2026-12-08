#!/usr/bin/env bash
# Installation de l'enceinte « Ferrofluid One » sur Raspberry Pi OS Lite
# (Bookworm 64 bits, Raspberry Pi Zero 2 W). À lancer en root depuis le dépôt :
#
#   sudo ./system/install.sh [--dac hifiberry-dac] [--name "Ferrofluid One"]
#
# Le script peut être relancé autant de fois que voulu (mise à jour du logiciel
# après un « git pull », changement de DAC…).
set -euo pipefail

DAC="hifiberry-dac"
NAME="Ferrofluid One"
HOST="enceinte"
VIDEO="HDMI-A-1:1024x600@60"
APT=1

usage() {
  cat <<USAGE
Options :
  --dac OVERLAY    overlay du DAC I2S (défaut : hifiberry-dac)
                   exemples : hifiberry-dac (PCM5102/PCM5100), hifiberry-dacplus,
                   iqaudio-dacplus, max98357a, none (ne rien changer)
  --name NOM       nom Bluetooth (défaut : « Ferrofluid One »)
  --hostname NOM   nom réseau, joignable en NOM.local (défaut : enceinte)
  --video MODE     mode HDMI forcé (défaut : $VIDEO), « none » pour la
                   détection automatique de l'écran
  --no-apt         ne pas installer de paquets (mise à jour du logiciel seule)
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dac) DAC="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --hostname) HOST="$2"; shift 2 ;;
    --video) VIDEO="$2"; shift 2 ;;
    --no-apt) APT=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "option inconnue : $1"; usage; exit 1 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || { echo "À lancer avec sudo."; exit 1; }
case "$NAME" in
  ""|*[\"\\\$\`\|\&]*) echo "Nom invalide (vide, ou avec \" \\ \$ \` | &) : $NAME"; exit 1 ;;
esac
[[ "$HOST" =~ ^[a-z0-9-]+$ ]] || { echo "Nom réseau invalide : $HOST"; exit 1; }

SRC="$(cd "$(dirname "$0")/.." && pwd)"
SYS="$SRC/system"
DEST=/opt/enceinte
step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# ------------------------------------------------------------------ paquets
if [ "$APT" = 1 ]; then
  step "Paquets"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y --no-install-recommends \
    python3 python3-pygame python3-numpy python3-flask python3-waitress \
    python3-dbus python3-gi \
    bluez bluez-alsa-utils alsa-utils avahi-daemon rfkill fonts-dejavu-core \
    ffmpeg
fi

BLUEALSA="$(command -v bluealsa || command -v bluealsad || true)"
APLAY="$(command -v bluealsa-aplay || true)"
[ -n "$BLUEALSA" ] && [ -n "$APLAY" ] || { echo "BlueALSA introuvable (paquet bluez-alsa-utils)"; exit 1; }

# ------------------------------------------------------------------ logiciel
step "Logiciel dans $DEST"
id enceinte >/dev/null 2>&1 || useradd --system --home-dir /var/lib/enceinte --no-create-home \
  --shell /usr/sbin/nologin enceinte
for g in video render input audio bluetooth; do
  getent group "$g" >/dev/null && usermod -aG "$g" enceinte
done
rm -rf "$DEST.new"
mkdir -p "$DEST.new"
cp -r "$SRC/enceinte" "$SRC/assets" "$DEST.new/"
find "$DEST.new" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$DEST"
mv "$DEST.new" "$DEST"
chown -R root:root "$DEST"
chmod -R a+rX "$DEST"

# ------------------------------------------------------------------ démarrage
step "Démarrage silencieux, écran et DAC"
BOOT=/boot/firmware
[ -f "$BOOT/config.txt" ] || BOOT=/boot
CONFIG="$BOOT/config.txt"
CMDLINE="$BOOT/cmdline.txt"
cp -n "$CONFIG" "$CONFIG.orig-enceinte" 2>/dev/null || true
cp -n "$CMDLINE" "$CMDLINE.orig-enceinte" 2>/dev/null || true

# config.txt : on retire notre ancien bloc, on désactive l'audio interne et HDMI
sed -i '/^# >>> enceinte/,/^# <<< enceinte/d' "$CONFIG"
sed -i -E 's/^dtparam=audio=on/#&  # désactivé par enceinte/' "$CONFIG"
sed -i -E 's/^(dtoverlay=vc4-kms-v3d)$/\1,noaudio/' "$CONFIG"
{
  echo "# >>> enceinte (géré par system/install.sh)"
  echo "[all]"
  echo "dtparam=audio=off"
  echo "disable_splash=1"
  grep -q '^dtoverlay=vc4-kms-v3d' "$CONFIG" || echo "dtoverlay=vc4-kms-v3d,noaudio"
  [ "$DAC" != none ] && echo "dtoverlay=$DAC"
  echo "# <<< enceinte"
} >> "$CONFIG"

# cmdline.txt (une seule ligne) : console déplacée sur tty3, pas de logo,
# pas de curseur, pas de mise en veille de la console, mode HDMI forcé
line="$(head -n1 "$CMDLINE")"
clean=""
for w in $line; do
  case "$w" in
    console=tty1) clean="$clean console=tty3" ;;
    quiet|splash|loglevel=*|logo.nologo|vt.global_cursor_default=*|consoleblank=*|video=HDMI-A-1:*) ;;
    plymouth.*) ;;
    *) clean="$clean $w" ;;
  esac
done
clean="$clean quiet loglevel=3 logo.nologo vt.global_cursor_default=0 consoleblank=0"
[ "$VIDEO" != none ] && clean="$clean video=$VIDEO"
echo "${clean# }" > "$CMDLINE"

systemctl set-default multi-user.target >/dev/null
systemctl disable getty@tty1.service >/dev/null 2>&1 || true

# ------------------------------------------------------------------ réseau, heure
step "Nom « $HOST.local », fuseau horaire"
hostnamectl set-hostname "$HOST"
hostnamectl set-hostname --pretty "$NAME"
if grep -q '^127\.0\.1\.1' /etc/hosts; then
  sed -i -E "s/^127\.0\.1\.1.*/127.0.1.1\t$HOST/" /etc/hosts
else
  printf '127.0.1.1\t%s\n' "$HOST" >> /etc/hosts
fi
timedatectl set-timezone Europe/Paris || true
systemctl enable avahi-daemon >/dev/null
if [ -d /etc/NetworkManager/conf.d ]; then
  install -m 644 "$SYS/networkmanager-wifi.conf" /etc/NetworkManager/conf.d/90-enceinte-wifi.conf
fi

# ------------------------------------------------------------------ Bluetooth, audio
step "Bluetooth « $NAME » et sortie I2S"
[ -f /etc/bluetooth/main.conf.orig ] || cp /etc/bluetooth/main.conf /etc/bluetooth/main.conf.orig 2>/dev/null || true
sed "s|@NAME@|$NAME|" "$SYS/bluetooth-main.conf" > /etc/bluetooth/main.conf
rfkill unblock bluetooth 2>/dev/null || true
install -m 644 "$SYS/asound.conf" /etc/asound.conf
install -m 644 "$SYS/90-enceinte-backlight.rules" /etc/udev/rules.d/90-enceinte-backlight.rules

# services du paquet remplacés par les nôtres (options différentes)
for s in bluealsa.service bluealsa-aplay.service bluealsad.service; do
  systemctl disable --now "$s" >/dev/null 2>&1 || true
done

# ------------------------------------------------------------------ services
step "Services"
for f in "$SYS"/systemd/*.service; do
  sed -e "s|@NAME@|$NAME|" -e "s|@BLUEALSA@|$BLUEALSA|" -e "s|@APLAY@|$APLAY|" "$f" \
    > "/etc/systemd/system/$(basename "$f")"
done
systemctl daemon-reload
systemctl enable bluetooth.service enceinte-bluealsa.service enceinte-aplay.service \
  enceinte-bt-agent.service enceinte-display.service enceinte-remote.service >/dev/null
# mise à jour sans redémarrage : on relance ce qui tourne déjà
for s in enceinte-display enceinte-remote enceinte-bt-agent; do
  systemctl is-active --quiet "$s" && systemctl restart "$s" || true
done

step "Terminé"
cat <<DONE
  DAC (overlay)   : $DAC
  Bluetooth       : « $NAME »
  Télécommande    : http://$HOST.local  (téléphone sur le même Wi-Fi)
  Écran           : ${VIDEO}

Redémarrez pour appliquer : sudo reboot
En cas de souci : sudo ./system/diag.sh
DONE
