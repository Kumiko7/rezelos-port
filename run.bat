@echo off
rem Re:Zero Lost in Memories - opens the game (home menu, story select, in-game menu). Double-click to play.
rem Delegates to viewer\play.bat (standalone portable server; no Node.js or Python required).
call "%~dp0viewer\play.bat" %*
