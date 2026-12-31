@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title 续页 RecallLeaf · 创建桌面快捷方式
cd /d "%~dp0"
if errorlevel 1 exit /b 3

set "PY_EXE="
set "PY_USE_LAUNCHER="
if exist "%~dp0runtime\python.exe" (
    set "PY_EXE=%~dp0runtime\python.exe"
) else (
    where py.exe >nul 2>&1
    if not errorlevel 1 set "PY_USE_LAUNCHER=1"
)
if not defined PY_EXE if not defined PY_USE_LAUNCHER (
    for /f "delims=" %%P in ('where python.exe 2^>nul') do (
        echo("%%P"| findstr /I /L /C:"\WindowsApps\" >nul
        if errorlevel 1 if not defined PY_EXE set "PY_EXE=%%P"
    )
)

set "ICON_DIR=%LOCALAPPDATA%\RecallLeaf"
if defined RECALLLEAF_SHORTCUT_ICON_DIR set "ICON_DIR=%RECALLLEAF_SHORTCUT_ICON_DIR%"
if not exist "%ICON_DIR%" mkdir "%ICON_DIR%"
if defined PY_EXE "%PY_EXE%" -I -S -B "%~dp0Run-RecallLeaf.py" --create-icon "%ICON_DIR%" >nul 2>&1
if defined PY_USE_LAUNCHER py -3 -I -S -B "%~dp0Run-RecallLeaf.py" --create-icon "%ICON_DIR%" >nul 2>&1

set "RL_ROOT=%~dp0"
set "RL_ICO=%ICON_DIR%\recallleaf.ico"
powershell.exe -NoLogo -NoProfile -Command "$ws=New-Object -ComObject WScript.Shell; $desk=if($env:RECALLLEAF_SHORTCUT_DIR){$env:RECALLLEAF_SHORTCUT_DIR}else{[Environment]::GetFolderPath('Desktop')}; $lnk=$ws.CreateShortcut((Join-Path $desk '续页 RecallLeaf.lnk')); $lnk.TargetPath=(Join-Path $env:RL_ROOT 'Start-RecallLeaf-Desktop.cmd'); $lnk.WorkingDirectory=$env:RL_ROOT; $lnk.Description='续页 RecallLeaf 本地个人记忆桌面客户端'; if(Test-Path -LiteralPath $env:RL_ICO){$lnk.IconLocation=$env:RL_ICO}; $lnk.Save(); Write-Host '已在桌面创建快捷方式：续页 RecallLeaf.lnk（无需管理员权限，不改注册表）'"
if errorlevel 1 (
    echo 未能创建桌面快捷方式，可直接双击 Start-RecallLeaf-Desktop.cmd 启动。
    if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
    exit /b 1
)
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 0
