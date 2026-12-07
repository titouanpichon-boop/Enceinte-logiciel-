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
| 2 | Écran musique (avec et sans paroles), faux lecteur | à faire |
| 3 | Télécommande PWA + API REST | à faire |
| 4 | Bluetooth, I2S, systemd, script d'installation sur le Pi | à faire |

## Essayer sur PC

```bash
pip install -r requirements-dev.txt
python3 -m enceinte.display --dev                    # heure réelle, fenêtre 1024×600
python3 -m enceinte.display --dev --time 9:58 --speed 120   # temps accéléré
python3 tools/capture.py clock --time 15:42          # capture PNG du carré
python3 tools/capture.py clock --time 21:05 --color "#E2B85A" --bg "#14213D"   # autres couleurs
python3 -m pytest -q                                 # tests
```

Échap ou Q pour quitter.

## L'écran de l'heure

![Écran de l'heure](docs/captures/heure-planche.png)

- Fond de couleur sur tout le carré (rouge par défaut), plus sombre vers les
  bords.
- Format 12 h : le chiffre de l'heure en grand et centré, en mosaïque de
  tuiles très bombées (deux chiffres pour 10, 11 et 12).
- En bas, discrètement, l'heure complète : « 10:09 a.m. », « 3:42 p.m. »
  (police droite et arrondie Nunito ExtraBold).
- Couleurs réglables : `tile_color` pour les tuiles (ivoire `#F3E7D3` par
  défaut) et `bg_color` pour le fond (rouge `#D8283A` par défaut). En bas à
  droite de la planche, un exemple doré sur bleu nuit.
- Le fond et la mosaïque sont calculés une fois par heure (numpy) puis mis en
  cache. L'image de l'heure suivante est préparée en tâche de fond à partir
  de hh:58. Seule la petite ligne du bas est redessinée chaque minute.

Réglages de forme : constantes en tête de `enceinte/display/watch/face.py`.
`BULGE` règle la force de l'effet bombé, `DIAL_SCALE` la taille du chiffre
(plus grand = plus petit), `LABEL_Y` la position de la ligne du bas.

## Réglages (`data/config.json` sur PC, `/var/lib/enceinte/config.json` sur le Pi)

```json
{ "mode": "auto", "lyrics": true, "brightness": 100, "auto_delay_s": 10,
  "timezone": "Europe/Paris", "tile_color": "#F3E7D3", "bg_color": "#D8283A",
  "square": { "size": 600, "x": null, "y": null } }
```

`square` : taille et position du carré affiché (`null` = centré), à ajuster
selon l'ouverture de la façade.

## Organisation

```
enceinte/            code Python
  config.py          réglages persistants (JSON, écriture atomique)
  timeutil.py        heure locale, 12 h, a.m./p.m.
  display/           application d'écran (app.py, scènes, mosaïque de l'heure)
assets/fonts/        polices libres OFL (Manrope, Nunito) + licences
docs/reference/      captures de référence (style)
docs/captures/       captures du carré à chaque étape
tools/capture.py     rendu sans écran du carré en PNG
tests/               tests (pytest)
```

## Polices

Manrope et Nunito (ligne des minutes, extrémités arrondies), sous licence SIL Open Font License 1.1
(voir `assets/fonts/OFL-*.txt`). Ce sont des instances statiques tirées des
polices variables de Google Fonts.
