@echo off
cd /d "%~dp0"
set ATLAS_SCALE=1
where py >nul 2>nul
if errorlevel 1 (
  python -m unittest discover -s tests -v
) else (
  py -3 -m unittest discover -s tests -v
)
pause
