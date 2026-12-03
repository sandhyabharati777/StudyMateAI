@echo off
setlocal
echo ============================================================
echo   Starting StudyMate AI (Backend + Frontend)
echo ============================================================
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\uvicorn.exe" (
    echo Backend environment not found. Please run setup.bat first.
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo Frontend dependencies not found. Please run setup.bat first.
    pause
    exit /b 1
)

echo Launching FastAPI backend on http://127.0.0.1:8000 ...
start "StudyMate AI - Backend (FastAPI)" cmd /k "cd /d "%~dp0backend" && ".venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

echo Launching React frontend on http://127.0.0.1:5173 ...
start "StudyMate AI - Frontend (Vite)" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo ============================================================
echo   StudyMate AI is running!
echo   - Frontend UI: http://127.0.0.1:5173
echo   - Backend API: http://127.0.0.1:8000
echo   - API Docs:    http://127.0.0.1:8000/docs
echo ============================================================
