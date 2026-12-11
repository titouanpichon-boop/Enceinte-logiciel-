@echo off
rem Simulation de l enceinte sur PC Windows : ecran + telecommande.
rem Double-cliquer sur ce fichier : installe ce qui manque (Python, ffmpeg,
rem modules), cree l icone "Enceinte (simulation)" sur le Bureau et lance.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0simulateur.ps1"
if errorlevel 1 pause
