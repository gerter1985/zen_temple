@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo [1/6] Встановлюю Python-залежності...
python -m pip install --upgrade pip >nul
python -m pip install --upgrade -r requirements.txt pyinstaller
if errorlevel 1 goto :error

echo [2/6] Готую папку tools (mpv.exe + yt-dlp.exe + node.exe)...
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
if not exist "tools\node.exe" (
  echo Завантажую Node.js для торентів...
  powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $rel=(Invoke-RestMethod 'https://nodejs.org/dist/index.json' | Where-Object { $_.lts } | Select-Object -First 1); $v=$rel.version; $url='https://nodejs.org/dist/'+$v+'/node-'+$v+'-win-x64.zip'; Invoke-WebRequest -Uri $url -OutFile 'node.zip'; if (Test-Path 'node_tmp') { Remove-Item 'node_tmp' -Recurse -Force }; Expand-Archive 'node.zip' -DestinationPath 'node_tmp' -Force; $n=(Get-ChildItem -Path 'node_tmp' -Recurse -Filter 'node.exe' | Select-Object -First 1); Copy-Item $n.FullName 'tools\node.exe' -Force"
)
if not exist "tools\node.exe" (
  echo.
  echo НЕ ЗНАЙДЕНО tools\node.exe.
  echo Встанови Node.js вручну або поклади node.exe у папку tools.
  goto :error
)

echo [3/6] Встановлюю WebTorrent...
pushd torrent_engine
call npm install --omit=dev --no-audit --no-fund
if errorlevel 1 (
  popd
  goto :error
)
popd

echo [4/6] Збираю Herter Video через PyInstaller...
if exist build rmdir /s /q build
if exist "dist\Herter Video" rmdir /s /q "dist\Herter Video"
python -m PyInstaller --noconfirm --clean --windowed ^
  --name "Herter Video" ^
  --icon "assets\icon.ico" ^
  --add-data "assets;assets" ^
  --add-data "tools;tools" ^
  --add-data "torrent_engine;torrent_engine" ^
  --paths "." ^
  main.py
if errorlevel 1 goto :error

echo [5/6] Перевіряю, що tools поруч з exe...
xcopy /e /i /y "tools" "dist\Herter Video\tools" >nul

echo [6/6] Збираю інсталятор HerterVideo_Setup.exe...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup не знайдено. Встанови його: https://jrsoftware.org/isdl.php
  echo Готовий застосунок лежить у dist\Herter Video
  goto :done
)
"%ISCC%" herter-video.iss
if errorlevel 1 goto :error

:done
echo.
echo Готово!
echo Застосунок: dist\Herter Video\Herter Video.exe
echo Інсталятор: dist-installer\HerterVideo_Setup.exe
pause
exit /b 0

:error
echo.
echo Сталася помилка збірки. Перевір повідомлення вище.
pause
exit /b 1
