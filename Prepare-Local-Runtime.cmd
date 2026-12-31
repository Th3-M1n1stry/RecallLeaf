@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title RecallLeaf - Prepare local Python
cd /d "%~dp0"
if errorlevel 1 exit /b 4
if not exist "%~dp0python-3.14.11-embed-amd64.zip" goto missing
if exist "%~dp0runtime" goto exists
if exist "%~dp0runtime-preparing" goto exists
set "RECALLLEAF_SETUP_ROOT=%~dp0"
powershell.exe -NoLogo -NoProfile -Command "$ErrorActionPreference='Stop'; Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Utility') -ErrorAction Stop; Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security') -ErrorAction Stop; Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Archive') -ErrorAction Stop; $root=(Resolve-Path -LiteralPath $env:RECALLLEAF_SETUP_ROOT).Path; $archive=Join-Path $root 'python-3.14.11-embed-amd64.zip'; $target=Join-Path $root 'runtime'; $stage=Join-Path $root 'runtime-preparing'; $hash=(Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant(); if($hash -ne '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'){throw 'Official archive SHA-256 does not match. Get the exact ZIP from python.org; extraction has not started.'}; if((Test-Path -LiteralPath $stage) -or (Test-Path -LiteralPath $target)){throw 'Runtime destination already exists; no files replaced.'}; Expand-Archive -LiteralPath $archive -DestinationPath $stage; $exe=Join-Path $stage 'python.exe'; $sig=Get-AuthenticodeSignature -LiteralPath $exe; if($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notlike '*Python Software Foundation*'){throw 'Python Software Foundation signature could not be verified. No runtime installed.'}; $pth=Join-Path $stage 'python314._pth'; if(-not (Test-Path -LiteralPath $pth -PathType Leaf)){throw 'Expected official embedded runtime layout missing.'}; $text=[IO.File]::ReadAllText($pth); if(($text -split [Environment]::NewLine) -notcontains '..'){[IO.File]::AppendAllText($pth,([Environment]::NewLine+'..'+[Environment]::NewLine),[Text.UTF8Encoding]::new($false))}; $stageResolved=(Resolve-Path -LiteralPath $stage).Path; $expectedStage=[IO.Path]::GetFullPath((Join-Path $root 'runtime-preparing')); $expectedTarget=[IO.Path]::GetFullPath((Join-Path $root 'runtime')); if($stageResolved -ne $expectedStage -or $target -ne $expectedTarget -or (Test-Path -LiteralPath $target)){throw 'Runtime destination changed; no files replaced.'}; Move-Item -LiteralPath $stageResolved -Destination $expectedTarget; [IO.File]::WriteAllText((Join-Path $root 'PORTABLE-WINDOWS-X64.txt'),'Locally obtained official CPython 3.14.11, verified SHA-256. Runtime not distributed by RecallLeaf.'); Write-Host 'Official ZIP hash OK; PSF signature Valid; local runtime ready.'"
if errorlevel 1 goto failed
echo.
if exist "%~dp0windows_help\setup-done.txt" type "%~dp0windows_help\setup-done.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 0

:missing
if exist "%~dp0windows_help\setup-missing.txt" type "%~dp0windows_help\setup-missing.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 2

:exists
if exist "%~dp0windows_help\setup-existing.txt" type "%~dp0windows_help\setup-existing.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 3

:failed
echo.
if exist "%~dp0windows_help\setup-failed.txt" type "%~dp0windows_help\setup-failed.txt"
if not "%RECALLLEAF_NO_PAUSE%"=="1" pause
exit /b 1
