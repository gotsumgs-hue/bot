@echo off
cd /d "%~dp0"
title Trade-Garage paper bot
where py >nul 2>nul && (py -3 -m bot.server %* & goto end)
where python >nul 2>nul && (python -m bot.server %* & goto end)
echo Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" when installing.
:end
pause
