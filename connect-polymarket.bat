@echo off
cd /d "%~dp0"
title Connect Polymarket US
where py >nul 2>nul && (py -3 -m bot.account %* & goto end)
where python >nul 2>nul && (python -m bot.account %* & goto end)
echo Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/
:end
pause
