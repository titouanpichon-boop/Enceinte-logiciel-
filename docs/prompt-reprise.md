# Prompt de reprise du projet

À coller au début d'une nouvelle conversation (avec Claude ou une autre IA)
pour reprendre le logiciel sans tout réexpliquer.

---

Tu reprends le **logiciel** de mon enceinte Bluetooth DIY **« Ferrofluid One »**.
Réponds-moi en **français**, simplement : je ne suis pas développeur (je suis
sur un PC Windows 11 ; donne-moi des étapes concrètes, clic par clic).

## Le dépôt

- GitHub : `titouanpichon-boop/Enceinte-logiciel-` (public). Branche de
  travail **et** branche par défaut : `claude/bluetooth-speaker-display-12cl2g`.
- Lis d'abord `docs/historique.md` (toutes les décisions, dans l'ordre), puis
  `README.md` (mode d'emploi complet, en français).
- Règles : commits sur cette branche uniquement ; pas de pull request sans
  que je le demande ; aucun nom de modèle d'IA dans les fichiers du dépôt ;
  README et textes en français ; garder les tests verts (`python3 -m pytest -q`,
  101 tests au 14 décembre 2026) ; montrer des captures d'écran des
  changements visuels (et me proposer des maquettes **avant** de refaire un
  design).

## Le matériel (prévu, pas encore monté)

Raspberry Pi Zero 2 W (512 Mo, Raspberry Pi OS Lite 64 bits Bookworm), écran
Waveshare 7" HDMI tactile 1024×600 **posé en hauteur** (image 600×1024, tournée
par le logiciel, réglage `rotation`), DAC I2S (modèle encore inconnu), ampli
WONDOM JAB4, Wi-Fi. Le logiciel n'a **jamais tourné sur le vrai Pi**.

## Ce que fait le logiciel (Python 3, pygame en KMS/DRM, Flask/waitress)

- **Écran** (`enceinte/display/`), 4 modes : Heure, Musique, Auto (musique
  quand ça joue, sinon heure ou vidéo), Vidéo. Appui sur l'écran = mode suivant.
  - **Heure** : « 03:42 » en tuiles bombées animées comme l'écran d'une
    montre (tuiles éteintes en gris léger, changement en vague, deux points
    qui clignotent), heures en haut / minutes en bas, 12 h par défaut
    (« p.m. » en bas) ou 24 h ; ancien style « chiffre de l'heure seul »
    disponible. Fond uni (pas de vignette), tuiles arrondies avec ombre douce.
    Couleurs par défaut : fond `#D8283A`, tuiles `#F3E7D3`.
  - **Musique** : pochette, titre, artiste, paroles synchronisées (LRCLIB),
    flou en pause, fondus.
  - **Vidéo** : vidéo envoyée depuis la télécommande, convertie une fois par
    ffmpeg (1 Mpx max, 30 i/s, sans son, bandes noires retirées), en boucle
    plein écran, cadrage réglable, heure en petit en bas (désactivable).
- **Sources de musique** : Bluetooth (BlueZ/BlueALSA, prioritaire sur
  l'enceinte), **Spotify** (compte lié depuis la télécommande : appli
  Spotify personnelle, Client ID, OAuth PKCE, adresse de retour
  `http://127.0.0.1:8080/spotify/callback`, jetons dans `spotify.json` ;
  Premium probablement exigé), faux lecteur en simulation.
- **Télécommande** (`enceinte/remote/`) : PWA servie par l'enceinte
  (http://enceinte.local, ou http://localhost:8080 en simulation), API REST.
  Cartes : aperçu, modes, réglages (paroles, luminosité, délai Auto), vidéos
  (envoi, glisser-déposer, cadreur portrait à faire glisser), Écran de l'heure
  (HH:MM, 24 h, couleurs prêtes + **couleurs gardées** « ♥ Garder »),
  Spotify, « Nouvelle version disponible » avec barre de progression,
  numéro de version en bas.
- **Réglages** : JSON (`config.json`), voir `enceinte/config.py`.
- **Sur le Pi** : `system/install.sh --dac …` (paquets, overlay du DAC,
  démarrage silencieux, services systemd, nom Bluetooth), `system/diag.sh`
  (diagnostic), `tools/bench.py` (mesures de fluidité et de mémoire).

## Sur mon PC Windows (simulation, sans le Pi)

- Installation en une commande (Terminal) :
  `irm https://raw.githubusercontent.com/titouanpichon-boop/Enceinte-logiciel-/HEAD/simulateur.ps1 | iex`
  → installe Python/ffmpeg (winget), le logiciel dans
  `%LOCALAPPDATA%\Enceinte`, l'icône **Enceinte (simulation)** du Bureau et
  « Enceinte - mettre à jour » dans le menu Démarrer.
- Lanceur : `tools/pc.py` (écran 600×1024 dans une fenêtre + télécommande).
  Données à part dans `%LOCALAPPDATA%\Enceinte\donnees` (journal.txt en cas
  d'erreur).
- **Mises à jour automatiques** (`tools/miseajour.py`) : à chaque ouverture de
  l'icône (ou bouton de la télécommande), dernière version GitHub comparée à
  `VERSION`, téléchargée puis installée **après fermeture** de l'écran
  (Windows verrouille les fichiers ouverts), relance. Un clic sur l'icône met
  aussi à jour une simulation déjà ouverte.
- Sous Windows, écran et télécommande communiquent en TCP local
  (127.0.0.1:8765) au lieu d'un socket Unix.

## Ce qu'il reste à faire

1. Connaître le **modèle du DAC** (puce écrite sur la carte : PCM5102,
   PCM5122, MAX98357…) pour l'option `--dac` de `install.sh`.
2. **Installer sur le Pi** (README, « Installation sur le Raspberry Pi »),
   écran posé en hauteur (vérifier le sens : réglage `rotation`).
3. M'aider à lire et corriger d'après `sudo ./system/diag.sh` et
   `python3 tools/bench.py` lancés sur le Pi (fluidité de l'heure animée et
   des vidéos, mémoire, son, Bluetooth).
4. Idées en attente : afficher le grand « 03:42 » animé par-dessus les vidéos
   (à confirmer avec moi).
