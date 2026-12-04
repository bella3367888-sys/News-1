"""data/*.json (+ *.drafts.json) → 전남서부타임즈 신문 사이트 데이터(paper/data/).

- 기사(articles): 1부 기사 초안(drafts) — 본문이 있는 정식 기사
- 단신(briefs): 2부 당일 신규 전체 — 제목·기관·원문 링크
- 브리핑(briefing): 가장 최근 날짜의 19개 기관 수집 현황

사용: python collector/paper.py
"""
import glob
import json
import os
import re
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
OUT = os.path.join(ROOT, "paper", "data")
KEEP_DAYS = 30  # 단신은 최근 30일만 싣는다

# 기관 → 지면(섹션). 위에서부터 먼저 맞는 것.
SECTIONS = [
    ("목포시", "목포"), ("무안군", "무안"), ("신안군", "신안"),
    ("소방", "사건·안전"), ("경찰", "사건·안전"), ("해경", "사건·안전"), ("해양경찰", "사건·안전"), ("정비창", "사건·안전"),
    ("교육", "교육"),
    ("법원", "법원·검찰"), ("목포지원", "법원·검찰"), ("공소청", "법원·검찰"), ("교도소", "법원·검찰"),
    ("고용노동", "경제"), ("해양수산", "경제"), ("선관위", "정치"),
    ("특별시", "전남광주"),
]
# 기관명이 아니라 제목으로 먼저 가르는 경우(통합시 게시판에 소방 글이 섞여 옴)
TITLE_HINTS = [("소방", "사건·안전"), ("자치경찰", "사건·안전")]


def section(org, title=""):
    for k, s in TITLE_HINTS:
        if k in title and "특별시" in org:
            return s
    for k, s in SECTIONS:
        if k in org:
            return s
    return "종합"


def short_org(org):
    return re.sub(r"\(.*?\)", "", org).strip()


def load_days():
    days = []
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "????-??-??.json")), reverse=True):
        date = os.path.basename(p)[:10]
        d = json.load(open(p, encoding="utf-8"))
        dp = os.path.join(ROOT, "data", f"{date}.drafts.json")
        drafts = json.load(open(dp, encoding="utf-8")) if os.path.exists(dp) else None
        days.append((date, d, drafts))
    return days


def main():
    days = load_days()
    keep = {x[0] for x in days[:KEEP_DAYS]}
    articles, briefs = [], []
    for date, d, drafts in days:
        ymd = date.replace("-", "")
        draft_urls = set()
        for i, a in enumerate((drafts or {}).get("articles") or [], 1):
            draft_urls.add(a.get("source_url"))
            articles.append({
                "id": f"{ymd}-{i:02d}", "date": date, "org": short_org(a.get("org", "")),
                "section": section(a.get("org", ""), a.get("title", "")),
                "title": a.get("title", ""), "subtitles": a.get("subtitles", []), "lead": a.get("lead", ""),
                "paragraphs": a.get("paragraphs", []), "quote": a.get("quote", ""),
                "source_title": a.get("source_title", ""), "source_url": a.get("source_url", ""),
            })
        if date not in keep:
            continue
        n = 0
        for o in d["orgs"]:
            for it in o["items"]:
                n += 1
                briefs.append({
                    "id": f"{ymd}-b{n:03d}", "date": date, "org": short_org(o["name"]),
                    "section": section(o["name"], it["title"]), "title": it["title"].strip(),
                    "dept": it.get("dept", ""), "url": it["url"], "drafted": it["url"] in draft_urls,
                })

    # 같은 날 안에서는 기부·나눔·동정성 글을 뒤로 보낸다(지면 우선순위)
    soft = re.compile(r"김장|나눔|기탁|후원|전달|성금|봉사|시상식|북콘서트|연주회")
    briefs.sort(key=lambda b: (b["date"], 0 if soft.search(b["title"]) else 1), reverse=True)

    briefing = None
    if days:
        date, d, _ = days[0]
        orgs = d["orgs"]
        briefing = {
            "date": date, "generated_at": d.get("generated_at", ""),
            "total_orgs": len(orgs),
            "new": [{"name": short_org(o["name"]), "n": len(o["items"])}
                    for o in sorted(orgs, key=lambda o: -len(o["items"])) if o["items"]],
            "none": [short_org(o["name"]) for o in orgs if not o["items"] and o["status"] == "없음"],
            "failed": [short_org(o["name"]) for o in orgs if o["status"] == "접속 실패"],
        }

    os.makedirs(OUT, exist_ok=True)
    out = {
        "paper": "전남서부타임즈",
        "built_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "articles": articles, "briefs": briefs, "briefing": briefing,
    }
    json.dump(out, open(os.path.join(OUT, "paper.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"paper: 기사 {len(articles)}건 · 단신 {len(briefs)}건")


if __name__ == "__main__":
    main()
