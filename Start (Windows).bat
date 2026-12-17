@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw -3 AudioInventory.py & exit /b)
where pythonw >nul 2>nul && (start "" pythonw AudioInventory.py & exit /b)
echo Python 3 was not found. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
pause
