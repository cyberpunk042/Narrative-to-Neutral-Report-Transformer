@echo off
rem Double-click to install NTNRT (first time only), start it and open it in the browser.
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"

if exist "%PY%" goto packages
echo Creating a Python environment in .venv ...
set "FOUND="
for %%P in ("py -3" "python") do if not defined FOUND (
    %%~P -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set "FOUND=%%~P"
)
if not defined FOUND (
    echo.
    echo NTNRT needs Python 3.11 or newer. Install it from https://www.python.org/downloads/
    echo and start this file again.
    goto failed
)
%FOUND% -m venv .venv || goto failed

:packages
"%PY%" -c "import flask, spacy, structlog, yaml, pydantic, py3langid" >nul 2>&1 && goto model
echo Installing NTNRT. This takes a few minutes, the first time only ...
"%PY%" -m pip install -e ".[web]" || goto failed

:model
"%PY%" -c "import en_core_web_sm" >nul 2>&1 && goto start
echo Downloading the language model ...
"%PY%" -m spacy download en_core_web_sm || goto failed

:start
echo.
echo Keep this window open while you use NTNRT. Close it to stop.
"%PY%" -m web.server --open || goto failed
exit /b 0

:failed
echo.
echo NTNRT did not start. The lines above say why.
pause
exit /b 1
