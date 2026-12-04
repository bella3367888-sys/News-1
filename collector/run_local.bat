@echo off
REM 화순·장성·강진처럼 해외/클라우드 IP를 막는 군청만 형 PC(국내 IP)에서 수집해 깃허브에 올린다.
REM 필요: Git, Python 설치. 이 파일을 News-1 폴더 안에서 실행(작업 스케줄러로 매일 14:40 실행 권장).
cd /d %~dp0..
git pull -q
python -m pip install -q requests beautifulsoup4 olefile pdfminer.six trafilatura pillow
set ONLY_DOMESTIC=1
python collector\collect.py
git add data
git commit -qm "국내 PC 수집(화순·장성·강진)"
git push -q
