# Enceinte « Ferrofluid One » — logiciel de l'écran

Application plein écran (Python 3 + pygame, SDL2 en KMS/DRM, sans serveur X)
pour l'écran 7" de l'enceinte Bluetooth DIY (Raspberry Pi Zero 2 W), et
télécommande installable sur le téléphone (PWA).

> Le projet avance par étapes. Le README complet (installation sur le Pi,
> appairage, installation de la télécommande sur iPhone et Android,
> dépannage) arrive avec l'étape 4.

## Avancement

| Étape | Contenu | État |
|---|---|---|
| 1 | Écran de l'heure en simulation | ✅ |
| 2 | Écran musique (avec et sans paroles), modes, faux lecteur | ✅ |
| 3 | Télécommande PWA + API REST | à faire |
| 4 | Bluetooth, I2S, systemd, script d'installation sur le Pi | à faire |

## Essayer sur PC

```bash
pip install -r requirements-dev.txt
python3 -m enceinte.display --dev                    # fenêtre 1024×600 + faux lecteur
python3 -m enceinte.display --dev --time 9:58 --speed 120   # heure accélérée
python3 -m enceinte.display --dev --online           # vraies pochettes/paroles en ligne
python3 tools/capture.py clock --time 15:42          # capture PNG du carré
python3 tools/capture.py clock --time 21:05 --color "#E2B85A" --bg "#14213D"
python3 tools/capture.py music --track 0 --pos 33    # musique avec paroles
python3 tools/capture.py music --track 0 --no-lyrics # musique sans paroles
python3 tools/capture.py idle                        # « Aucune lecture »
python3 tools/animate.py                             # GIF du défilement des paroles
python3 -m pytest -q                                 # tests
```

| Touche | Action |
|---|---|
| clic / appui sur l'écran, M | mode suivant (Heure → Musique → Auto) |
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

- Fond de couleur sur tout le carré (rouge par défaut), plus sombre vers les
  bords.
- Format 12 h : le chiffre de l'heure en grand et centré, en mosaïque de
  tuiles très bombées (deux chiffres pour 10, 11 et 12).
- En bas, discrètement, l'heure complète : « 10:09 a.m. », « 3:42 p.m. »
  (police droite et arrondie Nunito Black).
- Couleurs réglables : `tile_color` pour les tuiles (ivoire `#F3E7D3` par
  défaut) et `bg_color` pour le fond (rouge `#D8283A` par défaut). En bas à
  droite de la planche, un exemple doré sur bleu nuit.
- Le fond et la mosaïque sont calculés une fois par heure (numpy) puis mis en
  cache. L'image de l'heure suivante est préparée en tâche de fond à partir
  de hh:58. Seule la petite ligne du bas est redessinée chaque minute.

Réglages de forme : constantes en tête de `enceinte/display/watch/face.py`.
`BULGE` règle la force de l'effet bombé, `DIAL_SCALE` la taille du chiffre
(plus grand = plus petit), `LABEL_Y` la position de la ligne du bas.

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
| Titre, artiste, album, durée, état, position | BlueZ `org.bluez.MediaPlayer1` (étape 4) | — |
| Pochette | téléphone (AVRCP, étape 4) → iTunes Search API → dégradé généré à partir du titre | `cache/covers` |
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
| Auto | la musique dès que ça joue ; l'heure après `auto_delay_s` secondes sans lecture |

## Réglages (`data/config.json` sur PC, `/var/lib/enceinte/config.json` sur le Pi)

```json
{ "mode": "auto", "lyrics": true, "brightness": 100, "auto_delay_s": 10,
  "timezone": "Europe/Paris", "tile_color": "#F3E7D3", "bg_color": "#D8283A",
  "square": { "size": 600, "x": null, "y": null } }
```

Cache des pochettes et des paroles : `data/cache/` sur PC,
`/var/cache/enceinte/` sur le Pi.

`square` : taille et position du carré affiché (`null` = centré), à ajuster
selon l'ouverture de la façade.

## Organisation

```
enceinte/            code Python
  config.py          réglages persistants (JSON, écriture atomique)
  timeutil.py        heure locale, 12 h, a.m./p.m.
  modes.py           choix de la scène selon le mode (Heure, Musique, Auto)
  media/             métadonnées (faux lecteur ; BlueZ à l'étape 4), pochettes, paroles
  display/           application d'écran (app.py, scènes heure/musique/aucune lecture)
assets/fonts/        polices libres OFL (Manrope, Nunito) + licences
docs/reference/      captures de référence (style)
docs/captures/       captures du carré à chaque étape
tools/capture.py     rendu sans écran du carré en PNG
tools/animate.py     GIF du défilement des paroles
tests/               tests (pytest)
```

## Polices

Manrope et Nunito (ligne des minutes, extrémités arrondies), sous licence SIL Open Font License 1.1
(voir `assets/fonts/OFL-*.txt`). Ce sont des instances statiques tirées des
polices variables de Google Fonts.
