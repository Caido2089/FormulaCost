@echo off
setlocal
cd /d "%~dp0"
if exist "FormulaCost.exe" (
  start "" "%~dp0FormulaCost.exe"
  exit /b
)
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || python -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -c "from PySide6 import QtWidgets, QtSvg; import pydantic, openpyxl, reportlab; from ortools.linear_solver import pywraplp" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt || goto fail
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0desktop_app.py"
exit /b
:fail
echo FormulaCost needs Python 3.12 and internet access during setup.
pause
exit /b 1
