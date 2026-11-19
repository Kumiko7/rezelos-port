@echo off
rem The long batch: downloading and reading the recordings, two lanes in parallel (analysis\scripts\batch.sh).
rem   batch.bat          start the lanes that are not running, then show where each one is
rem   batch.bat status   show where each lane is
rem   batch.bat stop     stop both lanes (cut-off work is redone on the next start)
rem Safe to run any time: finished items are skipped. The lanes run hidden and outlive this window.
setlocal
cd /d "%~dp0"
set "GITBASH=%ProgramFiles%\Git\bin\bash.exe"
if not exist "%GITBASH%" (
  echo Git Bash was not found at %GITBASH%.
  exit /b 1
)
"%GITBASH%" analysis/scripts/batch.sh %*
