@echo off
rem Double-click: update to the latest JARVIS, run it, and copy the log for Claude.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_latest.ps1"
if errorlevel 1 pause
