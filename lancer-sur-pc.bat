@echo off
rem Simulation de l enceinte sur PC Windows : ecran + telecommande.
rem Double-cliquer sur ce fichier. Premiere fois : installe les modules Python.
cd /d "%~dp0"
where py >nul 2>nul || (
  echo Python est introuvable. Installez-le depuis https://www.python.org/downloads/
  echo en cochant "Add python.exe to PATH", puis relancez ce fichier.
  pause
  exit /b 1
)
py -3 -c "import pygame, numpy, flask, waitress" 2>nul || (
  echo Installation des modules Python...
  py -3 -m pip install --user -r requirements-dev.txt || (pause & exit /b 1)
)
py -3 tools\pc.py %*
if errorlevel 1 pause
