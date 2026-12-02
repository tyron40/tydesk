@echo off
echo ========================================
echo ZDesk Privacy Compliance Service Installer
echo ========================================
echo.

REM Check for Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH.
    echo Please install Python 3.8+ and try again.
    pause
    exit /b 1
)

echo [1/6] Checking Python version...
python -c "import sys; print('Python', sys.version)" && echo.

echo [2/6] Installing required packages...
pip install -r privacy-requirements.txt
pip install pywin32 schedule croniter

if errorlevel 1 (
    echo ERROR: Failed to install required packages.
    pause
    exit /b 1
)

echo [3/6] Creating Windows Service...
python privacy_service.py install

if errorlevel 1 (
    echo WARNING: Service installation failed. Attempting alternative method...
    sc create ZDeskPrivacyService binPath= "%CD%\privacy_service.py" start= auto
)

echo [4/6] Creating service directories...
mkdir "%LOCALAPPDATA%\ZDesk\Service" 2>nul
mkdir "%LOCALAPPDATA%\ZDesk\Service\results" 2>nul
mkdir "%LOCALAPPDATA%\ZDesk\Service\validations" 2>nul
mkdir "%LOCALAPPDATA%\ZDesk\Service\logs" 2>nul

echo [5/6] Creating scheduled tasks for geographic compliance...
schtasks /create /tn "ZDeskComplianceHourly" /tr "python \"%CD%\automated_scheduler.py\"" /sc hourly /mo 1 /f
schtasks /create /tn "ZDeskComplianceDaily" /tr "python \"%CD%\privacy_service.py\" debug" /sc daily /st 02:00 /f

echo [6/6] Starting services...
net start ZDeskPrivacyService 2>nul || echo Service will start on next reboot
schtasks /run /tn "ZDeskComplianceHourly"

echo.
echo ========================================
echo INSTALLATION COMPLETE
echo ========================================
echo.
echo Service installed: ZDeskPrivacyService
echo.
echo To manually start: net start ZDeskPrivacyService
echo To stop: net stop ZDeskPrivacyService
echo To view logs: %LOCALAPPDATA%\ZDesk\Service\service.log
echo.
echo Automated compliance testing is now configured:
echo • Hourly connectivity checks
echo • Daily comprehensive tests at 2 AM
echo • Geographic rotation every 6 hours
echo • Business hours compliance monitoring
echo.
echo To pair with dashboard, run: python pairing_tool.py
echo.
pause
