@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo [1/5] Встановлюю Python-залежності...
python -m pip install --upgrade pip >nul
python -m pip install --upgrade -r requirements.txt pyinstaller
if errorlevel 1 goto :error

echo [2/5] Готую папку tools (mpv.exe + yt-dlp.exe)...
if not exist tools mkdir tools
if not exist "tools\yt-dlp.exe" (
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe' -OutFile 'tools\yt-dlp.exe'"
)
if not exist "tools\mpv.exe" (
  echo Завантажую mpv для Windows...
  powershell -NoProfile -Command ^
    "$ErrorActionPreference='Stop';" ^
    "$url='https://sourceforge.net/projects/mpv-player-windows/files/64bit/mpv-x86_64-latest.7z/download';" ^
    "Invoke-WebRequest -Uri $url -OutFile 'mpv.7z';" ^
    "if (Test-Path 'mpv_tmp') { Remove-Item 'mpv_tmp' -Recurse -Force };" ^
    "New-Item -ItemType Directory -Path 'mpv_tmp' | Out-Null;" ^
    "$seven=(Get-Command 7z -ErrorAction SilentlyContinue);" ^
    "if ($seven) { & $seven.Source x 'mpv.7z' -o'mpv_tmp' -y | Out-Null } else { & 'C:\Program Files\7-Zip\7z.exe' x 'mpv.7z' -o'mpv_tmp' -y | Out-Null };" ^
    "Copy-Item 'mpv_tmp\mpv.exe' 'tools\mpv.exe' -Force;" ^
    "Copy-Item 'mpv_tmp\*.dll' 'tools\' -Force -ErrorAction SilentlyContinue"
)
if not exist "tools\mpv.exe" (
  echo.
  echo НЕ ЗНАЙДЕНО tools\mpv.exe.
  echo Встанови mpv вручну або поклади mpv.exe та DLL у папку tools.
  goto :error
)

echo [3/5] Збираю Herter Music через PyInstaller...
if exist build rmdir /s /q build
if exist "dist\Herter Music" rmdir /s /q "dist\Herter Music"
python -m PyInstaller --noconfirm --clean --windowed ^
  --name "Herter Music" ^
  --icon "assets\icon.ico" ^
  --add-data "assets;assets" ^
  --add-data "tools;tools" ^
  --paths "." ^
  main.py
if errorlevel 1 goto :error

echo [4/5] Перевіряю, що tools поруч з exe...
xcopy /e /i /y "tools" "dist\Herter Music\tools" >nul

echo [5/5] Збираю інсталятор HerterMusic_Setup.exe...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup не знайдено. Встанови його: https://jrsoftware.org/isdl.php
  echo Готовий застосунок лежить у dist\Herter Music
  goto :done
)
"%ISCC%" herter-music.iss
if errorlevel 1 goto :error

:done
echo.
echo Готово!
echo Застосунок: dist\Herter Music\Herter Music.exe
echo Інсталятор: dist-installer\HerterMusic_Setup.exe
pause
exit /b 0

:error
echo.
echo Сталася помилка збірки. Перевір повідомлення вище.
pause
exit /b 1
