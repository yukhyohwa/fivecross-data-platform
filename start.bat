@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -m harness serve --port 8770
if errorlevel 1 pause
