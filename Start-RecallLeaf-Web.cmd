@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title 续页 RecallLeaf 0.6.1 · 轻量网页模式
call "%~dp0Start-RecallLeaf.cmd" --web %*
exit /b %errorlevel%
