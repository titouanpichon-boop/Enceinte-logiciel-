# Historique du projet (discussion avec Claude)

Résumé des échanges qui ont mené au logiciel actuel, pour reprendre le
travail plus tard sans tout réexpliquer.

## Le cahier des charges de départ (7 décembre 2026)

- Enceinte Bluetooth DIY « Ferrofluid One » : Raspberry Pi Zero 2 W (512 Mo,
  Raspberry Pi OS Lite 64 bits Bookworm), écran Waveshare 7" HDMI tactile
  1024×600, DAC I2S, ampli WONDOM JAB4, Wi-Fi.
- Écran : application plein écran native (pygame en KMS/DRM, sans
  navigateur), affichage dans un carré de 600×600 centré et réglable.
  Deux écrans : l'heure ou la musique.
- Télécommande : appli web (PWA) servie par le Pi sur http://enceinte.local,
  avec une API REST.
- Réglages gardés en JSON, mode Auto, appui sur l'écran = mode suivant,
  fondus, polices libres (OFL), pas de logos, tests, README en français,
  script d'installation pour un Pi neuf.
- Méthode : 4 étapes avec captures.

## Organisation des discussions (8 décembre 2026)

La discussion d'origine a été séparée en deux :

- **Logiciel** (celle-ci) : code de l'écran, télécommande, Bluetooth, son,
  `install.sh`, puis installation et mise au point sur le vrai Pi. Tout le
  travail est sur la branche `claude/bluetooth-speaker-display-12cl2g`.
- **Matériel** : choix et achat des composants (traité ailleurs).

## Décisions de design (dans l'ordre)

1. **Heure** : format 12 h, un seul grand chiffre (deux pour 10, 11, 12),
   « a.m. » / « p.m. » en petit en bas. Téléphone : iPhone.
2. Fond **rouge** sur tout le carré, sans coussin ni aiguilles, chiffres
   recentrés, couleur des tuiles réglable.
3. Ajout des **minutes discrètes** en bas (« 10:09 a.m. »), couleur du fond
   réglable, chiffres **plus bombés**.
4. Police des minutes plus droite, plus épaisse, bords arrondis :
   **Nunito Black**.
5. **Pause** de la musique : simple flou.

Couleurs par défaut : fond `#D8283A`, tuiles `#F3E7D3`.

## Étapes

| Étape | Contenu | État |
|---|---|---|
| 1 | Écran de l'heure en simulation | fait |
| 2 | Écran musique (avec / sans paroles), modes, faux lecteur | fait |
| 3 | Télécommande PWA + API REST | fait |
| 4 | Bluetooth (BlueZ, BlueALSA), sortie I2S, services systemd, `install.sh` | fait, **à valider sur le Pi** |
| + | Écran vidéo (vidéo choisie depuis le téléphone, en boucle) | fait, **à valider sur le Pi** |

## Points notés en route

- L'iPhone n'envoie pas la pochette en Bluetooth (AVRCP BIP) : pochette
  cherchée en ligne (iTunes), paroles synchronisées via LRCLIB, avec cache.
- Premier essai de la télécommande : page noire, car le téléphone était en
  5G et rien n'était encore installé sur le Pi. Le téléphone doit être sur
  le **même Wi-Fi** que l'enceinte.
- Android n'installe la PWA en plein écran qu'en HTTPS (contournement par
  `chrome://flags`, voir README).
- Le calcul du cadran de l'heure prenait ~300 Mo de mémoire : refait par
  bandes (~70 Mo), indispensable sur un Pi à 512 Mo.
- Un appui tactile était compté deux fois (doigt + souris simulée) :
  corrigé.

## Écran vidéo (8 décembre 2026)

