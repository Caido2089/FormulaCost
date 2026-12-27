@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || python -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt -r requirements-build.txt || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --distpath . --workpath .build\freeze --noconfirm FormulaCost.spec
