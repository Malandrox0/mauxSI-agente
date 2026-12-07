@echo off
rem Atalho para o launcher de desenvolvimento do mauxSI desktop.
rem Uso: apps\desktop\dev.cmd [--self-test]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0dev.ps1" %*
exit /b %ERRORLEVEL%
