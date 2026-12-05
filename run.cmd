@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 goto no_python

python start.py %*
if errorlevel 1 pause
if "%~1"=="" pause
exit /b 0

:no_python
echo 未找到 Python。请先安装 Python 3.10 或更高版本，并勾选 Add to PATH。
pause
exit /b 1
