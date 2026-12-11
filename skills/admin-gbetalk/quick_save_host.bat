@echo off
chcp 65001 >nul
rem Chrome 네이티브 메시징 입구: teacherlesson-from-neis 확장이 켜질 때 Chrome 이 창 없이 띄운다.
rem 표준 입출력은 Chrome 과의 통로라 여기서는 아무것도 출력하지 않는다(echo 금지).
rem 등록: python quick_save.py --register-native-host  /  빼기: --unregister-native-host
py -3.13 -c "import sys" >nul 2>nul && (pyw -3.13 "%~dp0quick_save.py" --native-host %* & exit /b)
pythonw "%~dp0quick_save.py" --native-host %*
