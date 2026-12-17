@echo off
REM Builds the Windows installer: dist\AudioInventory-Setup-<version>-<x64 or arm64>.exe
REM Run on a Windows PC with Python 3 installed. Inno Setup is installed automatically if needed.
setlocal
cd /d "%~dp0"
if not defined PY set "PY=py -3"
call build_windows.bat --no-pause || goto :err
for /f "delims=" %%v in ('%PY% -c "import inventory; print(inventory.__version__)"') do set APPVER=%%v
for /f "delims=" %%b in ('%PY% -c "import inventory; print(inventory.__build__)"') do set APPBUILD=%%b
REM the installer is for the same kind of Windows as the Python that built the app (x64 or ARM64)
for /f "delims=" %%a in ('%PY% -c "import sysconfig; print(sysconfig.get_platform())"') do set APPARCH=%%a
if /i "%APPARCH%"=="win-arm64" (set APPARCH=arm64) else (set APPARCH=x64)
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
"%ISCC%" /Qp /DAppVersion=%APPVER% /DAppBuild=%APPBUILD% /DAppArch=%APPARCH% installer\AudioInventory.iss || goto :err
echo.
echo Done: dist\AudioInventory-Setup-%APPVER%-%APPARCH%.exe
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
