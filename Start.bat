@echo off
setlocal
title OGS Local Voices
set "RUNTIME=%~dp0runtime"
set "PYTHON="
for /d %%P in ("%RUNTIME%\python\cpython-3.12.*") do if exist "%%P\python.exe" set "PYTHON=%%P\python.exe"
if not defined PYTHON goto missing
if not exist "%RUNTIME%\packages\.installed" goto missing
set "PYTHONHOME="
set "PYTHONPATH=%RUNTIME%\packages"
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "NUMBA_CACHE_DIR=%RUNTIME%\cache\numba"
echo Starting...
"%PYTHON%" -u "%~dp0app\server.py" %*
echo.
pause
exit /b
:missing
echo The voices are not installed yet: run Install.bat first.
echo.
pause
