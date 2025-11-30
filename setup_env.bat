@echo off
setlocal

echo [INFO] Проверяю наличие виртуальной среды...
if exist ".venv\Scripts\activate.bat" (
    echo [INFO] Виртуальная среда .venv уже существует.
) else (
    echo [INFO] Создаю виртуальную среду .venv
    python -m venv .venv || (
        echo [ERROR] Не удалось создать виртуальную среду.
        exit /b 1
    )
)

echo [INFO] Активирую виртуальную среду...
call ".venv\Scripts\activate.bat" || (
    echo [ERROR] Не удалось активировать виртуальную среду.
    exit /b 1
)

echo [INFO] Обновляю pip до последней версии...
python -m pip install --upgrade pip || (
    echo [ERROR] Не удалось обновить pip.
    exit /b 1
)

echo [INFO] Устанавливаю зависимости из requirements.txt...
python -m pip install -r requirements.txt || (
    echo [ERROR] Установка зависимостей завершилась с ошибкой.
    exit /b 1
)

echo [INFO] Виртуальная среда готова. Для ручного входа выполните:
echo     call .\.venv\Scripts\activate.bat

endlocal

