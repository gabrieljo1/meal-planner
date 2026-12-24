@echo off
rem Starts the meal planner GUI on this computer (http://localhost:8501).
rem First run: creates a .venv folder and installs the requirements into it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Setting up for the first time...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)
".venv\Scripts\python.exe" -m streamlit run app.py
goto :eof
:error
echo Setup failed. Check that Python 3.12 or newer is installed and on your PATH.
pause
