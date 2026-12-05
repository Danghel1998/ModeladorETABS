@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% -m pip install --quiet --upgrade comtypes pywebview
%PY% modelador_etabs.py
if errorlevel 1 pause
