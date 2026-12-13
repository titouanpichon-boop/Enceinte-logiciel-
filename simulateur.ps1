# Enceinte "Ferrofluid One" - simulateur pour Windows 10 / 11.
#
# Installation (ou mise a jour) en une commande : ouvrir le Terminal
# (clic droit sur le menu Demarrer > Terminal), coller cette ligne, Entree :
#
#   irm https://raw.githubusercontent.com/titouanpichon-boop/Enceinte-logiciel-/HEAD/simulateur.ps1 | iex
#
# Le script, sans droits administrateur :
#   1. installe Python 3.13 et ffmpeg s'ils manquent (winget) ;
#   2. telecharge le logiciel dans %LOCALAPPDATA%\Enceinte\logiciel ;
#   3. prepare un Python dedie (pygame, numpy, Flask, waitress) ;
#   4. cree l'icone "Enceinte (simulation)" sur le Bureau et dans le menu Demarrer ;
#   5. lance la simulation (fenetre de l'ecran + telecommande dans le navigateur).
#
# Ensuite, la simulation se met a jour toute seule a chaque lancement
# (tools/miseajour.py) : plus besoin de relancer ce script.
#
# Fichier en ASCII volontairement : "irm | iex" lit mal les accents et les BOM.
# Tout est dans un bloc { } : les reglages ne restent pas dans le Terminal.

& {
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # telechargements bien plus rapides
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Repo   = 'titouanpichon-boop/Enceinte-logiciel-'
$Branch = 'claude/bluetooth-speaker-display-12cl2g'
$Base   = Join-Path $env:LOCALAPPDATA 'Enceinte'
$Venv   = Join-Path $Base 'python'
$Links  = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'
$OneLiner = "irm https://raw.githubusercontent.com/$Repo/HEAD/simulateur.ps1 | iex"

# Lance depuis un dossier deja telecharge (lancer-sur-pc.bat) : on l'utilise tel quel.
$LocalDir = $null
if ($PSCommandPath) {
    $d = Split-Path -Parent $PSCommandPath
    if (Test-Path (Join-Path $d 'enceinte\display')) { $LocalDir = $d }
}
$App = if ($LocalDir) { $LocalDir } else { Join-Path $Base 'logiciel' }

function Step([string]$Text) { Write-Host ''; Write-Host "==> $Text" -ForegroundColor Cyan }
function Info([string]$Text) { Write-Host "    $Text" }

function Update-PathFromRegistry {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user;$Links"
}

function Test-Winget { return [bool](Get-Command winget -ErrorAction SilentlyContinue) }

function Invoke-Winget([string]$Id) {
    & winget install -e --id $Id --scope user --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        # certains paquets refusent --scope user : on reessaie sans
        & winget install -e --id $Id --silent --accept-package-agreements --accept-source-agreements
    }
    Update-PathFromRegistry
}

# Python 3.10 a 3.13 (pygame n'a pas toujours de version pour le tout dernier Python)
function Find-Python {
    $candidates = @()
    foreach ($v in @('3.13', '3.12', '3.11', '3.10')) {
        $candidates += , @('py', "-$v")
        $p = Join-Path $env:LOCALAPPDATA ("Programs\Python\Python" + $v.Replace('.', '') + "\python.exe")
        $candidates += , @($p)
    }
    $candidates += , @('python')
    foreach ($c in $candidates) {
        $exe = $c[0]
        $pre = @()
        if ($c.Count -gt 1) { $pre = @($c[1]) }
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $out = & $exe @pre -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        } catch { continue }
        if ($LASTEXITCODE -ne 0 -or -not $out) { continue }
        $ver = [version]("$out".Trim())
        if ($ver -ge [version]'3.10' -and $ver -lt [version]'3.14') {
            return [pscustomobject]@{ Exe = $exe; Pre = $pre; Version = "$ver" }
        }
    }
    return $null
}

function Install-Python {
    if (Test-Winget) {
        Info 'Installation de Python 3.13 (winget)...'
        Invoke-Winget 'Python.Python.3.13'
    } else {
        Info 'Telechargement de Python 3.13 depuis python.org...'
        $setup = Join-Path $env:TEMP 'python-3.13-setup.exe'
        Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.13.1/python-3.13.1-amd64.exe' -OutFile $setup
        Start-Process $setup -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1' -Wait
        Remove-Item $setup -ErrorAction SilentlyContinue
        Update-PathFromRegistry
    }
}

function Stop-Simulation {
    # la simulation garde des fichiers ouverts (polices) : on l'arrete avant la mise a jour
    Get-Process python, pythonw -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($Venv, [StringComparison]::OrdinalIgnoreCase) } |
        Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
}

function Get-LatestVersion {
    # numero de la derniere version (commit) : note dans VERSION pour la mise a jour automatique
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Headers @{ Accept = 'application/vnd.github.sha'; 'User-Agent' = 'enceinte' } "https://api.github.com/repos/$Repo/commits/HEAD"
        $c = $r.Content
        if ($c -is [byte[]]) { $c = [Text.Encoding]::ASCII.GetString($c) }
        $c = "$c".Trim()
        if ($c -match '^[0-9a-f]{40}$') { return $c }
    } catch { }
    return $null
}

