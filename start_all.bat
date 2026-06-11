@echo off
echo =================================================================
echo        BookLeaf Publishing Cover Validation Pipeline Launcher
echo =================================================================
echo.

echo Starting FastAPI backend on port 5001...
start "BookLeaf Backend" cmd /k "cd backend && python main.py"



echo.
echo =================================================================
echo All services have been launched! 
echo - Backend API:    http://localhost:5001
echo =================================================================
echo.
pause
