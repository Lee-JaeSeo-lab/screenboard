@echo off
rem 미니 PC에서 직접 수집할 때 쓰는 파일(예비 방식). 작업 스케줄러가 15분마다 실행한다.
cd /d %~dp0
python collector.py >> collector.log 2>&1
