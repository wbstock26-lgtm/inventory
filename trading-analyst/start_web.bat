@echo off
chcp 65001 >nul
title AI Chart Analysis
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto run

set "PY=python"
python --version >nul 2>&1
if not errorlevel 1 goto mkvenv
set "PY=py -3"
py -3 --version >nul 2>&1
if not errorlevel 1 goto mkvenv
echo.
echo [오류] 파이썬을 찾을 수 없어요.
echo https://www.python.org 에서 설치할 때 "Add python.exe to PATH" 를 체크하세요.
goto fail

:mkvenv
echo [1/2] 처음 실행이라 준비하는 중이에요...
%PY% -m venv .venv
if errorlevel 1 goto venvfail
echo [2/2] 필요한 프로그램을 설치하는 중이에요... 1~2분 걸려요
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto pipfail

:run
echo.
echo  브라우저가 자동으로 열려요. 이 창을 닫으면 웹 화면도 꺼져요.
echo.
".venv\Scripts\python.exe" web_app.py
if not errorlevel 1 goto end
echo.
echo [종료됨] 위에 오류가 보이면 그 내용을 복사해서 보내주세요.
goto fail

:venvfail
echo [오류] 가상환경을 만들지 못했어요.
goto fail

:pipfail
echo [오류] 설치에 실패했어요. 인터넷 연결을 확인하고 다시 실행해 주세요.
rmdir /s /q .venv

:fail
pause
:end
