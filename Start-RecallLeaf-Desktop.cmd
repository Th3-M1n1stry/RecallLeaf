@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title 续页 RecallLeaf 0.4.0 · 桌面客户端
cd /d "%~dp0"
if errorlevel 1 goto bad_folder

rem Portable package: no system Python, pip, admin, or network needed.
if exist "%~dp0runtime\pythonw.exe" (
    set "PY_GUI=%~dp0runtime\pythonw.exe"
    set "PY_CLI=%~dp0runtime\python.exe"
    goto portable_check
)
if exist "%~dp0runtime\python.exe" (
    set "PY_GUI=%~dp0runtime\python.exe"
    set "PY_CLI=%~dp0runtime\python.exe"
    goto portable_check
)
if exist "%~dp0PORTABLE-WINDOWS-X64.txt" goto bad_runtime

rem Source package: prefer pythonw.exe (no permanent black console window)
where pyw.exe >nul 2>&1
if not errorlevel 1 (
    py -3 -I -S -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 (
        start "" pyw -3 -I -S -B "%~dp0Run-RecallLeaf.py" --desktop %*
        exit /b 0
    )
)

for /f "delims=" %%P in ('where pythonw.exe 2^>nul') do (
    echo("%%P"| findstr /I /L /C:"\WindowsApps\" >nul
    if errorlevel 1 (
        "%%P" -I -S -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
        if not errorlevel 1 (
            start "" "%%P" -I -S -B "%~dp0Run-RecallLeaf.py" --desktop %*
            exit /b 0
        )
    )
)

where py.exe >nul 2>&1
if not errorlevel 1 (
    py -3 -I -S -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 (
        py -3 -I -S -B "%~dp0Run-RecallLeaf.py" --desktop %*
        goto finished
    )
)

for /f "delims=" %%P in ('where python.exe 2^>nul') do (
    echo("%%P"| findstr /I /L /C:"\WindowsApps\" >nul
    if errorlevel 1 (
        "%%P" -I -S -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
        if not errorlevel 1 (
            "%%P" -I -S -B "%~dp0Run-RecallLeaf.py" --desktop %*
            goto finished
        )
    )
)
goto no_python

:portable_check
"%PY_CLI%" -I -S -B -c "import sys,sqlite3; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto bad_runtime
if /I "%PY_GUI:~-11%"=="pythonw.exe" (
    start "" "%PY_GUI%" -I -S -B "%~dp0Run-RecallLeaf.py" --desktop %*
    exit /b 0
)
"%PY_CLI%" -I -S -B "%~dp0Run-RecallLeaf.py" --desktop %*

:finished
set "EXIT_CODE=%errorlevel%"
if "%EXIT_CODE%"=="0" exit /b 0
echo.
echo RecallLeaf Desktop error %EXIT_CODE%.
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
echo Python 3.11+ was not found.
if exist "%~dp0windows_help\python.txt" type "%~dp0windows_help\python.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 1

:bad_folder
echo.
echo Unable to switch to RecallLeaf program folder. Extract the ZIP first.
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 3
