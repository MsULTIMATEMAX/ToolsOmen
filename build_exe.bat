@echo off
rem Genera ToolsOmen.exe (Windows). Requiere: pip install pyinstaller pillow numpy
pyinstaller --noconsole --onefile --name ToolsOmen ^
  --icon assets\toolsomen.ico ^
  --collect-submodules toolsomen --hidden-import PIL._tkinter_finder ^
  --add-data "assets;assets" --add-data "toolsomen\data;toolsomen\data" ^
  ToolsOmen.pyw