function Get-Software {
    $zip = Join-Path $env:TEMP 'enceinte-logiciel.zip'
    $tmp = Join-Path $env:TEMP 'enceinte-logiciel'
    $sha = Get-LatestVersion
    $ref = if ($sha) { $sha } else { "refs/heads/$Branch" }
    Invoke-WebRequest -UseBasicParsing "https://codeload.github.com/$Repo/zip/$ref" -OutFile $zip
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $zip -DestinationPath $tmp -Force
    $inner = Get-ChildItem $tmp -Directory | Select-Object -First 1
    if (Test-Path $App) { Remove-Item $App -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Base | Out-Null
    Move-Item $inner.FullName $App
    if ($sha) { Set-Content -Path (Join-Path $App 'VERSION') -Value $sha -Encoding Ascii }
    Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

function New-Shortcut([string]$Path, [string]$Target, [string]$Arguments, [string]$Description) {
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut($Path)
    $lnk.TargetPath = $Target
    $lnk.Arguments = $Arguments
    $lnk.WorkingDirectory = $App
    $lnk.IconLocation = (Join-Path $App 'tools\windows\enceinte.ico')
    $lnk.Description = $Description
    $lnk.Save()
}

try {
    Write-Host ''
    Write-Host 'Enceinte Ferrofluid One - simulateur pour PC' -ForegroundColor White
    Update-PathFromRegistry

    Step 'Python'
    $py = Find-Python
    if (-not $py) {
        Install-Python
        $py = Find-Python
    }
    if (-not $py) {
        throw "Python n'a pas pu etre installe. Installez Python 3.13 depuis https://www.python.org/downloads/ (cocher 'Add python.exe to PATH'), puis relancez."
    }
    Info "Python $($py.Version) trouve."

    Step 'ffmpeg (pour les videos)'
    if (Get-Command ffmpeg -ErrorAction SilentlyContinue) {
        Info 'ffmpeg deja installe.'
    } elseif (Test-Winget) {
        Info 'Installation de ffmpeg (winget, une minute environ)...'
        try { Invoke-Winget 'Gyan.FFmpeg' } catch { }
        if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Info 'ffmpeg installe.' }
        else { Write-Host '    ffmpeg non installe : tout marche sauf les videos.' -ForegroundColor Yellow }
    } else {
        Write-Host '    winget absent : ffmpeg non installe, tout marche sauf les videos.' -ForegroundColor Yellow
    }

    Stop-Simulation
    if ($LocalDir) {
        Step "Logiciel : dossier $App"
    } else {
        Step 'Telechargement du logiciel'
        Get-Software
        Info $App
    }

    Step 'Modules Python (pygame, numpy, Flask, waitress)'
    $vpy = Join-Path $Venv 'Scripts\python.exe'
    if (-not (Test-Path $vpy)) {
        & $py.Exe @($py.Pre) -m venv $Venv
        if ($LASTEXITCODE -ne 0) { throw 'Creation du Python dedie impossible.' }
    }
    $req = Join-Path $App 'requirements-pc.txt'
    if (Test-Path $req) {
        & $vpy -m pip install --disable-pip-version-check --quiet --upgrade -r $req
    } else {
        & $vpy -m pip install --disable-pip-version-check --quiet --upgrade pygame numpy flask waitress
    }
    if ($LASTEXITCODE -ne 0) { throw 'Installation des modules Python impossible (connexion Internet ?).' }
    Info 'Modules installes.'

    Step 'Icones'
    $pyw = Join-Path $Venv 'Scripts\pythonw.exe'
    $pc = '"' + (Join-Path $App 'tools\pc.py') + '"'
    $desktop = [Environment]::GetFolderPath('Desktop')
    $programs = [Environment]::GetFolderPath('Programs')
    New-Shortcut (Join-Path $desktop 'Enceinte (simulation).lnk') $pyw $pc 'Ecran et telecommande de l enceinte, simules sur le PC'
    New-Shortcut (Join-Path $programs 'Enceinte (simulation).lnk') $pyw $pc 'Ecran et telecommande de l enceinte, simules sur le PC'
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    New-Shortcut (Join-Path $programs 'Enceinte - mettre a jour.lnk') $ps "-NoExit -NoProfile -ExecutionPolicy Bypass -Command `"$OneLiner`"" 'Telecharge la derniere version du logiciel de l enceinte'
    Info 'Bureau et menu Demarrer : "Enceinte (simulation)".'

    Step 'Lancement'
    Start-Process $pyw -ArgumentList $pc -WorkingDirectory $App
    Write-Host ''
    Write-Host 'Pret ! La fenetre de l ecran s ouvre, puis la telecommande dans le navigateur' -ForegroundColor Green
    Write-Host '(http://localhost:8080). La prochaine fois : icone "Enceinte (simulation)" du Bureau.' -ForegroundColor Green
    Write-Host 'Mises a jour : automatiques a chaque lancement de l icone (Internet necessaire).'
    Write-Host ''
} catch {
    Write-Host ''
    Write-Host "Erreur : $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Copiez ce message pour obtenir de l aide.' -ForegroundColor Red
    if ($LocalDir) { exit 1 }
}
}
