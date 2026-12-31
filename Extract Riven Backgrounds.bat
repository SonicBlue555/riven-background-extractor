@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0extract_riven.py" %*
    exit /b
)
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw "%~dp0extract_riven.py" %*
    exit /b
)
where python >nul 2>nul
if not errorlevel 1 (
    python "%~dp0extract_riven.py" %*
    exit /b
)
echo Python 3 was not found. Install Python 3 from https://www.python.org/downloads/
echo then run extract_riven.py again.
pause
