@echo off
setlocal
echo ============================================================
echo   StudyMate AI - Automated Windows Setup
echo ============================================================
cd /d "%~dp0"

if not exist ".env" (
    echo [1/5] Creating .env from .env.example...
    copy ".env.example" ".env" >nul
) else (
    echo [1/5] .env already exists, keeping existing configuration.
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [2/5] Creating Python virtual environment...
    python -m venv "backend\.venv"
    if errorlevel 1 (
        echo ERROR: Failed to create Python virtual environment. Ensure Python 3.10+ is installed.
        pause
        exit /b 1
    )
) else (
    echo [2/5] Python virtual environment already exists.
)

echo [3/5] Installing backend Python dependencies...
"backend\.venv\Scripts\pip.exe" install -r "backend\requirements.txt"
if errorlevel 1 (
    echo ERROR: Failed to install backend dependencies.
    pause
    exit /b 1
)

echo [4/5] Initializing SQLite database and seeding prompt templates...
pushd "backend"
".venv\Scripts\python.exe" -c "from app.database import init_db, SessionLocal; from app.services.prompts.templates import seed_prompt_templates; init_db(); db = SessionLocal(); seed_prompt_templates(db); db.close(); print('Database ready.')"
popd
if errorlevel 1 (
    echo ERROR: Database initialization failed.
    pause
    exit /b 1
)

echo [5/5] Installing frontend Node.js dependencies...
pushd "frontend"
call npm install
popd
if errorlevel 1 (
    echo ERROR: Failed to install frontend dependencies.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Setup Complete!
echo   - Optional: Add GEMINI_API_KEY in StudyMateAI\.env
echo   - Run start.bat to launch backend and frontend.
echo ============================================================
pause
