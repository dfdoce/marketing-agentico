@echo off
rem Instala o actualiza marketing-agentico. Doble clic para ejecutar.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\instalar.ps1" %*
pause