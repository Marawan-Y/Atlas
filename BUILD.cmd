@echo off
cd /d "%~dp0"
echo Online company research. Public names may be sent to Wikidata.
echo Bootstraps or resumes. See START.cmd for the dashboard.
where py >nul 2>nul
if errorlevel 1 (
  python atlas.py initial
) else (
  py -3 atlas.py initial
)
pause
