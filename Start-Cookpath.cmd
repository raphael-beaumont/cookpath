@echo off
setlocal
cd /d "%~dp0"
echo Cookpath 2 - Guided cooking
echo 1. Full local AI - MiniLM and Qwen, about 582 MB in model downloads
echo 2. Hybrid search only - MiniLM, about 91 MB
echo 3. Basic guide - keyword search and rules, no model
choice /c 123 /m "Choose mode"
set "mode=--ai"
if errorlevel 2 set "mode=--search"
if errorlevel 3 set "mode="
where py >nul 2>nul
if errorlevel 1 (
 python launch.py %mode%
) else (
 py -3 launch.py %mode%
)
pause
