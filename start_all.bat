@echo off
chcp 65001 >nul
title Life Agent

echo ============================================
echo    Life Agent 启动中...
echo ============================================
echo.

echo [1/3] 启动 Life Agent 服务器...
start "LifeAgent" cmd /k "cd /d D:\AI项目\life-agent\版本4，网页多agent版本 && python server.py"
echo   -> 服务器窗口已打开

ping -n 4 127.0.0.1 >nul

echo [2/3] 启动 QQ 桥接器...
start "QQ-Bridge" cmd /k "cd /d D:\AI项目\life-agent\版本4，网页多agent版本 && python qq_bridge.py"
echo   -> 桥接器窗口已打开

echo [3/3] 启动 NapCat QQ (Bot: 3856148624)...
start "NapCat" cmd /k "cd /d D:\AI项目\life-agent\NapCat\NapCat.44498.Shell && napcat.bat 3856148624"
echo   -> NapCat 窗口已打开

ping -n 4 127.0.0.1 >nul

start http://127.0.0.1:7860

echo.
echo ============================================
echo    全部启动。
echo    网页: http://127.0.0.1:7860
echo    QQ:  用 2369667868 发消息给 3856148624
echo ============================================
pause
