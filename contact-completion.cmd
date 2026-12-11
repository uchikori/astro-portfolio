@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set PYTHONUTF8=1
python -B scripts\contact-completion.py manage
set "RESULT=%ERRORLEVEL%"
popd
pause
exit /b %RESULT%
