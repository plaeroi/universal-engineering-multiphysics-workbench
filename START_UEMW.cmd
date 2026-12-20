@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\uemw.exe" (
  echo Install with: python -m venv .venv
  echo Then: .venv\Scripts\python -m pip install -e ".[dev]"
  exit /b 1
)
echo Open http://127.0.0.1:8766 after the server starts.
".venv\Scripts\uemw.exe" serve
