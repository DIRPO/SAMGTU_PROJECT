@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Установка библиотек и PyInstaller...
python -m pip install -q -r requirements.txt pyinstaller
echo Сборка PlanPro.exe (1-3 минуты)...
python -m PyInstaller --noconfirm --onefile --windowed --name PlanPro --add-data "sql;sql" --add-data "data;data" gui.py
if errorlevel 1 (
    echo Сборка не удалась. Текст ошибки выше.
    pause
    exit /b 1
)
echo.
echo Готово! Файл: dist\PlanPro.exe
pause
