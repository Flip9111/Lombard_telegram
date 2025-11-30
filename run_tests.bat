@echo off
setlocal EnableDelayedExpansion

for /f "tokens=4 delims=: " %%f in ('chcp') do set "_ORIG_CP=%%f"
chcp 65001 >nul

echo [INFO] Завершаю висящие процессы python...
for /f "skip=3 tokens=1" %%p in ('tasklist /FI "IMAGENAME eq python.exe"') do (
    if "%%p"=="python.exe" taskkill /F /IM python.exe >nul 2>&1
)

rem ------------------------------------------------------------
rem  run_tests.bat - запускает бота в тестовом окружении
rem  Использование: run_tests.bat [env-файл]
rem  По умолчанию загружает переменные из test.env (если существует)
rem ------------------------------------------------------------

set "PROJECT_DIR=%~dp0"
cd /d "%PROJECT_DIR%" || (
    echo [ERROR] Не удалось перейти в корневую директорию проекта.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Не найдена виртуальная среда .venv. Создайте её командой: python -m venv .venv
    exit /b 1
)

set "CMD=%~1"
set "ENV_FILE=%~2"
if "%CMD%"=="" set "CMD=run"
if "%ENV_FILE%"=="" set "ENV_FILE=test.env"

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

call ".venv\Scripts\activate.bat" || (
    echo [ERROR] Не удалось активировать виртуальную среду.
    exit /b 1
)

if /I "%CMD%"=="test" (
    echo [INFO] Запускаю pytest...
    pytest
    if errorlevel 1 (
        echo [ERROR] Тесты завершились с ошибками.
    ) else (
        echo [INFO] Тесты успешно пройдены.
    )
) else (
    echo [INFO] Запускаю тестовый бот...
    python run.py

    if errorlevel 1 (
        echo [ERROR] Тестовый запуск завершился с ошибкой.
    ) else (
        echo [INFO] Бот завершил работу.
    )
)

if defined _ORIG_CP chcp %_ORIG_CP% >nul

endlocal

