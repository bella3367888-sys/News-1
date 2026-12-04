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
KEEP_DAYS = 30
_cfg = os.path.join(ROOT, "paper", "config.json")
CONFIG = json.load(open(_cfg, encoding="utf-8")) if os.path.exists(_cfg) else {}  # 단신은 최근 30일만 싣는다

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
TITLE_HINTS = [("소방", "사건·안전"), ("자치경찰", "사건·안전"), ("범죄피해", "사건·안전")]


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
        if date not in keep:
            continue
        ymd = date.replace("-", "")
        pp = os.path.join(ROOT, "data", f"{date}.paper.json")
        written = json.load(open(pp, encoding="utf-8")).get("articles", []) if os.path.exists(pp) else []
        draft_list = (drafts or {}).get("articles") or []
        ip = os.path.join(ROOT, "data", f"{date}.images.json")
        imgs = json.load(open(ip, encoding="utf-8")) if os.path.exists(ip) else {}
        useful = {a.get("source_url") for a in draft_list}
        # 게재 순서: 전체 기사(paper.json) 순서를 따르고, 거기 없는 1부 초안은 5번째 자리에 끼운다
        urls = {a.get("source_url") for a in written}
        extra = [a for a in draft_list if a.get("source_url") not in urls]
        ordered = written[:4] + extra + written[4:]
        for i, a in enumerate(ordered, 1):
            articles.append({
                "id": f"{ymd}-{i:02d}", "date": date, "org": short_org(a.get("org", "")),
                "section": section(a.get("org", ""), a.get("title", "")),
                "title": a.get("title", ""), "subtitles": [x for x in a.get("subtitles", []) if x],
                "lead": a.get("lead", ""), "paragraphs": a.get("paragraphs", []), "quote": a.get("quote", ""),
                "useful": a.get("source_url") in useful,
                "images": [r for r in imgs.get(a.get("source_url"), []) if os.path.exists(os.path.join(ROOT, "paper", r))],
                "source_title": a.get("source_title", ""), "source_url": a.get("source_url", ""),
            })
        n = 0
        for o in d["orgs"]:
            for it in o["items"]:
                n += 1
                briefs.append({
                    "id": f"{ymd}-b{n:03d}", "date": date, "org": short_org(o["name"]),
                    "section": section(o["name"], it["title"]), "title": it["title"].strip(),
                    "url": it["url"], "written": it["url"] in urls or it["url"] in useful,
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
        "byline": CONFIG.get("byline", "전남서부타임즈"),
        "built_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "articles": articles, "briefing": briefing,
        "pending": len([b for b in briefs if not b["written"]]),
    }
    json.dump(out, open(os.path.join(OUT, "paper.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"paper: 기사 {len(articles)}건 · 기사화 대기 {out['pending']}건")


if __name__ == "__main__":
    main()
