#!/usr/bin/env bash
# paper/ 폴더를 gh-pages 브랜치 루트로 올린다 → https://<계정>.github.io/News-1/
set -e
tmp=$(mktemp -d)
cp -r paper/. "$tmp/"
# 출입처 보도자료 데스크(site/)는 같은 사이트의 /desk/ 하위 경로로 함께 올린다
if [ -d site ]; then mkdir -p "$tmp/desk"; cp -r site/. "$tmp/desk/"; fi
touch "$tmp/.nojekyll"
cd "$tmp"
git init -q -b gh-pages
git config user.name "github-actions"
git config user.email "actions@github.com"
git add -A
git commit -qm "전남서부타임즈 배포 $(TZ=Asia/Seoul date '+%F %H:%M')"
git push -qf "https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" gh-pages
echo "배포 완료"
