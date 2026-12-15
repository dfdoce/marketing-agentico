@echo off
rem Instala o actualiza marketing-agentico. Doble clic para ejecutar.
setlocal
title Instalador de marketing-agentico
cd /d "%~dp0"
echo.
echo  Instalador de marketing-agentico
echo  Carpeta: %CD%
echo.
if not exist "%~dp0scripts\instalar.ps1" (
  echo  ERROR: no encuentro scripts\instalar.ps1 junto a este archivo.
  echo  Descomprime o clona el repositorio completo y ejecuta instalar.cmd desde esa carpeta.
  echo.
  pause
  exit /b 1
)
where powershell >nul 2>nul
if errorlevel 1 (
  echo  ERROR: no encuentro PowerShell en este equipo.
  echo.
  pause
  exit /b 1
)
rem Quita la marca de "descargado de Internet" para que Windows deje ejecutar los scripts.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath . -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\instalar.ps1" %*
set "CODIGO=%ERRORLEVEL%"
echo.
if not "%CODIGO%"=="0" (
  echo  El instalador ha terminado con errores. Revisa el mensaje de arriba
  echo  y el registro en data\logs\instalar.log
) else (
  echo  Instalacion terminada.
)
echo.
pause
exit /b %CODIGO%
