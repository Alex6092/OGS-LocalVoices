@echo off
title OGS Local Voices - installation
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\install.ps1" %*
echo.
pause
