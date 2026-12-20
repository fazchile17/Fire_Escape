@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Falta el entorno Python. Revisa README.md para la instalacion inicial.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" presentar.py %*
if errorlevel 1 pause
