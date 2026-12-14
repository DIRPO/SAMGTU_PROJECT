@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Установка библиотек...
python -m pip install -q -r requirements.txt
if not exist config\db_config.ini python setup.py
if not exist config\db_config.ini (
    echo.
    echo Настройка не завершена. Исправьте ошибку выше и запустите start.bat снова.
    pause
    exit /b 1
)
python gui.py
if errorlevel 1 pause
