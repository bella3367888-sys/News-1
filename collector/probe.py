"""출입처 접속 시험: 홈페이지가 열리는지, '보도자료' 게시판을 찾을 수 있는지, 오늘 날짜 글이 보이는지 확인한다."""
import json
import re
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
KST = timezone(timedelta(hours=9))
today = datetime.now(KST)
DATE_PATTERNS = [today.strftime(f) for f in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d", "%y.%m.%d", "%y-%m-%d")]

session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})


def get(url):
    try:
        r = session.get(url, timeout=20, allow_redirects=True)
        r.encoding = r.apparent_encoding if r.encoding in (None, "ISO-8859-1") else r.encoding
        return {"status": r.status_code, "final": r.url, "bytes": len(r.content), "text": r.text}
    except Exception as e:  # noqa: BLE001
        return {"status": "ERR", "error": type(e).__name__ + ": " + str(e)[:120], "text": ""}


def find_board(html, base):
    soup = BeautifulSoup(html, "html.parser")
    cands = []
    for a in soup.find_all("a", href=True):
        t = " ".join(a.get_text(" ", strip=True).split())
        if "보도자료" in t or "보도 자료" in t:
            href = a["href"]
            if href.startswith("javascript") or href == "#":
                continue
            cands.append((t[:40], urllib.parse.urljoin(base, href)))
    return cands


results = []
for src in json.load(open(sys.argv[1], encoding="utf-8")):
    row = {"name": src["name"], "home": src["home"]}
    h = get(src["home"])
    row["home_status"] = h["status"]
    row["home_error"] = h.get("error")
    board = src.get("board")
    if not board and h["text"]:
        c = find_board(h["text"], h["final"])
        row["board_candidates"] = c[:5]
        board = c[0][1] if c else None
    row["board"] = board
    if board:
        b = get(board)
        row["board_status"] = b["status"]
        row["board_bytes"] = b.get("bytes")
        row["board_error"] = b.get("error")
        row["today_hits"] = sum(b["text"].count(p) for p in DATE_PATTERNS)
        # JS로만 그리는 게시판이면 본문에 글 목록이 거의 없다
        row["looks_js_only"] = b["text"].count("<a ") < 30 if b["text"] else None
    results.append(row)

json.dump(results, open("probe_result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"기준일 {today:%Y-%m-%d %H:%M} KST")
for r in results:
    print(f"- {r['name']}: 홈 {r['home_status']} | 게시판 {r.get('board_status', '-')} | 오늘 날짜 {r.get('today_hits', '-')}건 | {r.get('board') or '게시판 못 찾음'} {r.get('home_error') or ''}")
