# Enceinte « Ferrofluid One » — logiciel de l'écran

Application plein écran (Python 3 + pygame, SDL2 en KMS/DRM, sans serveur X)
pour l'écran 7" de l'enceinte Bluetooth DIY (Raspberry Pi Zero 2 W), et
télécommande installable sur le téléphone (PWA).

Sommaire : [installation sur le Pi](#installation-sur-le-raspberry-pi) ·
[appairage](#3-appairer-le-téléphone) · [télécommande](#la-télécommande) ·
[vidéos](#lécran-vidéo) · [Spotify](#spotify) ·
[dépannage](#dépannage) · [sur un PC Windows 11](#sur-un-pc-windows-11) ·
[essayer sur PC](#essayer-sur-pc)

## Avancement

| Étape | Contenu | État |
|---|---|---|
| 1 | Écran de l'heure en simulation | ✅ |
| 2 | Écran musique (avec et sans paroles), modes, faux lecteur | ✅ |
| 3 | Télécommande PWA + API REST | ✅ |
| 4 | Bluetooth, I2S, systemd, script d'installation sur le Pi | ✅ (à valider sur le Pi) |
| + | Écran vidéo : vidéo choisie depuis le téléphone, en boucle | ✅ (à valider sur le Pi) |

## Installation sur le Raspberry Pi

Matériel visé : Raspberry Pi Zero 2 W, écran Waveshare 7" HDMI 1024×600
**posé en hauteur** (affichage 600×1024)
tactile (HDMI + USB pour le tactile), DAC I2S, ampli WONDOM JAB4.

### 1. Préparer la carte SD

Avec **Raspberry Pi Imager** sur l'ordinateur :

1. Appareil : *Raspberry Pi Zero 2 W*. Système : **Raspberry Pi OS Lite
   (64-bit)** (rubrique *Raspberry Pi OS (other)*).
2. Bouton **Modifier les réglages** :
   - nom d'hôte : `enceinte` ;
   - un nom d'utilisateur et un mot de passe ;
   - le Wi-Fi de la maison (nom et mot de passe, pays FR) ;
   - fuseau horaire Europe/Paris ;
   - onglet *Services* : **activer SSH** (mot de passe).
3. Écrire la carte, la mettre dans le Pi, brancher. Le premier démarrage
   prend 2 à 3 minutes.

### 2. Installer le logiciel

Depuis l'ordinateur (même Wi-Fi), se connecter au Pi :

```bash
ssh votre-utilisateur@enceinte.local
```

Puis, sur le Pi :

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/titouanpichon-boop/Enceinte-logiciel-.git
cd Enceinte-logiciel-
sudo ./system/install.sh --dac hifiberry-dac
sudo reboot
```

L'installation prend une dizaine de minutes (téléchargement des paquets).

**Choisir `--dac`** selon la puce du DAC (écrite sur la carte) :

| DAC | Option |
|---|---|
| PCM5102A / PCM5100 (cartes « I2S DAC » génériques, HiFiBerry DAC) | `--dac hifiberry-dac` (défaut) |
| PCM5122 (HiFiBerry DAC+, cartes « DAC Pro ») | `--dac hifiberry-dacplus` |
| IQaudio DAC+ / DAC Pro | `--dac iqaudio-dacplus` |
| MAX98357A (ampli I2S intégré) | `--dac max98357a` |
| ne rien changer | `--dac none` |

Autres options : `--name "Ferrofluid One"` (nom Bluetooth),
`--hostname enceinte` (adresse `enceinte.local`), `--video none` (laisser
l'écran annoncer sa résolution), `--no-apt` (mise à jour rapide sans
paquets).

Au redémarrage : écran noir sans texte de démarrage, puis l'heure.

### 3. Appairer le téléphone

Sur l'iPhone : **Réglages → Bluetooth → Ferrofluid One**. Aucun code à
saisir. L'enceinte reste visible en permanence et le téléphone se reconnecte
ensuite tout seul. Lancer une musique : en mode Auto, l'écran passe sur le
morceau (titre, artiste, pochette et paroles trouvées en ligne).

La pochette et les paroles demandent que le Pi ait internet (Wi-Fi). Elles
sont gardées en cache : un morceau déjà écouté s'affiche aussi hors ligne.

### 4. Installer la télécommande

Le téléphone doit être **sur le même Wi-Fi que l'enceinte** (pas en 4G/5G).
Ouvrir **http://enceinte.local** dans Safari, puis Partager → Sur l'écran
d'accueil (détails dans [la télécommande](#installer-la-télécommande-comme-une-appli)).

### Mettre à jour

```bash
cd Enceinte-logiciel- && git pull && sudo ./system/install.sh --no-apt --dac hifiberry-dac
```

Les réglages (`/var/lib/enceinte/config.json`) sont conservés.

### Ce que fait `install.sh`

- installe les paquets (pygame, numpy, Flask, waitress, dbus, BlueZ,
  BlueALSA, Avahi, ffmpeg pour les vidéos) et copie le logiciel dans
  `/opt/enceinte` ;
- crée l'utilisateur système `enceinte` (les services ne tournent pas en root,
  sauf BlueALSA) ;
- `config.txt` : audio interne et HDMI coupés, overlay du DAC, pas d'écran
  arc-en-ciel (bloc `# >>> enceinte`, original gardé en
  `config.txt.orig-enceinte`) ;
- `cmdline.txt` : démarrage silencieux (pas de logo, de texte ni de
  curseur), écran forcé en 1024×600 ;
- Bluetooth : nom, classe « haut-parleur », visible et appairable en
  permanence, appairage sans code (`/etc/bluetooth/main.conf`, original en
  `main.conf.orig`) ;
- audio : `/etc/asound.conf` (sortie par défaut = DAC) ;
- nom réseau `enceinte.local`, fuseau Europe/Paris, Wi-Fi sans économie
  d'énergie ;
- services systemd :

| Service | Rôle |
|---|---|
| `enceinte-display` | application d'écran (KMS/DRM, tty1) |
| `enceinte-remote` | télécommande sur le port 80 |
| `enceinte-bt-agent` | appairage automatique, enceinte toujours visible |
| `enceinte-bluealsa` | réception audio Bluetooth A2DP |
| `enceinte-aplay` | envoi du son vers le DAC I2S |

Ils redémarrent seuls en cas d'erreur.

### Dépannage

Commencer par le diagnostic, et l'envoyer en cas de question :

```bash
cd Enceinte-logiciel- && sudo ./system/diag.sh > diag.txt
python3 tools/bench.py        # temps de calcul et mémoire de l'écran
```

| Symptôme | Piste |
|---|---|
| `enceinte.local` ne répond pas, page noire | le téléphone doit être sur le **Wi-Fi** de la maison, pas en 5G. Sinon essayer l'adresse IP du Pi (`hostname -I`). |
| Écran noir ou image décalée | relancer `install.sh --video none` ; voir la partie *Écran* du diagnostic (connecteur `connected` ?). |
| Pas de son | `aplay -l` doit montrer la carte du DAC ; sinon mauvais `--dac`. Test : `speaker-test -c2 -twav`. |
| Son haché | rapprocher le téléphone ; le Pi Zero 2 W partage une seule antenne entre Wi-Fi et Bluetooth. |
| L'iPhone ne voit pas l'enceinte | `systemctl status enceinte-bt-agent` ; « Oublier cet appareil » puis réappairer. |
| Pas de titre à l'écran | l'iPhone envoie les infos par AVRCP : vérifier que la musique joue bien sur « Ferrofluid One ». |
| Vidéo en échec ou très longue à convertir | voir la partie *Vidéos* du diagnostic ; `journalctl -u enceinte-remote`. Essayer une vidéo plus courte ou en 1080p. |
| Vidéo saccadée | `python3 tools/bench.py` : ligne « Vidéo : images/s affichées ». |
| Heure fausse juste après le démarrage | le Pi n'a pas d'horloge sauvegardée : l'heure se règle dès que le Wi-Fi est connecté. |
| Journaux | `journalctl -u enceinte-display -f` (idem pour les autres services). |

### Sécurité

- L'enceinte est **toujours visible et accepte tout appairage sans code**,
  comme une enceinte du commerce : un voisin à portée peut s'y connecter.
  Seuls les profils audio sont acceptés.
- La télécommande n'a pas de mot de passe : toute personne sur le même Wi-Fi
  peut changer l'affichage (rien d'autre).

## Sur un PC Windows 11

### Simuler l'enceinte sur le PC (sans le Pi)

Une fenêtre montre l'écran de l'enceinte (avec un faux lecteur de musique)
et la télécommande s'ouvre dans le navigateur, sur http://localhost:8080.
On peut tout essayer : modes, couleurs, luminosité, vidéos.

**Installation : une seule commande.** Clic droit sur le menu Démarrer →
**Terminal**, coller cette ligne, puis Entrée :

```powershell
irm https://raw.githubusercontent.com/titouanpichon-boop/Enceinte-logiciel-/HEAD/simulateur.ps1 | iex
```

Le script installe ce qui manque (Python 3.13 et ffmpeg, par winget, sans
droits administrateur), télécharge le logiciel, crée l'icône **Enceinte
(simulation)** sur le Bureau et dans le menu Démarrer, puis lance la
simulation. Compter 3 à 5 minutes la première fois.

**Ensuite** : double-clic sur l'icône **Enceinte (simulation)** du Bureau.

**Mises à jour : automatiques.** À chaque ouverture de l'icône, la
simulation regarde sur GitHub s'il existe une nouvelle version ; si oui, une
petite fenêtre « Mise à jour de l'enceinte » s'affiche quelques secondes,
puis la nouvelle version se lance. Si une version sort pendant que la
simulation tourne, la télécommande affiche **Nouvelle version disponible** :
le bouton **Mettre à jour maintenant** télécharge la version (barre de
progression à côté du titre) puis ferme et rouvre l'écran tout seul.
Sans Internet, la version installée se lance normalement. En secours : menu
Démarrer → **Enceinte - mettre à jour** (ou relancer la même commande). Les réglages et les vidéos du PC sont
gardés à part (`%LOCALAPPDATA%\Enceinte\donnees`) : une mise à jour ne les
efface pas.

Fermer la fenêtre de l'écran arrête tout. Si la simulation ne démarre pas,
un message s'affiche ; le détail est dans
`%LOCALAPPDATA%\Enceinte\donnees\journal.txt`.

Autre possibilité, avec le dossier déjà téléchargé (bouton **Code** →
**Download ZIP** sur GitHub, puis Extraire tout) : double-clic sur
**`lancer-sur-pc.bat`**, qui fait la même chose depuis ce dossier.

Options (dans le Terminal) :
`%LOCALAPPDATA%\Enceinte\python\Scripts\python.exe %LOCALAPPDATA%\Enceinte\logiciel\tools\pc.py`
suivi de `--lan` (télécommande joignable depuis le téléphone sur le même
Wi-Fi ; Windows demande d'autoriser Python dans le pare-feu), `--online`
(vraies pochettes et paroles), `--time 9:58 --speed 120` (heure accélérée).

### Ouvrir la télécommande de l'enceinte

Dans Edge ou Chrome, sur un PC connecté au **même Wi-Fi** (ou au même box
par câble) que l'enceinte : **http://enceinte.local**. Si l'adresse ne
répond pas, utiliser l'adresse IP du Pi (`hostname -I` sur le Pi, ou la
liste des appareils de la box), par exemple `http://192.168.1.42`.

Sur grand écran, la page passe sur deux colonnes, les vidéos à droite. On
peut **glisser-déposer** une ou plusieurs vidéos depuis l'Explorateur de
fichiers n'importe où sur la page : elles sont envoyées l'une après
l'autre. Dans Edge : menu **…** → **Applications** → **Installer ce site en
tant qu'application** pour l'avoir dans sa propre fenêtre, épinglée à la
barre des tâches.

Sous Windows, l'écran et la télécommande communiquent par une connexion
locale (127.0.0.1, port 8765) au lieu du socket Unix utilisé sur le Pi.

## Essayer sur PC

```bash
python3 tools/pc.py                                  # tout-en-un : écran + télécommande (localhost:8080)
pip install -r requirements-dev.txt
python3 -m enceinte.display --dev                    # fenêtre 600×1024 (réduite si besoin) + faux lecteur
python3 -m enceinte.display --dev --time 9:58 --speed 120   # heure accélérée
python3 -m enceinte.display --dev --online           # vraies pochettes/paroles en ligne
python3 -m enceinte.remote --port 8080               # télécommande : http://localhost:8080
python3 tools/capture.py clock --time 15:42          # capture PNG de l'écran (600×1024)
python3 tools/capture.py clock --time 21:05 --color "#E2B85A" --bg "#14213D"
python3 tools/capture.py music --track 0 --pos 33    # musique avec paroles
python3 tools/capture.py music --track 0 --no-lyrics # musique sans paroles
python3 tools/capture.py idle                        # « Aucune lecture »
python3 tools/animate.py                             # GIF du défilement des paroles
python3 -m pytest -q                                 # tests
```

| Touche | Action |
|---|---|
| clic / appui sur l'écran, M | mode suivant (Heure → Musique → Auto → Vidéo) |
| V | mode Vidéo |
| Espace | lecture / pause (faux lecteur) |
| N | morceau suivant |
| S | arrêt (plus de morceau) |
| L | paroles oui / non |
| + / − | luminosité |
| Échap, Q | quitter |

Le faux lecteur enchaîne trois morceaux inventés : un avec paroles en
français, un au titre très long sans pochette ni paroles (fond généré et
titre défilant), un avec paroles en anglais.

## L'écran de l'heure

![Écran de l'heure](docs/captures/heure-planche.png)

![Animation de l'heure](docs/captures/heure-animee.gif)

- **Heures et minutes « 03:42 »** en grandes tuiles bombées (les heures en
  haut, les minutes en bas), inspirées de l'écran d'une montre :
  - les tuiles éteintes restent visibles en gris léger ;
  - quand une minute passe, les tuiles changent en **vague** de gauche à
    droite ;
  - les **deux points** entre heures et minutes clignotent chaque seconde ;
  - en arrivant sur l'écran de l'heure, les tuiles s'allument en vague.
- Format 12 h par défaut (« 03:42 », avec « p.m. » en petit en bas), ou
  24 h (« 15:42 ») : interrupteur **Format 24 h** de la télécommande.
- L'ancien style (le chiffre de l'heure seul, très grand, et « 3:42 p.m. »
  en bas) reste disponible : décocher **Heures et minutes** dans la carte
  « Écran de l'heure » de la télécommande.
- Fond de couleur uni sur tout l'écran (rouge par défaut), tuiles aux coins
  arrondis avec une ombre douce.
- Couleurs réglables : `tile_color` pour les tuiles (ivoire `#F3E7D3` par
  défaut) et `bg_color` pour le fond (rouge `#D8283A` par défaut).
- **Couleurs gardées** : après avoir choisi des couleurs personnalisées dans
  la télécommande, le bouton **♥ Garder** les ajoute à la suite des six
  couleurs prêtes, pour les retrouver la prochaine fois (12 au plus, réglage
  `saved_colors`). La petite croix les oublie.
- Calcul (numpy) une seule fois par jeu de couleurs : une image « tuiles
  éteintes » et un petit morceau d'image par tuile allumée. Ensuite chaque
  image ne fait que coller les tuiles (1 à 3 ms sur PC).

Réglages de forme : constantes en tête de `enceinte/display/watch/face.py`
(`BULGE` : effet bombé, `TILE_RADIUS` : arrondi des tuiles) et de
`enceinte/display/watch/tiles.py` (`GHOST` : tuiles éteintes, `FADE_S` et
`WAVE_S` : vitesse de l'animation).

## L'écran musique

![Écran musique](docs/captures/musique-planche.png)

![Défilement des paroles](docs/captures/paroles.gif)

- **Fond** : la pochette agrandie, très floutée et assombrie.
- **Sans paroles** : grande pochette centrée aux coins arrondis, titre en
  blanc gras (défilement doux s'il est trop long), artiste en dessous.
- **Avec paroles** : la pochette reste visible en haut à gauche, avec titre,
  artiste et album à côté. Les paroles suivent la position de lecture : ligne
  en cours en blanc gras, lignes suivantes plus petites et estompées. Au
  changement de ligne, la nouvelle ligne grandit et s'éclaire pendant que la
  liste défile en douceur.
- **En pause** : tout l'écran musique se floute en douceur (et s'assombrit
  légèrement) ; il redevient net à la reprise. Le titre arrête de défiler.
- **Changement de morceau** et **changement de mode** : fondu enchaîné.
- **Aucune lecture** (mode Musique sans morceau) : écran sobre.

### Sources

| Donnée | Ordre de recherche | Cache |
|---|---|---|
| Titre, artiste, album, durée, état, position | BlueZ `org.bluez.MediaPlayer1` | — |
| Pochette | iTunes Search API (l'iPhone n'envoie pas la pochette en Bluetooth) → dégradé généré à partir du titre | `cache/covers` |
| Paroles synchronisées | LRCLIB `/api/get` puis `/api/search` (durée vérifiée à ±5 s) | `cache/lyrics` |

Sans Internet, tout fonctionne : pochette générée et pas de paroles. Un
morceau introuvable n'est pas recherché de nouveau pendant 3 jours. Un échec
réseau n'est pas mis en cache : le morceau sera recherché de nouveau une fois
la connexion revenue.

Le téléphone n'envoie sa position qu'aux changements d'état ; entre deux, la
position est calculée localement (`PlayerState.position_at`).

### Modes

| Mode | Écran |
|---|---|
| Heure | toujours l'heure |
| Musique | le morceau en cours (même en pause), sinon « Aucune lecture » |
| Auto | la musique dès que ça joue ; l'heure (ou la vidéo, réglage `auto_idle`) après `auto_delay_s` secondes sans lecture |
| Vidéo | la vidéo choisie, en boucle (l'heure s'il n'y en a pas) |

Un appui sur l'écran passe au mode suivant : Heure → Musique → Auto → Vidéo.
Le mode Vidéo n'est proposé que si une vidéo est prête.

## L'écran vidéo

Une vidéo choisie sur le téléphone s'affiche en boucle sur tout l'écran, sans
le son (le son reste celui de la musique Bluetooth).

1. Dans la télécommande, carte **Vidéos**, toucher **Ajouter** et choisir
   une vidéo dans ses photos.
2. La vidéo est envoyée (barre de progression), puis **convertie** par
   l'enceinte : la vignette affiche le pourcentage. Sur le Pi Zero 2 W, une
   vidéo d'iPhone en 4K prend probablement **plusieurs minutes** (environ
   15 s sur un PC pour 14 s de vidéo). La télécommande peut être fermée
   pendant ce temps.
3. La première vidéo prête est choisie automatiquement. Toucher une vignette
   pour la choisir et l'afficher tout de suite (mode Vidéo). La croix la
   supprime.
4. **Cadrage** : la télécommande montre toute l'image de la vidéo, avec un
   cadre clair au format de l'écran (600×1024) : c'est la partie affichée.
   Faire glisser le cadre (ou le curseur) : de haut en bas pour une vidéo
   filmée en hauteur, de gauche à droite pour une vidéo en largeur. Les
   vignettes suivent, l'écran change au lâcher. Une vidéo déjà au format de
   l'écran est affichée en entière.
5. **Heure en bas de la vidéo** (activé par défaut) : la petite ligne de
   l'écran de l'heure (« 3:42 p.m. ») s'affiche en bas de la vidéo, en
   blanc, avec une ombre et un léger dégradé sombre pour rester lisible.
6. **Mode Auto : vidéo au lieu de l'heure** : en mode Auto, la vidéo
   remplace l'heure quand la musique s'arrête.

Ce que fait la conversion (ffmpeg, une seule fois) : image réduite à 600 px
sur le petit côté, 30 images/s au plus, H.264, sans le son, 10 minutes au
plus. Les **bandes noires** (enregistrement d'écran, film) sont détectées et
ne sont jamais affichées. Une vidéo d'iPhone de 31 Mo devient un fichier de
5 Mo. Le recadrage se fait à la lecture, il est donc instantané.

Formats acceptés : tout ce que lit ffmpeg (MOV, MP4, HEVC, H.264, WebM,
GIF…), jusqu'à 1 Go. Vidéos gardées dans `/var/lib/enceinte/videos/`.
À l'écran, ffmpeg décode la vidéo dans un processus séparé et n'est lancé
que pendant l'affichage de la vidéo.

## Spotify

L'écran peut afficher ce qui joue sur votre compte Spotify (sur le
téléphone, le PC ou n'importe quel appareil) : titre, artiste, pochette
fournie par Spotify, paroles trouvées en ligne. En simulation sur le PC, le
compte Spotify remplace le faux lecteur dès qu'il est lié ; sur l'enceinte, le
Bluetooth reste prioritaire quand il joue.

**Lier le compte (une fois)**, dans la télécommande ouverte sur le PC où tourne
la simulation (http://localhost:8080), carte **Spotify** :

1. Ouvrir https://developer.spotify.com/dashboard et se connecter avec son
   compte Spotify.
2. **Create app** : un nom (*Enceinte*), une description, et dans
   **Redirect URIs** l'adresse affichée par la télécommande
   (`http://127.0.0.1:8080/spotify/callback`, bouton **Copier**) → **Add**.
   Cocher **Web API**, accepter, **Save**.
3. Copier le **Client ID** de l'appli dans la télécommande, puis **Lier mon
   compte** : Spotify demande d'accepter, puis renvoie à la télécommande.

Bon à savoir :

- Spotify impose l'adresse `127.0.0.1` (pas `localhost`) : la liaison se
  fait donc depuis le navigateur du PC qui fait tourner la simulation.
- Une appli Spotify personnelle accepte au plus 5 comptes, et Spotify peut
  exiger que son propriétaire ait un compte **Premium**. Si la télécommande
  reste sur « Aucune lecture » alors que Spotify joue, c'est la cause la plus
  probable.
- Lecture / pause / suivant depuis l'écran (touches Espace et N de la
  simulation) : compte Premium nécessaire.
- Les jetons sont gardés dans `spotify.json`, à côté des réglages
  (`%LOCALAPPDATA%\Enceinte\donnees` sur Windows). **Délier le compte**
  les efface. On peut aussi retirer l'accès dans les réglages du compte
  Spotify (Applications).
- Sur le Pi, la liaison depuis le téléphone n'est pas possible (adresse
  127.0.0.1) : copier `spotify.json` du PC dans `/var/lib/enceinte/`.

## La télécommande

![Télécommande sur iPhone](docs/captures/telecommande-iphone.png)

Servie par l'enceinte sur **http://enceinte.local**, sans aucune ressource
externe. Elle propose :

- un aperçu de ce qui est affiché (pochette, titre, progression, ou l'heure) ;
- les boutons Heure / Musique / Auto / Vidéo, avec le mode actif en rouge ;
- les vidéos : ajout depuis les photos, choix, cadrage, suppression ;
- l'interrupteur Paroles, le curseur de luminosité et le délai du mode Auto ;
- les couleurs de l'heure : six combinaisons prêtes, ou un choix libre pour
  les tuiles et le fond.

L'écran réagit en environ 35 ms (mesuré sur PC). L'état se rafraîchit toutes
les 2 s quand l'appli est ouverte.

### Installer la télécommande comme une appli

- **iPhone (Safari)** : ouvrir http://enceinte.local, toucher **Partager**,
  puis **Sur l'écran d'accueil**. L'appli s'ouvre ensuite en plein écran, sans
  barre d'adresse, avec son icône.
- **Android (Chrome)** : menu **⋮**, puis **Ajouter à l'écran d'accueil**.
  Chrome n'installe en vraie appli plein écran que les sites en HTTPS. En
  HTTP local, il crée un raccourci qui s'ouvre avec la barre d'adresse. Pour
  avoir le plein écran : `chrome://flags`, option *Insecure origins treated
  as secure*, ajouter `http://enceinte.local`, relancer Chrome, puis
  réinstaller.

### API

| Méthode | Chemin | Corps | Réponse |
|---|---|---|---|
| GET | `/api/state` | — | état complet (503 si l'écran ne répond pas) |
| GET | `/api/mode` | — | `{"mode": "auto"}` |
| POST | `/api/mode` | `{"mode": "clock" \| "music" \| "auto"}` | état |
| POST | `/api/settings` | un ou plusieurs de `mode`, `lyrics`, `brightness`, `auto_delay_s`, `tile_color`, `bg_color` | état |
| GET | `/api/cover` | — | pochette en cours (image), 404 sinon |
| GET | `/api/videos` | — | vidéos (`id`, `name`, `status` : queued, converting, ready, error ; `progress`, `thumb`) |
| POST | `/api/videos?name=film.mov` | le fichier brut | la vidéo (201), mise en file de conversion |
| PATCH | `/api/videos/<id>` | `{"name": "…"}` | renommer |
| DELETE | `/api/videos/<id>` | — | supprimer (204) |
| GET | `/api/videos/<id>/thumb` | — | vignette JPEG |

Réglages vidéo par `/api/settings` : `video` (identifiant), `video_pos`
(cadrage 0 à 100), `auto_idle` (`"clock"` ou `"video"`), et le mode `"video"`.

```bash
curl -X POST --data-binary @film.mov "http://enceinte.local/api/videos?name=film.mov"
```

```bash
curl -X POST -H 'Content-Type: application/json' -d '{"mode":"clock"}' http://enceinte.local/api/mode
```

Si l'écran est arrêté, un réglage envoyé est écrit directement dans le
fichier de configuration (réponse 202) et appliqué au prochain démarrage.

L'API n'a pas de mot de passe : toute personne connectée au même Wi-Fi peut
changer l'affichage.

### Fonctionnement

```
téléphone ──HTTP──▶ enceinte-remote (Flask + waitress)
                         │  socket Unix (JSON, une ligne)
                         ▼
                    enceinte-display (pygame) ── possède l'état et les réglages
```

Les changements arrivent dans la boucle d'affichage au plus une image plus
tard. Les réglages sont écrits sur la carte SD 1,5 s après le dernier
changement, pour qu'un mouvement du curseur ne provoque pas des dizaines
d'écritures.

## Réglages (`data/config.json` sur PC, `/var/lib/enceinte/config.json` sur le Pi)

```json
{ "mode": "auto", "lyrics": true, "brightness": 100, "auto_delay_s": 10,
  "clock_style": "hhmm", "clock_24h": false,
  "timezone": "Europe/Paris", "tile_color": "#F3E7D3", "bg_color": "#D8283A",
  "video": null, "video_pos": 50, "auto_idle": "clock", "video_clock": true,
  "rotation": "auto" }
```

Cache des pochettes et des paroles : `data/cache/` sur PC,
`/var/cache/enceinte/` sur le Pi.

`rotation` : l'écran 7" (1024×600) est posé **en hauteur** ; l'image
(600×1024) est tournée pour lui. `"auto"` suppose l'écran tourné d'un quart de
tour dans le sens des aiguilles d'une montre ; s'il est tourné dans l'autre
sens, mettre `270` (ou `180`, `0`).

## Organisation

```
enceinte/            code Python
  config.py          réglages persistants (JSON, écriture atomique)
  timeutil.py        heure locale, 12 h, a.m./p.m.
  modes.py           choix de la scène selon le mode (Heure, Musique, Auto, Vidéo)
  videos.py          vidéos : réception, conversion ffmpeg, bandes noires, vignettes
  media/             métadonnées (BlueZ, Spotify, faux lecteur), pochettes, paroles
  bt_agent.py        agent Bluetooth (appairage automatique)
  control.py         canal de commande télécommande → écran (socket Unix)
  display/           application d'écran (app.py, scènes heure/musique/aucune lecture/vidéo)
  remote/            télécommande : server.py (API + PWA), static/ (HTML, CSS, JS, icônes)
assets/fonts/        polices libres OFL (Manrope, Nunito) + licences
docs/reference/      captures de référence (style)
docs/captures/       captures de l'écran à chaque étape
docs/historique.md   résumé de la discussion et des décisions
docs/prompt-reprise.md  prompt pour reprendre le projet dans une nouvelle conversation
tools/capture.py     rendu sans écran en PNG
tools/animate.py     GIF du défilement des paroles
tools/make_icons.py  icônes de la télécommande (mosaïque bombée)
tools/bench.py       mesures de performance (à lancer sur le Pi)
tools/pc.py          simulation complète sur PC (Windows, Mac, Linux)
simulateur.ps1       installation de la simulation sous Windows (une commande)
lancer-sur-pc.bat    même chose depuis un dossier téléchargé (double-clic)
tools/windows/       icône Windows
system/              install.sh, diag.sh, services systemd, configs BlueZ/ALSA
tests/               tests (pytest)
```

## Polices

Manrope et Nunito (ligne des minutes, extrémités arrondies), sous licence SIL Open Font License 1.1
(voir `assets/fonts/OFL-*.txt`). Ce sont des instances statiques tirées des
polices variables de Google Fonts.
