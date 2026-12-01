@echo off
title Disc Backend Engine (FastAPI)
cd /d "%~dp0backend"
echo ========================================================
echo Starting Disc Backend Engine on http://127.0.0.1:8000
echo ========================================================
.\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
pause

