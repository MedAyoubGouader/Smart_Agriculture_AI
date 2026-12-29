@echo off
rem Lance le backend Django (port 8000) et le frontend React (port 5173)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -m venv .venv
.venv\Scripts\python -m pip install -q -r backend\requirements.txt
.venv\Scripts\python backend\manage.py migrate
.venv\Scripts\python backend\manage.py creer_admin
if not exist frontend\node_modules (cd frontend && call npm install && cd ..)
start "Backend Django" cmd /k ".venv\Scripts\python backend\manage.py runserver 8000"
start "Frontend React" cmd /k "cd frontend && npm run dev"
timeout /t 6 >nul
start http://localhost:5173
