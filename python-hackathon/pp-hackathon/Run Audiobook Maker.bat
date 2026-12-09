@echo off
cd /d "%~dp0"
py desktop_app.py
if errorlevel 1 pause
