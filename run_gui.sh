#!/usr/bin/env sh
# Starts the meal planner GUI on this computer (http://localhost:8501).
# First run: creates a .venv folder and installs the requirements into it.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    echo "Setting up for the first time..."
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python -m streamlit run app.py
