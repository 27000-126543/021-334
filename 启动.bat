@echo off
chcp 65001 >nul
echo 正在启动竣工资料组卷助手...
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo 启动失败，请确保已安装依赖：pip install -r requirements.txt
    pause
)
