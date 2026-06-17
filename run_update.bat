@echo off
cd /d %~dp0

echo ----------------------------------------
echo %DATE% %TIME% - Starting Master Update
echo ----------------------------------------

python main.py --full

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] The update process encountered a critical error.
    pause
) else (
    echo.
    echo [SUCCESS] All tasks completed successfully.
)

echo ----------------------------------------
echo Finished at %TIME%
