@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1
python -B scripts\update-site.py --publish
set "RESULT=%ERRORLEVEL%"
popd
echo.
echo Exit code: %RESULT%
pause
exit /b %RESULT%
