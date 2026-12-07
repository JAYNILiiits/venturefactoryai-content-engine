@echo off
rem VentureFactory.AI Content Engine: run.bat "your raw idea"     (first time: run.bat --setup)
cd /d "%~dp0"
python content_engine.py %*
