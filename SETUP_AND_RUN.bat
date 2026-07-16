@echo off
setlocal
cd /d "%~dp0"
echo Setting up the SciPy optimization backend...
py -3 -m venv .venv
if errorlevel 1 goto :error
call .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 goto :error
echo Installing frontend packages...
call npm install
if errorlevel 1 goto :error
start "SciPy SLSQP Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
start "IIT Kanpur Optimizer Frontend" cmd /k "npm run dev"
echo.
echo Both services are starting. Open the Local URL shown in the frontend window.
pause
exit /b 0
:error
echo Setup failed. Check that Python 3, Node.js and internet access are available.
pause
exit /b 1
