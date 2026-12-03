@echo off
rem ============================================================
rem  Tools Omen - .exe compatible con Windows 7 / 8 / 10 / 11
rem  Requisitos (en el equipo donde compilas):
rem    1) Python 3.8.10 (ultima version que corre en Windows 7)
rem    2) pip install -r requirements-win7.txt
rem  IMPORTANTE: un .exe compilado con Python 3.9 o superior NO
rem  inicia en Windows 7.
rem ============================================================
python --version
pyinstaller --noconsole --onefile --name ToolsOmen ^
  --icon assets\toolsomen.ico ^
  --collect-submodules toolsomen --hidden-import PIL._tkinter_finder ^
  --add-data "assets;assets" --add-data "toolsomen\data;toolsomen\data" ^
  ToolsOmen.pyw
echo.
echo Listo: dist\ToolsOmen.exe
pause
