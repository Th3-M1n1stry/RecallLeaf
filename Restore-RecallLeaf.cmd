@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Start-RecallLeaf.cmd" --restore-wizard %*
set "EXIT_CODE=%errorlevel%"
if "%EXIT_CODE%"=="0" if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b %EXIT_CODE%
