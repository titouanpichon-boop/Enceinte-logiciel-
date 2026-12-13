# AudioSwitch

Petite application Windows 10/11 qui bascule **en un clic** entre :

| Mode | Sortie par défaut | Micro par défaut |
|---|---|---|
| 🔊 **Enceintes** (icône bleue) | vos enceintes | inchangé, ou le micro choisi dans Réglages |
| 🎧 **Casque** (icône verte) | Razer BlackShark V2 | micro du Razer BlackShark V2 |

Le changement s'applique aux trois rôles Windows (Console, Multimédia,
Communications) : Discord, Teams, les jeux, le navigateur… suivent tout seuls.

Un seul fichier `AudioSwitch.exe` : pas d'installation, pas de droits
administrateur, .NET déjà inclus dedans.

---

## Mode d'emploi

### 1. Récupérer AudioSwitch.exe

Deux façons, au choix :

**A. Sans rien installer (le plus simple)** — GitHub compile l'exe à chaque
modification :

1. Sur la page GitHub du projet, onglet **Actions**.
2. Cliquez sur la dernière ligne **« AudioSwitch (exe Windows) »** avec une
   coche verte ✅.
3. En bas, rubrique **Artifacts**, cliquez sur **AudioSwitch** : un fichier
   `AudioSwitch.zip` se télécharge. Ouvrez-le et copiez `AudioSwitch.exe`
   ailleurs.

