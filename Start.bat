@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Erster Start: Python-Umgebung wird eingerichtet, das dauert ein paar Minuten ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
)
echo Gelaendeformer laeuft auf http://127.0.0.1:8765  -  Fenster offen lassen, zum Beenden schliessen.
.venv\Scripts\python app\server.py
pause
