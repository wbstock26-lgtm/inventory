@echo off
chcp 65001 >nul
title AI 차트 분석
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [1/2] 처음 실행이라 준비하는 중이에요...
  python -m venv .venv
  if errorlevel 1 (
    echo.
    echo 파이썬을 찾을 수 없어요. https://www.python.org 에서 설치할 때
    echo "Add python.exe to PATH" 를 체크한 뒤 다시 실행해 주세요.
    pause
    exit /b 1
  )
  echo [2/2] 필요한 프로그램을 설치하는 중이에요... 1~2분 걸려요
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
  if errorlevel 1 (
    echo 설치에 실패했어요. 인터넷 연결을 확인하고 다시 실행해 주세요.
    rmdir /s /q .venv
    pause
    exit /b 1
  )
)

echo.
echo  브라우저가 자동으로 열려요. 이 검은 창을 닫으면 웹 화면도 꺼져요.
".venv\Scripts\python.exe" web_app.py
pause
