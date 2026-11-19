@echo off
rem Re:Zero Lost in Memories - opens the game (home menu, story select, in-game menu). Double-click to play.
rem Starts the viewer (viewer\, Vite dev server on port 5180) and opens it in Chrome when it is installed, else in the
rem default browser (the voices sound worse in Firefox: docs/notes/launcher.md, voice quality in play).
rem A viewer already running on 5180 is reused. Close this window to stop the viewer.
setlocal
cd /d "%~dp0"
title Re:Zero Lost in Memories
set "URL=http://localhost:5180/"
set "CHROME="
for %%P in ("%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" "%LocalAppData%\Google\Chrome\Application\chrome.exe") do (
  if not defined CHROME if exist "%%~P" set "CHROME=%%~P"
)

rem already running (another window, or a Claude session's preview): just open the page
"%SystemRoot%\System32\curl.exe" -s -f -o nul --max-time 2 "%URL%data/index.json" && (
  if defined CHROME ( start "" "%CHROME%" "%URL%" ) else ( start "" "%URL%" )
  exit /b 0
)
rem Vite's --open uses the browser named in BROWSER
if defined CHROME set "BROWSER=%CHROME%"

where npm >nul 2>nul || (
  echo Node.js was not found. Install it from https://nodejs.org/ and run this again.
  pause
  exit /b 1
)
if not exist "viewer\public\data\index.json" (
  echo The viewer's data is missing: run viewer\tools\build_data.py first.
  pause
  exit /b 1
)
if not exist "viewer\node_modules\vite" (
  echo First run: installing the viewer's packages...
  call npm install --prefix viewer || ( pause & exit /b 1 )
)

echo Starting Re:Zero Lost in Memories at %URL%
echo The game opens in your browser when it is ready. Close this window to stop it.
echo.
call npm run dev --prefix viewer -- --open --strictPort
if errorlevel 1 (
  echo.
  echo The viewer stopped. If port 5180 is taken by another program, close it and run this again.
  pause
)
