@echo off
REM Builds dist\AudioInventory\AudioInventory.exe (run on a Windows PC with Python 3 installed)
cd /d "%~dp0"
py -3 -m pip install --upgrade pyinstaller || goto :err
py -3 stamp_build.py || goto :err
py -3 -m PyInstaller --noconfirm --clean --windowed --name AudioInventory --icon icons\AudioInventory.ico --version-file installer\version_info.txt --hidden-import inventory.webserver --hidden-import inventory.webpage --hidden-import inventory.mdns --hidden-import inventory.selfcert --hidden-import inventory.winfirewall AudioInventory.py || goto :err
echo.
echo Done. Copy the folder dist\AudioInventory to any Windows PC and run AudioInventory.exe
if /i not "%~1"=="--no-pause" pause
exit /b 0
:err
echo Build failed.
if /i not "%~1"=="--no-pause" pause
exit /b 1
