@echo off
chcp 65001 >nul
REM Builds SyncAgent.exe (for the GYM PC) and OwnerViewer.exe (for the OWNER PC).
REM Run from the project folder with your virtual environment activated.

python -m pip install --upgrade pyinstaller cryptography
if errorlevel 1 goto fail

python -m PyInstaller --noconfirm --clean --noconsole --onefile --name SyncAgent --icon assets\icon.ico sync_agent.py
if errorlevel 1 goto fail

python -m PyInstaller --noconfirm --clean --noconsole --onefile --name OwnerViewer --icon assets\icon.ico --add-data "assets;assets" owner_viewer.py
if errorlevel 1 goto fail

echo.
echo Done:
echo   dist\SyncAgent.exe   -> gym PC, in the same folder as gym.db
echo   dist\OwnerViewer.exe -> owner PC, any folder
echo Both need a config.json next to them with the SYNC_* settings.
pause
exit /b 0

:fail
echo.
echo Build FAILED - read the messages above.
pause
exit /b 1
