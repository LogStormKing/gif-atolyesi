@echo off
chcp 65001 >nul
cd /d "%~dp0"
title GIF Atölyesi kurulumu
echo GIF Atölyesi kuruluyor. Bu pencere kapanana kadar bekle.
echo.
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo ffmpeg yükleniyor...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
)
set PY=
for %%V in (3.13 3.12 3.11) do if not defined PY ( py -%%V -c "1" >nul 2>nul && set "PY=py -%%V" )
if not defined PY (
  echo Python yükleniyor...
  winget install -e --id Python.Python.3.13 --accept-source-agreements --accept-package-agreements
  set "PY=py -3.13"
)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto hata
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r gereksinim.txt
if errorlevel 1 goto hata
".venv\Scripts\python.exe" araclar_kur.py
if errorlevel 1 goto hata
echo.
echo Hazır. "GIF Atölyesi" kısayoluna çift tıkla.
if not "%1"=="sessiz" pause
exit /b 0
:hata
echo.
echo Kurulum tamamlanamadı. İnternet bağlantını denetleyip yeniden çalıştır.
if not "%1"=="sessiz" pause
exit /b 1
