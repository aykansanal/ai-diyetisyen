@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ilk calistirma: Python ortami kuruluyor, birkac dakika surebilir...
    py -3 -m venv .venv || python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)
.venv\Scripts\python.exe -m streamlit run app.py
if errorlevel 1 pause
