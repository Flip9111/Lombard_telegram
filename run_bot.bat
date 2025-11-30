@echo off
setlocal EnableDelayedExpansion

for /f "tokens=4 delims=: " %%f in ('chcp') do set "_ORIG_CP=%%f"
chcp 65001 >nul

echo [INFO] Подготовка к запуску бота...

set "PROJECT_DIR=%~dp0"
cd /d "%PROJECT_DIR%" || (
    echo [ERROR] Не удалось перейти в корневую директорию проекта.
    goto :restore_cp
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Не найдена виртуальная среда .venv. Создайте её командой: python -m venv .venv
    goto :restore_cp
)

set "ENV_FILE=%~1"
if "%ENV_FILE%"=="" set "ENV_FILE=.env"

if exist "%ENV_FILE%" (
    echo [INFO] Загружаю переменные окружения из "%ENV_FILE%".
    for /f "usebackq tokens=* delims=" %%i in ("%ENV_FILE%") do (
        set "line=%%i"
        if not "!line!"=="" (
            if not "!line:~0,1!"=="#" (
                for /f "tokens=1* delims==" %%a in ("!line!") do (
                    set "%%a=%%b"
                )
            )
        )
    )
) else (
    echo [WARN] Файл "%ENV_FILE%" не найден. Будут использованы системные переменные и .env.
)

echo [INFO] Активирую виртуальную среду...
call ".venv\Scripts\activate.bat" || (
    echo [ERROR] Не удалось активировать виртуальную среду.
    goto :restore_cp
)

echo [INFO] Запускаю бота...
python run.py
set "EXIT_CODE=%ERRORLEVEL%"
if %EXIT_CODE%==0 (
    echo [INFO] Бот завершил работу.
) else (
    echo [ERROR] Бот завершился с кодом %EXIT_CODE%.
)

deactivate >nul 2>&1

:restore_cp
if defined _ORIG_CP chcp %_ORIG_CP% >nul
endlocal
