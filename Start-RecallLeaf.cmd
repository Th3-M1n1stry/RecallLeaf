@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title RecallLeaf
cd /d "%~dp0"
if errorlevel 1 goto bad_folder

rem Portable package: no system Python, pip, admin, or network needed.
if exist "%~dp0runtime\python.exe" goto portable
if exist "%~dp0PORTABLE-WINDOWS-X64.txt" goto bad_runtime

rem Source package: use a locally available Python.
where py.exe >nul 2>&1
if errorlevel 1 goto try_python
py -0p 2>nul | findstr /R /C:"3\.1[1-9]" >nul
if errorlevel 1 goto try_python
py -3 -I -S -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto try_python
set "RUN_KIND=py"
goto start

:try_python
rem Skip Windows Store's Python alias instead of launching an installer.
for /f "delims=" %%P in ('where python.exe 2^>nul') do (
    echo("%%P"| findstr /I /L /C:"\WindowsApps\" >nul
    if errorlevel 1 (
        "%%P" -I -S -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
        if not errorlevel 1 (
            set "PY_EXE=%%P"
            set "RUN_KIND=python"
            goto start
        )
    )
)
goto no_python

:portable
set "PY_EXE=%~dp0runtime\python.exe"
"%PY_EXE%" -I -S -B -c "import sys,sqlite3; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto bad_runtime
set "RUN_KIND=python"

:start
echo.
if "%~1"=="--restore-wizard" goto restore_banner
if exist "%~dp0windows_help\welcome.txt" type "%~dp0windows_help\welcome.txt"
goto banner_done
:restore_banner
if exist "%~dp0windows_help\restore.txt" type "%~dp0windows_help\restore.txt"
:banner_done
echo.
if "%RUN_KIND%"=="py" goto run_py
"%PY_EXE%" -I -S -B "%~dp0Run-RecallLeaf.py" %*
goto finished

:run_py
py -3 -I -S -B "%~dp0Run-RecallLeaf.py" %*

:finished
set "EXIT_CODE=%errorlevel%"
if "%EXIT_CODE%"=="0" exit /b 0
echo.
echo RecallLeaf error %EXIT_CODE%.
if exist "%~dp0windows_help\startup.txt" type "%~dp0windows_help\startup.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b %EXIT_CODE%

:bad_runtime
echo.
echo RecallLeaf runtime missing or damaged.
if exist "%~dp0windows_help\runtime.txt" type "%~dp0windows_help\runtime.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 2

:no_python
echo.
echo RecallLeaf source edition needs Python 3.11 or newer.
if exist "%~dp0windows_help\python.txt" type "%~dp0windows_help\python.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 3

:bad_folder
echo RecallLeaf cannot enter the program directory. Extract the complete ZIP to a writable directory.
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 4
