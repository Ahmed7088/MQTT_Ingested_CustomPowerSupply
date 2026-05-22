@echo off
echo Building repair and logging tools...

REM Create virtual environment for tools
python -m venv tools_env
call tools_env\Scripts\activate.bat

REM Install required packages
pip install pyinstaller

REM Build repair tool
pyinstaller --onefile repair.py ^
    --name repair ^
    --clean ^
    --log-level WARN ^
    --add-data "resources;resources" ^
    --icon resources\repair.ico

REM Build log viewer
pyinstaller --onefile logviewer.py ^
    --name logviewer ^
    --clean ^
    --log-level WARN ^
    --add-data "resources;resources" ^
    --icon resources\log.ico ^
    --windowed

REM Copy executables to tools directory
mkdir ..\tools 2>nul
copy /Y dist\repair.exe ..\tools\
copy /Y dist\logviewer.exe ..\tools\

REM Copy icons
copy /Y resources\repair.ico ..\tools\
copy /Y resources\log.ico ..\tools\

REM Cleanup
rmdir /S /Q build dist
deactivate
rmdir /S /Q tools_env

echo Done building tools.