Demande : pouvoir afficher une vidéo choisie. Exemples fournis : deux
vidéos d'iPhone en pixel art (forêt de champignons lumineux), HEVC
1776×3840, 60 i/s, portrait, dont une avec des bandes noires (enregistrement
d'écran).

- Nouveau mode **Vidéo** (4e bouton, et dans le cycle de l'appui écran si
  une vidéo est prête), plus l'option « Mode Auto : vidéo au lieu de
  l'heure ».
- Envoi depuis la télécommande ; **conversion unique** par ffmpeg (le Pi ne
  peut pas lire du HEVC 4K en direct) : 600 px de petit côté, 30 i/s,
  H.264, sans son. Bandes noires détectées (`cropdetect`) et ignorées.
- **Cadrage** réglable dans le carré (haut / centre / bas), appliqué à la
  lecture, donc sans reconversion.
- Lecture : ffmpeg dans un processus séparé, images brutes lues au rythme
  de la vidéo ; arrêté quand la vidéo n'est pas affichée.
- Ensuite : **heure en petit en bas de la vidéo** (même ligne et même
  police que l'écran de l'heure, en blanc avec ombre et dégradé sombre),
  désactivable (« Heure en bas de la vidéo », réglage `video_clock`).
- Mesures sur PC : décodage ≈ 4 ms par image ; sur le Pi, à confirmer avec
  `tools/bench.py` (lignes « Vidéo »). Durée de conversion sur le Pi
  inconnue (probablement plusieurs minutes pour une vidéo 4K).

## PC Windows 11 (10 décembre 2026)

Demande : pouvoir aller sur le site et travailler depuis un PC Windows 11.

- Télécommande adaptée aux grands écrans : deux colonnes (vidéos à droite),
  survol à la souris, focus clavier visible, glisser-déposer de plusieurs
  vidéos, astuce d'installation pour Edge. Sur téléphone, rien ne change.
- Simulation complète sur PC : `tools/pc.py` (écran + télécommande sur
  localhost:8080, navigateur ouvert) et `lancer-sur-pc.bat` (double-clic,
  installe les modules Python la première fois).
- Compatibilité Windows : canal écran ↔ télécommande en TCP local
  (127.0.0.1:8765) car Python n'y a pas de socket Unix ; sorties de ffmpeg
  lues en UTF-8 ; suppression d'une vidéo en cours de lecture réessayée
  (fichier verrouillé sous Windows).
- Non essayé sur un vrai Windows : mode TCP testé sous Linux en simulant
  l'absence de socket Unix.

## Simulation plus simple sous Windows (11 décembre 2026)

Pas encore d'enceinte : tout se fait sur le PC. Demande : rendre la
simulation plus simple à lancer.

- `simulateur.ps1` : une commande à coller dans le Terminal
  (`irm …/simulateur.ps1 | iex`). Installe Python 3.13 et ffmpeg par
  winget si besoin, télécharge le logiciel dans `%LOCALAPPDATA%\Enceinte`,
  prépare un Python dédié, crée l'icône « Enceinte (simulation) » (Bureau
  et menu Démarrer) et « Enceinte - mettre à jour », puis lance.
- Lancement par l'icône sans console : pas de fenêtre noire pour ffmpeg,
  journal dans `donnees\journal.txt`, message d'erreur à l'écran, second
  lancement = simple ouverture de la télécommande.
- Données de la simulation hors du dossier du logiciel (conservées aux
  mises à jour).
- Script non essayé sur un vrai Windows (pas de PowerShell disponible
  ici) : à valider au premier lancement.

## Heure plus esthétique (11 décembre 2026)

Trois prototypes montrés en images (A « Affiné », B « Minutes en points »
sur le bord du carré, C « Pastilles » rondes). Choix : **A** — fond uni
(plus de vignette sombre sur les bords), tuiles aux coins arrondis avec
une ombre douce portée vers le bas, éclairage plus doux, ligne du bas un
peu plus fine avec une ombre noire légère.

## Écran en hauteur (11 décembre 2026)

Plus de carré : l'écran 7" (1024×600) est posé **en hauteur** et toute sa
surface est utilisée (image 600×1024, tournée par le logiciel pour l'écran ;
réglage `rotation`, « auto » = quart de tour horaire, sinon 0/90/180/270).

- Heure : le chiffre bombé s'étire sur la hauteur (ellipsoïde), les tuiles
  gardent leurs proportions ; ligne du bas à la même distance du bas.
- Musique sans paroles : grande pochette (80 % de la largeur), bloc centré ;
  avec paroles : bien plus de lignes visibles.
- Vidéo : recadrée au format 600×1024 ; conversion juste assez grande pour
  couvrir l'écran (1 Mpx au plus).
- Vignettes (bords assombris) retirées partout : heure, fond flouté de la
  musique, « Aucune lecture ».
- Simulation sur PC : fenêtre 600×1024, réduite automatiquement si l'écran
  du PC n'est pas assez haut.

## Spotify (11 décembre 2026)

Demande : lier son compte Spotify sur le PC.

