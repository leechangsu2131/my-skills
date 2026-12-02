@echo off
chcp 65001 >nul
cd /d "%~dp0scripts"
title 학기말 성적처리 - 근거 모으기와 점검
rem Supabase 는 읽기만 한다. 나이스에는 아무것도 넣지 않는다.
set "PY=python"
py -3.13 -c "import sys" >nul 2>nul && set "PY=py -3.13"
echo [1/3] 근거 모으기(관찰 기록, 단원평가, 수업 비서 진도, 1학기 글)
%PY% collect.py %*
if errorlevel 9009 echo.& echo Python 을 찾지 못했어요. https://www.python.org/downloads/ 에서 설치하고 "Add to PATH" 를 체크하세요.& pause & exit /b
echo.
echo [2/3] 평가 계획이 있으면 성취수준 초안 다시 만들기(교사가 고친 칸은 그대로)
%PY% plan.py draft 2>nul
echo.
echo [3/3] 점검
%PY% check.py
echo.
echo 결과 폴더: 내 문서\my-skills-data\classmanage-semester-grading\
pause
