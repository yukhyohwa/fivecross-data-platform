@echo off
setlocal
cd /d "%~dp0"
py -3.14 -B -m harness serve --port 8770
if errorlevel 1 pause
