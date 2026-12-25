@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [HATA] .venv sanal ortami bulunamadi.
    echo Lutfen once README.md dosyasindaki kurulum adimlarini uygulayin.
    pause
    exit /b 1
)

".venv\Scripts\pythonw.exe" main.py
if errorlevel 1 (
    echo Uygulama kapatildi veya bir hata olustu. Hata detaylari icin konsoldan calistiriliyor...
    ".venv\Scripts\python.exe" main.py
    pause
)
