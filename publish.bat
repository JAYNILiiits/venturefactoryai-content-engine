@echo off
rem One-time: publishes this folder to GitHub as JAYNILiiits/venturefactoryai-content-engine.
rem   publish.bat           private repo (default: it contains company brand material)
rem   publish.bat public    public repo (needed for the one-paste install commands to work)
cd /d "%~dp0"
set "PATH=%PATH%;C:\Program Files\GitHub CLI"
set VIS=--private
if /i "%1"=="public" set VIS=--public
where gh >nul 2>&1 || (echo Installing GitHub CLI... & winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements & echo. & echo Close this window and run publish.bat again. & pause & exit /b)
gh auth status >nul 2>&1 || gh auth login -w -h github.com -p https
python -m unittest tests.test_pipeline > test_out.txt 2>&1
if errorlevel 1 (
  echo Tests failed. Not publishing. Last lines of the report:
  powershell -NoProfile -Command "Get-Content test_out.txt -Tail 30"
  echo.
  echo Full report: test_out.txt   (send it to Claude)
  pause
  exit /b
)
del test_out.txt >nul 2>&1
if not exist .git git init -b main
git add -A
git commit -m "VentureFactory.AI Content Engine" 2>nul
gh repo create venturefactoryai-content-engine %VIS% --description "VentureFactory.AI Content Engine: raw idea to researched, on-brand video prompts and copy. Runs locally, no paid API." --source . --push || (echo Repo may already exist; pushing... & git push -u origin main)
gh repo edit venturefactoryai-content-engine --add-topic content-engine --add-topic ollama --add-topic video-prompts >nul 2>&1
for /f %%u in ('gh api user --jq .login') do set U=%%u
echo.
echo DONE: https://github.com/%U%/venturefactoryai-content-engine
echo Check that out\, state\ and inputs\*.txt are NOT listed in the repo.
pause