**B. Le compiler soi-même** — voir [Compiler](#compiler) plus bas.

### 2. Le ranger

Créez un dossier, par exemple `Documents\AudioSwitch`, et mettez-y
`AudioSwitch.exe`. Évitez « Téléchargements » (on le vide parfois) : les
réglages sont enregistrés **à côté de l'exe**, dans `AudioSwitch.json`.

### 3. Le lancer

Double-cliquez sur `AudioSwitch.exe`.

> Si Windows affiche **« Windows a protégé votre ordinateur »** (normal pour un
> programme non signé) : cliquez sur **Informations complémentaires**, puis
> **Exécuter quand même**.

Rien ne s'ouvre en grand : AudioSwitch vit dans la **zone de notification**,
en bas à droite près de l'horloge. Si vous ne voyez pas l'icône, cliquez sur
la petite flèche **^** ; vous pouvez la glisser à côté de l'horloge pour
l'avoir toujours sous la main.

### 4. Premier lancement : vérifier les réglages

La fenêtre **Réglages** s'ouvre toute seule. AudioSwitch a déjà présélectionné
les périphériques dont le nom contient « BlackShark » ou « Razer » pour le
casque, et votre sortie actuelle pour les enceintes. Vérifiez :

- **Sortie (enceintes)** : vos enceintes (souvent « Haut-parleurs (Realtek…) »).
- **Micro** (mode Enceintes) : laissez **(ne pas changer le micro)**, ou
  choisissez par exemple une webcam.
- **Casque (sortie)** : « Haut-parleurs (Razer BlackShark V2…) ».
- **Casque (micro)** : « Microphone (Razer BlackShark V2…) ».
- **Raccourci clavier** : `Ctrl+Alt+H` par défaut. Pour le changer, cliquez
  dans la case et appuyez sur la nouvelle combinaison.

Cliquez sur **Enregistrer**.

> Le casque doit être **branché** pour apparaître dans les listes. Si vous
> l'avez branché après avoir ouvert la fenêtre, cliquez sur
> **Actualiser la liste**.

### 5. Utilisation au quotidien

- **Clic gauche** sur l'icône : bascule Enceintes ⇄ Casque.
- **Ctrl+Alt+H** (n'importe où, même en jeu) : pareil.
- **Clic droit** : menu
  - **Enceintes** / **Casque** : choisir directement un mode ;
  - **Réglages…** ;
  - **Lancer au démarrage de Windows** (coché = actif) ;
  - **Quitter**.

L'icône indique le mode actif : **bleue avec une enceinte** ou **verte avec un
casque**. Une petite notification confirme chaque bascule (désactivable dans
Réglages).

### 6. Lancer AudioSwitch automatiquement

Clic droit sur l'icône → **Lancer au démarrage de Windows**. C'est tout (pas
besoin d'être administrateur). Si vous déplacez l'exe plus tard, relancez-le
une fois depuis son nouvel emplacement : le chemin est mis à jour tout seul.

---

## Situations particulières

- **Casque débranché** quand vous demandez le mode Casque : une notification
  « Casque introuvable » s'affiche et rien n'est changé.
- **Casque débranché pendant l'utilisation** : AudioSwitch le remarque (en
  deux secondes environ) et repasse proprement sur les enceintes, avec une
  notification.
- **Casque rebranché sur un autre port USB** : Windows lui donne parfois un
  nouvel identifiant ; AudioSwitch le retrouve par son nom.
- **Vous changez de sortie depuis Windows** (panneau Son) : l'icône se met à
  jour. Si la sortie n'est ni les enceintes ni le casque, l'infobulle indique
  « autre sortie active » et un clic repasse sur le casque ou les enceintes.
- **« Raccourci indisponible »** : un autre programme utilise déjà cette
  combinaison ; choisissez-en une autre dans Réglages (ex. `Ctrl+Alt+F9`).
- **Mode Enceintes avec micro « (ne pas changer le micro) »** : en repassant
  sur les enceintes, le micro du casque reste le micro par défaut. Pour
  l'éviter, choisissez un autre micro dans la ligne **Micro** du mode
  Enceintes.
- **Recommencer à zéro** : quittez AudioSwitch, supprimez `AudioSwitch.json`
  à côté de l'exe, relancez : la détection automatique est refaite.

---

## Compiler

### Une seule fois : installer le SDK .NET 8

1. Téléchargez le **SDK .NET 8** (pas seulement le « Runtime ») pour
   **Windows x64** sur le site officiel de Microsoft :
   <https://dotnet.microsoft.com/download/dotnet/8.0>.
2. Installez-le (Suivant, Suivant…).
3. Vérifiez : ouvrez **Invite de commandes** (touche Windows, tapez `cmd`,
   Entrée) et tapez :

   ```
   dotnet --list-sdks
   ```

   Une ligne commençant par `8.0.` doit s'afficher.

### Compiler AudioSwitch

**Le plus simple** : double-cliquez sur `compiler.bat` (dans le dossier
`audioswitch`). Au bout d'une minute, une fenêtre s'ouvre sur le dossier
`publish` qui contient `AudioSwitch.exe`.

**Ou à la main**, dans l'Invite de commandes :

```
cd chemin\vers\audioswitch\src
dotnet publish -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -o ..\publish
```

Le résultat est `audioswitch\publish\AudioSwitch.exe` (environ 65 Mo, car
.NET est inclus : il n'y a rien d'autre à installer sur le PC qui l'utilise).

La toute première compilation télécharge des éléments de .NET depuis
Internet ; les suivantes sont plus rapides.

---

## Pour les curieux : comment c'est fait

C# .NET 8, WinForms, aucune bibliothèque externe.

| Fichier | Rôle |
|---|---|
| `src/Program.cs` | Démarrage, une seule instance à la fois |
| `src/TrayApp.cs` | Icône, menu, bascule, notifications, surveillance du casque |
| `src/CoreAudio.cs` | API Windows Core Audio : `IMMDeviceEnumerator` pour lister, `IPolicyConfig` pour changer le périphérique par défaut (rôles Console, Multimédia, Communications) |
| `src/SettingsForm.cs` | Fenêtre Réglages |
| `src/Settings.cs` | Lecture/écriture de `AudioSwitch.json`, détection BlackShark/Razer |
| `src/Hotkey.cs` | Raccourci clavier global (`RegisterHotKey`) |
| `src/Startup.cs` | Lancement au démarrage (clé `HKCU\…\Run`, sans droits admin) |
| `src/Icons.cs` | Icônes enceinte/casque dessinées par le programme |

`IPolicyConfig` n'est pas documentée par Microsoft, mais c'est celle
qu'utilise le panneau Son de Windows (et des outils comme EarTrumpet ou
SoundSwitch) ; elle est stable de Windows 7 à Windows 11.

Exemple de `AudioSwitch.json` :

```json
{
  "Speakers": { "Id": "{0.0.0.00000000}.{…}", "Name": "Haut-parleurs (Realtek(R) Audio)" },
  "SpeakersMic": null,
  "HeadsetOutput": { "Id": "{0.0.0.00000000}.{…}", "Name": "Haut-parleurs (Razer BlackShark V2)" },
  "HeadsetMic": { "Id": "{0.0.1.00000000}.{…}", "Name": "Microphone (Razer BlackShark V2)" },
  "Hotkey": "Ctrl+Alt+H",
  "ShowNotifications": true,
  "LastMode": "Headset"
}
```
