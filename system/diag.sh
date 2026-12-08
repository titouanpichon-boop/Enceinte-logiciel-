#!/usr/bin/env bash
# Diagnostic de l'enceinte : sudo ./system/diag.sh > diag.txt
# (à envoyer en cas de souci ; ne contient ni mot de passe ni clé Wi-Fi)
sec() { printf '\n===== %s =====\n' "$*"; }

sec "Système"
cat /proc/device-tree/model 2>/dev/null; echo
grep PRETTY_NAME /etc/os-release
uname -r
uptime
free -m
vcgencmd measure_temp 2>/dev/null
vcgencmd get_throttled 2>/dev/null

sec "Services"
for s in bluetooth enceinte-bluealsa enceinte-aplay enceinte-bt-agent enceinte-display enceinte-remote avahi-daemon; do
  printf '%-22s %s\n' "$s" "$(systemctl is-active "$s")"
done

sec "Démarrage (config.txt, bloc enceinte)"
B=/boot/firmware; [ -f $B/config.txt ] || B=/boot
sed -n '/# >>> enceinte/,/# <<< enceinte/p' $B/config.txt
cat $B/cmdline.txt

sec "Écran"
ls -l /dev/dri 2>/dev/null
for c in /sys/class/drm/card*-*; do
  [ -e "$c/status" ] && echo "$(basename "$c") : $(cat "$c/status") $(head -n1 "$c/modes" 2>/dev/null)"
done
command -v kmsprint >/dev/null && kmsprint 2>&1 | head -20
ls /sys/class/backlight 2>/dev/null

sec "Audio"
aplay -l 2>&1
cat /proc/asound/cards

sec "Bluetooth"
rfkill list bluetooth 2>&1
bluetoothctl show 2>&1 | head -25
bluetoothctl devices Paired 2>/dev/null || bluetoothctl paired-devices 2>&1

sec "Réseau"
hostname; hostnamectl --pretty 2>/dev/null
ip -brief addr
timedatectl | grep -E 'Local time|synchronized|Time zone'

sec "Réglages"
cat /var/lib/enceinte/config.json 2>/dev/null; echo

sec "Vidéos"
ffmpeg -version 2>&1 | head -1
ls -l /var/lib/enceinte/videos 2>&1 | head -30
df -h /var/lib/enceinte | tail -1
for f in /var/lib/enceinte/videos/*.json; do [ -f "$f" ] && { cat "$f"; echo; }; done

for s in enceinte-display enceinte-remote enceinte-bt-agent enceinte-bluealsa enceinte-aplay; do
  sec "Journal $s"
  journalctl -u "$s" -b --no-pager -n 30 2>&1
done
