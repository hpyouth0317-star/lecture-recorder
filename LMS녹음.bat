@echo off
cd /d "%~dp0"
if not exist python_path.txt (
  echo Run setup.bat first.
  pause
  exit /b 1
)
set /p PY=<python_path.txt
set "PYW=%PY:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PY%"
start "" "%PYW%" recorder.py
