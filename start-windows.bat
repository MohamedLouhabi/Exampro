@echo off
REM Enhanced Exam System - Complete Startup Script
REM Double-click to start all servers

echo ============================================================
echo   ENHANCED EXAM SYSTEM - COMPLETE EDITION
echo ============================================================
echo.
echo Features:
echo   - Class Management
echo   - Teacher Question Creation
echo   - Exam Assignment to Classes
echo   - Student Enrollment
echo   - Enhanced Permissions
echo.
echo ============================================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not installed!
    echo Please install Python from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [OK] Python found
echo.

echo Starting servers...
echo.

echo [1/5] Starting Question Server (Port 8002)...
start "Question Server" cmd /k "cd /d %~dp0 && python servers\question_server.py"
timeout /t 3 /nobreak >nul

echo [2/5] Starting Grading Server (Port 8003)...
start "Grading Server" cmd /k "cd /d %~dp0 && python servers\grading_server.py"
timeout /t 3 /nobreak >nul

echo [3/5] Starting Admin Server (Port 8004)...
start "Admin Server" cmd /k "cd /d %~dp0 && python servers\admin_server.py"
timeout /t 3 /nobreak >nul

echo [4/5] Starting Exam Server (Port 8001)...
start "Exam Server" cmd /k "cd /d %~dp0 && python servers\exam_server.py"
timeout /t 4 /nobreak >nul

echo [5/5] Starting Web Application (Port 5000)...
start "Web Application" cmd /k "cd /d %~dp0 && python web\web_app.py"
timeout /t 3 /nobreak >nul

echo.
echo ============================================================
echo   ALL SERVERS STARTED!
echo ============================================================
echo.
echo Open your browser: http://localhost:5000
echo.
echo Demo Accounts:
echo   Teacher: teacher / teacher123
echo   Student1: student1 / student123
echo   Student2: student2 / student123
echo.
echo New Features Available:
echo   - Create and manage classes
echo   - Create questions from scratch
echo   - Assign exams to specific classes
echo   - Enroll students in classes
echo.
echo To stop: Close each server window
echo.
pause
