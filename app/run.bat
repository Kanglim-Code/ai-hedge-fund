@echo off
setlocal
REM AI Hedge Fund Web Application Setup and Runner (Windows)
REM Run this file from anywhere; it uses the repository-local Python 3.11 environment.

set "INFO=[INFO]"
set "SUCCESS=[SUCCESS]"
set "WARNING=[WARNING]"
set "ERROR=[ERROR]"
set "APP_DIR=%~dp0"
set "ROOT_DIR=%APP_DIR%.."
set "VENV_PYTHON=%ROOT_DIR%\.venv\Scripts\python.exe"

cd /d "%APP_DIR%"

REM Check Node.js
where node >nul 2>&1
if %errorlevel% neq 0 (
    echo %ERROR% Node.js is not installed. Please install from https://nodejs.org/
    pause
    exit /b 1
)

REM Check npm
where npm >nul 2>&1
if %errorlevel% neq 0 (
    echo %ERROR% npm is not installed. Please install Node.js from https://nodejs.org/
    pause
    exit /b 1
)

REM Use the repository-local Python 3.11 environment.
if not exist "%VENV_PYTHON%" (
    echo %WARNING% Local Python environment not found. Creating .venv with Python 3.11...
    where uv >nul 2>&1
    if %errorlevel% neq 0 (
        echo %ERROR% uv is required for the first setup. Install it from https://docs.astral.sh/uv/
        pause
        exit /b 1
    )
    pushd "%ROOT_DIR%"
    uv venv --python 3.11 .venv
    if %errorlevel% neq 0 (
        popd
        echo %ERROR% Failed to create the local Python environment.
        pause
        exit /b 1
    )
    uv pip install --python ".venv\Scripts\python.exe" -e .
    if %errorlevel% neq 0 (
        popd
        echo %ERROR% Failed to install backend dependencies.
        pause
        exit /b 1
    )
    popd
)

"%VENV_PYTHON%" -c "import uvicorn, fastapi, sqlalchemy" >nul 2>&1
if %errorlevel% neq 0 (
    echo %INFO% Installing backend dependencies into the local environment...
    where uv >nul 2>&1
    if %errorlevel% neq 0 (
        echo %ERROR% uv is required to repair the local environment.
        pause
        exit /b 1
    )
    pushd "%ROOT_DIR%"
    uv pip install --python ".venv\Scripts\python.exe" -e .
    if %errorlevel% neq 0 (
        popd
        echo %ERROR% Failed to install backend dependencies.
        pause
        exit /b 1
    )
    popd
)

echo %SUCCESS% Local Python 3.11 environment is ready!

REM Ensure correct working directory
if not exist "frontend" (
    echo %ERROR% This script must be run from the app\ directory
    echo %ERROR% Please navigate to the app\ directory and run: run.bat
    pause
    exit /b 1
)

if not exist "backend" (
    echo %ERROR% This script must be run from the app\ directory
    echo %ERROR% Please navigate to the app\ directory and run: run.bat
    pause
    exit /b 1
)

echo.
echo %INFO% AI Hedge Fund Web Application Setup
echo %INFO% This script will install dependencies and start both frontend and backend services
echo.

REM Check for .env
if not exist "..\.env" (
    if exist "..\.env.example" (
        echo %WARNING% No .env file found. Creating from .env.example...
        copy "..\.env.example" "..\.env"
        echo %WARNING% Please edit ..\.env to add your API keys:
        echo %WARNING%   - OPENAI_API_KEY=your-openai-api-key
        echo %WARNING%   - GROQ_API_KEY=your-groq-api-key
        echo %WARNING%   - FINANCIAL_DATASETS_API_KEY=your-financial-datasets-api-key
        echo.
    ) else (
        echo %ERROR% No .env or .env.example file found in the root directory.
        echo %ERROR% Please create a .env file with your API keys.
        pause
        exit /b 1
    )
) else (
    echo %SUCCESS% Environment file (.env)
)

REM Setup database
echo %INFO% Setting up database...
echo %INFO% Database: SQLite (hedge_fund.db)
echo %INFO% Location: Project root directory
echo %INFO% Tables will be created automatically on first backend startup

if exist "..\hedge_fund.db" (
    echo %SUCCESS% Database file already exists
) else (
    echo %INFO% Database will be created when backend starts for the first time
)

REM Backend dependencies were verified above using the local .venv.
echo %SUCCESS% Backend dependencies already installed

REM Install frontend dependencies
echo %INFO% Installing frontend dependencies...
cd frontend

if exist "node_modules" (
    echo %SUCCESS% Frontend dependencies already installed
) else (
    echo %INFO% Installing Node.js dependencies...
    npm install
    if %errorlevel% neq 0 (
        echo %ERROR% Failed to install frontend dependencies
        pause
        exit /b 1
    )
    echo %SUCCESS% Frontend dependencies installed
)

cd ..

REM Start services
echo %INFO% Starting the AI Hedge Fund web application...
echo %INFO% Press Ctrl+C to stop all services
echo.

REM Start backend
echo %INFO% Launching backend server...
REM Run from project root to ensure proper Python imports
cd ..
start "AI Finance Backend" /b "%VENV_PYTHON%" -m uvicorn app.backend.main:app --host 127.0.0.1 --port 8000
cd app

ping 127.0.0.1 -n 4 >nul

REM Check database initialization
echo %INFO% Checking database initialization...
ping 127.0.0.1 -n 3 >nul

if exist "..\hedge_fund.db" (
    echo %SUCCESS% Database initialized successfully
) else (
    echo %WARNING% Database file not found, but will be created on first API call
)

REM Start frontend
echo %INFO% Launching frontend development server...
cd frontend
start "AI Finance Frontend" /b npm run dev -- --host 127.0.0.1
cd ..

ping 127.0.0.1 -n 6 >nul

echo %INFO% Opening browser...
ping 127.0.0.1 -n 3 >nul
start http://localhost:5173

echo.
echo %SUCCESS% AI Hedge Fund web application is now running
echo %INFO% Frontend: http://localhost:5173
echo %INFO% Backend:  http://localhost:8000
echo %INFO% Docs:     http://localhost:8000/docs
echo %INFO% Database: SQLite (hedge_fund.db in project root)
echo.
echo %INFO% Press any key to stop both services...
pause >nul

REM Stop services
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8000 .*LISTENING"') do taskkill /f /pid %%P >nul 2>&1
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":5173 .*LISTENING"') do taskkill /f /pid %%P >nul 2>&1

echo %SUCCESS% Services stopped. Goodbye
pause
