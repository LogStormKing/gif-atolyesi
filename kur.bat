@echo off
chcp 65001 >nul
cd /d "%~dp0"
title GIF Atölyesi kurulumu
echo GIF Atölyesi kuruluyor. Bu pencere kapanana kadar bekle.
echo.
where ffmpeg >nul 2>nul
if errorlevel 1 if not exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" (
  echo ffmpeg yükleniyor...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
)
call :py_bul
if not defined PY_EXE (
  echo Python yükleniyor...
  winget install -e --id Python.Python.3.13 --accept-source-agreements --accept-package-agreements
  call :py_bul
)
if not defined PY_EXE goto hata
if not exist ".venv\Scripts\python.exe" "%PY_EXE%" %PY_ARG% -m venv .venv
if errorlevel 1 goto hata
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r gereksinim.txt
if errorlevel 1 goto hata
".venv\Scripts\python.exe" araclar_kur.py
if errorlevel 1 goto hata
echo.
echo Hazır. "GIF Atölyesi" kısayoluna çift tıkla.
if not "%1"=="sessiz" pause
exit /b 0

:py_bul
set "PY_EXE="
set "PY_ARG="
for %%V in (3.13 3.12 3.11) do if not defined PY_EXE (
  py -%%V -c "1" >nul 2>nul && ( set "PY_EXE=py" & set "PY_ARG=-%%V" )
)
for %%L in ("%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%SystemRoot%\py.exe") do (
  for %%V in (3.13 3.12 3.11) do if not defined PY_EXE if exist "%%~L" (
    "%%~L" -%%V -c "1" >nul 2>nul && ( set "PY_EXE=%%~L" & set "PY_ARG=-%%V" )
  )
)
for %%V in (313 312 311) do (
  for %%D in ("%LOCALAPPDATA%\Programs\Python\Python%%V" "%ProgramFiles%\Python%%V" "C:\Python%%V") do if not defined PY_EXE if exist "%%~D\python.exe" (
    "%%~D\python.exe" -c "1" >nul 2>nul && set "PY_EXE=%%~D\python.exe"
  )
)
if not defined PY_EXE (
  python -c "import sys; raise SystemExit(0 if (3,11)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>nul && set "PY_EXE=python"
)
exit /b 0

:hata
echo.
echo Kurulum tamamlanamadı. İnternet bağlantını denetleyip yeniden çalıştır.
if not "%1"=="sessiz" pause
exit /b 1
