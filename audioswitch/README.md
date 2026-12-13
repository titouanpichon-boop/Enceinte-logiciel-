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

## Installation (2 minutes, rien à compiler)

1. **Téléchargez `AudioSwitch.exe`** et mettez-le dans un dossier qui ne
   bouge pas, par exemple `Documents\AudioSwitch`.
2. **Branchez le casque**, puis **double-cliquez** sur `AudioSwitch.exe`.
   > Si Windows affiche « Windows a protégé votre ordinateur » : cliquez sur
   > **Informations complémentaires** puis **Exécuter quand même** (normal pour
   > un programme non signé, une seule fois).
3. C'est tout. Une notification « AudioSwitch est prêt ✔ » indique le casque
   et les enceintes trouvés. AudioSwitch se relancera tout seul à chaque
   démarrage de Windows.

L'icône est en bas à droite, près de l'horloge (sous la petite flèche **^**
si vous ne la voyez pas ; glissez-la à côté de l'horloge pour l'avoir sous la
main).

Si le casque ou les enceintes n'ont pas été trouvés, la fenêtre **Réglages**
s'ouvre : choisissez-les dans les listes puis **Enregistrer**. Vous pouvez la
rouvrir à tout moment par clic droit → **Réglages…** (pour choisir un micro en
mode Enceintes ou changer le raccourci).

## Utilisation au quotidien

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

## Démarrage automatique

Activé tout seul au premier lancement. Pour l'arrêter : clic droit sur l'icône
→ décocher **Lancer au démarrage de Windows** (pas besoin d'être administrateur). Si vous déplacez l'exe plus tard, relancez-le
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

## Compiler (facultatif, pour les développeurs)

L'exe est aussi compilé automatiquement par GitHub (onglet **Actions**,
dernière exécution « AudioSwitch (exe Windows) », rubrique **Artifacts**).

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
