"""원본 HTML 덤프: 대상 페이지와, 그 안의 보도/공지/새소식 링크(1단계)를 저장한다."""
import json, os, re, sys, urllib.parse
import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
s = requests.Session(); s.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
os.makedirs("dump", exist_ok=True)
KW = re.compile(r"보도|공지|새소식|알림|소식|브리핑|판결|해명")
index = []

def fetch(slug, url):
    try:
        r = s.get(url, timeout=40, allow_redirects=True, verify=False)
        if r.encoding in (None, "ISO-8859-1"): r.encoding = r.apparent_encoding
        open(f"dump/{slug}.html", "w", encoding="utf-8").write(r.text)
        index.append({"slug": slug, "url": url, "final": r.url, "status": r.status_code, "bytes": len(r.content)})
        return r
    except Exception as e:
        index.append({"slug": slug, "url": url, "error": f"{type(e).__name__}: {str(e)[:150]}"})

requests.packages.urllib3.disable_warnings()
for slug, url in json.load(open(sys.argv[1], encoding="utf-8")):
    r = fetch(slug, url)
    if r is None: continue
    soup = BeautifulSoup(r.text, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        t = " ".join(a.get_text(" ", strip=True).split())
        h = a["href"]
        if KW.search(t) and len(t) < 25 and not h.startswith(("javascript", "#", "mailto")):
            u = urllib.parse.urljoin(r.url, h)
            if u not in [l[1] for l in links]: links.append((t, u))
    index[-1]["links"] = links[:30]
    for i, (t, u) in enumerate(links[:0]):
        fetch(f"{slug}__{i}", u)
json.dump(index, open("dump/index.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for x in index: print(x.get("status", x.get("error")), x["slug"], x.get("final", x["url"]))
