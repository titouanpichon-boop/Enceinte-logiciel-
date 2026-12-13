@echo off
rem Compile AudioSwitch en un seul fichier publish\AudioSwitch.exe
cd /d "%~dp0src"
dotnet publish -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -o "%~dp0publish"
if errorlevel 1 (
  echo.
  echo La compilation a echoue. Le SDK .NET 8 est-il installe ?  ^(commande : dotnet --list-sdks^)
  pause
  exit /b 1
)
echo.
echo Termine : %~dp0publish\AudioSwitch.exe
explorer "%~dp0publish"
pause