- Liaison depuis la télécommande (carte « Spotify ») : appli Spotify
  personnelle à créer sur developer.spotify.com (Client ID, adresse de retour
  `http://127.0.0.1:8080/spotify/callback` : Spotify refuse « localhost »),
  autorisation OAuth PKCE sans secret, jetons dans `spotify.json`.
- L'écran interroge « currently-playing » toutes les 2 s : titre, artiste,
  pochette Spotify, paroles LRCLIB. En simulation, Spotify remplace le faux
  lecteur une fois lié ; sur l'enceinte, le Bluetooth reste prioritaire.
- Limites Spotify (2026, d'après des sources tierces) : 5 comptes par appli
  personnelle, propriétaire Premium probablement exigé. Lecture/pause depuis
  l'écran : Premium.
- Non essayé avec un vrai compte : testé avec un Spotify simulé.

## Heures et minutes animées (12 décembre 2026)

Demande, avec une vidéo de la montre qui a inspiré le design (cadran
bombé « Seconds display » en tuiles) : ajouter les minutes, format 00:00,
avec les animations de la montre.

- Écran de l'heure « 03:42 » : heures en haut, minutes en bas (écran en
  hauteur), deux points entre les deux qui clignotent chaque seconde.
- Comme l'écran de la montre : tuiles éteintes visibles en gris léger,
  changement de chiffre en vague de tuiles (gauche → droite), vague
  d'allumage à l'arrivée sur l'écran.
- 12 h par défaut (« 03:42 » + « p.m. »), 24 h en option ; l'ancien style
  (chiffre de l'heure seul) reste disponible dans la télécommande.
- Calcul une fois par jeu de couleurs (~0,8 s sur PC), puis 1 à 3 ms par
  image : à mesurer sur le Pi avec `tools/bench.py`.

## Mises à jour automatiques (13 décembre 2026)

Demande : rendre les mises à jour plus faciles.

- `tools/miseajour.py` : à chaque lancement de l'icône, compare la version
  installée (fichier `VERSION`, numéro de commit) à la dernière sur GitHub ;
  si besoin télécharge l'archive, remplace les fichiers sur place (Windows
  interdit de renommer le dossier ouvert), réinstalle les modules si
  `requirements-pc.txt` a changé, puis relance. Petite fenêtre « Mise à jour
  de l'enceinte » pendant ce temps. Hors ligne : lancement normal.
- Télécommande : « Nouvelle version disponible » + bouton « Mettre à jour
  maintenant » (vérification toutes les 30 min, seulement depuis le PC) ;
  la page se recharge toute seule avec la nouvelle version.
- Pas de mise à jour automatique dans un dépôt git (développement).

## Barre de progression et cadrage portrait (13 décembre 2026)

- « Mettre à jour maintenant » : téléchargement et installation dans la
  simulation en cours, barre de progression à droite de « Nouvelle version
  disponible » (taille estimée d'après le téléchargement précédent : GitHub
  ne l'annonce pas), puis redémarrage. Barre aussi dans la petite fenêtre de
  mise à jour au lancement.
- Cadrage des vidéos revu pour l'écran en hauteur : image entière avec le
  cadre de l'écran (600×1024) à faire glisser, sens selon la vidéo (haut/bas
  ou gauche/droite) ; vignettes au format portrait.

## Couleurs gardées et correctifs de mise à jour (13 décembre 2026)

- Bouton « ♥ Garder » à côté des couleurs prêtes : garde les couleurs
  personnalisées (tuiles + fond) pour la prochaine fois, dans les réglages
  (`saved_colors`, 12 au plus) ; croix pour les oublier.
- Correctif : la carte « Nouvelle version disponible » ne se cachait jamais
  (règle display: flex plus forte que l'attribut hidden) ; [hidden] cache
  maintenant toujours. Page rechargée après une mise à jour réussie, message
  clair et « Réessayer » sinon. Installation après la fermeture complète de
  l'ancienne fenêtre, archive de la version exacte annoncée par GitHub.

## Reste à faire

- Connaître le **modèle du DAC** (puce PCM5102, PCM5122, MAX98357…) pour
  l'option `--dac` de `install.sh`.
- Installer sur le Pi (voir README), puis envoyer la sortie de
  `sudo ./system/diag.sh` et `python3 tools/bench.py` pour corriger ce qui
  ne marche pas sur le vrai matériel.
- Vidéos sur le Pi : noter la durée de conversion d'une vidéo d'iPhone et
  la fluidité (`tools/bench.py`).
