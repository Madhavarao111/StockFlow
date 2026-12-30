@echo off
cd /d "%~dp0"
if exist runtime\python.exe (
  runtime\python.exe recovery.py
) else if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe recovery.py
) else (
  python recovery.py
)
pause
