@echo off
cd /d "%~dp0"
echo Atlas - preparing local database. First launch imports all four parts.
where py >nul 2>nul
if errorlevel 1 (
  python atlas.py serve
) else (
  py -3 atlas.py serve
)
if errorlevel 1 pause
