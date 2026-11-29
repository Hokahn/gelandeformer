@echo off
rem Baut dist\Gelaendeformer.exe (einmalig: pip install pyinstaller in der .venv)
cd /d "%~dp0"
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm --onefile --name Gelaendeformer --paths app --add-data "app/static;static" --add-data "app/lang;lang" --collect-all rasterio --collect-all pyproj --collect-all manifold3d --collect-all shapely --hidden-import candle --hidden-import icetray --hidden-import contours --hidden-import peaks --hidden-import dem --hidden-import common --hidden-import i18n --hidden-import guide app\server.py
pause
