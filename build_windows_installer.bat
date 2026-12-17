@echo off
REM Builds the Windows installer: dist\AudioInventory-Setup-<version>.exe
REM Run on a Windows PC with Python 3 installed. Inno Setup is installed automatically if needed.
setlocal
cd /d "%~dp0"
call build_windows.bat --no-pause || goto :err
for /f "delims=" %%v in ('py -3 -c "import inventory; print(inventory.__version__)"') do set APPVER=%%v
for /f "delims=" %%b in ('py -3 -c "import inventory; print(inventory.__build__)"') do set APPBUILD=%%b
call :find_iscc
if not defined ISCC (
  echo Inno Setup is needed to make the installer. Installing it with winget...
  winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements
  call :find_iscc
)
if not defined ISCC (
  echo Could not find Inno Setup. Install it from https://jrsoftware.org/isdl.php and run this again.
  goto :err
)
"%ISCC%" /Qp /DAppVersion=%APPVER% /DAppBuild=%APPBUILD% installer\AudioInventory.iss || goto :err
echo.
echo Done: dist\AudioInventory-Setup-%APPVER%.exe
if /i not "%~1"=="--no-pause" pause
exit /b 0

:find_iscc
set ISCC=
for %%G in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LOCALAPPDATA%\Programs") do (
  for %%H in ("Inno Setup 7" "Inno Setup 6") do (
    if not defined ISCC if exist "%%~G\%%~H\ISCC.exe" set "ISCC=%%~G\%%~H\ISCC.exe"
  )
)
if not defined ISCC for /f "delims=" %%p in ('where iscc 2^>nul') do if not defined ISCC set "ISCC=%%p"
exit /b 0

:err
echo Installer build failed.
if /i not "%~1"=="--no-pause" pause
exit /b 1
