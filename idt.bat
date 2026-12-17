@echo off
rem Day Trader Skill for India - Windows launcher.
rem Double-click opens the menu; or in this folder type:  idt morning   idt setup   idt help
set "IDT_HOME=%~dp0trader"
where python >nul 2>nul
if %errorlevel%==0 (
  python "%~dp0india-day-trader\tools\idt.py" %*
) else (
  py -3 "%~dp0india-day-trader\tools\idt.py" %*
)
if "%~1"=="" pause
