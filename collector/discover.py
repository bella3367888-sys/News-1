"""새 출입처(시군청) 보도자료 게시판 주소를 자동으로 찾는다. 깃허브 Actions 에서 돈다.

홈페이지 → '보도자료' 글자가 든 링크(없으면 '소식·알림·뉴스' 메뉴를 한 번 더 따라감) →
후보마다 collect.rows_generic 으로 글 목록을 읽어 최근 글이 가장 많이 보이는 주소를 고른다.
결과: discover_result.json
"""
import json
import os
import re
import sys
import urllib.parse
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402

KEY = re.compile(r"보도\s*자료|보도·해명|보도/해명")
MENU = re.compile(r"소식|알림|뉴스|홍보|열린|정보공개|참여")


def links(html, base, rx):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        t = " ".join(a.get_text(" ", strip=True).split()) or a.get("title", "")
        h = a["href"]
        if h.startswith(("javascript", "#", "mailto")):
            continue
        if rx.search(t):
            u = urllib.parse.urljoin(base, h)
            if urllib.parse.urlparse(u).netloc.split(".")[-3:] == urllib.parse.urlparse(base).netloc.split(".")[-3:] or "go.kr" in u:
                out.append((t[:30], u))
    seen, uniq = set(), []
    for t, u in out:
        if u not in seen:
            seen.add(u)
            uniq.append((t, u))
    return uniq


def score(url):
    try:
        r = collect.get(url)
        rows = collect.rows_generic(r.text, r.url, {})
    except Exception as e:  # noqa: BLE001
        return {"url": url, "error": f"{type(e).__name__}: {str(e)[:100]}", "score": -1}
    cut = (collect.T - timedelta(days=10)).strftime("%Y-%m-%d")
    recent = [x for x in rows if x["date"] >= cut and len(x["title"]) >= 8]
    return {"url": url, "final": r.url, "rows": len(rows), "recent": len(recent),
            "latest": max((x["date"] for x in rows), default=None),
            "sample": [f"{x['date']} {x['title'][:40]} | {x['dept']}" for x in recent[:4]],
            "score": len(recent)}


def main():
    targets = json.load(open(sys.argv[1], encoding="utf-8"))
    out = []
    for t in targets:
        row = {"org": t["org"], "home": t.get("home"), "candidates": []}
        cands = [("지정", u) for u in t.get("boards", [])]
        try:
            if not t.get("home"):
                raise StopIteration
            h = collect.get(t["home"])
            cands += links(h.text, h.url, KEY)
            if len(cands) < 2:
                for _, mu in links(h.text, h.url, MENU)[:8]:
                    try:
                        m = collect.get(mu)
                        cands += links(m.text, m.url, KEY)
                    except Exception:  # noqa: BLE001
                        pass
            row["home_status"] = h.status_code
        except StopIteration:
            pass
        except Exception as e:  # noqa: BLE001
            row["home_error"] = f"{type(e).__name__}: {str(e)[:100]}"
        seen = set()
        for txt, u in cands:
            if u in seen or len(seen) >= 8:
                continue
            seen.add(u)
            s = score(u)
            s["text"] = txt
            row["candidates"].append(s)
        row["candidates"].sort(key=lambda s: -s["score"])
        row["best"] = row["candidates"][0] if row["candidates"] and row["candidates"][0]["score"] > 0 else None
        out.append(row)
        b = row["best"]
        print(f"{t['org']}: {'못 찾음' if not b else b['url']} (최근 {b['recent'] if b else 0}건, 최신 {b['latest'] if b else '-'})")
    json.dump(out, open("discover_result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
