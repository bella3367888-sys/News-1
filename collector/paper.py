"""data/*.json (+ *.drafts.json) → 전남포스트 신문 사이트 데이터(paper/data/).

- 기사(articles): 1부 기사 초안(drafts) — 본문이 있는 정식 기사
- 단신(briefs): 2부 당일 신규 전체 — 제목·기관·원문 링크
- 브리핑(briefing): 가장 최근 날짜의 19개 기관 수집 현황

사용: python collector/paper.py
"""
import glob
import hashlib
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


WEST = "목포 무안 신안 영암 해남 진도 완도 강진 장흥 함평 영광 서해 정비창".split()
EAST = "여수 순천 광양 고흥 보성 구례 곡성".split()
MID = "나주 화순 담양 장성".split()


def region(org, title=""):
    if re.search(r"특별시|교육청|소방본부", org) and title:  # 광역기관 글은 제목 첫머리의 시군으로 권역을 정한다
        r = region(title[:6].replace("서해", ""))
        if r != "전남":
            return r
    for k in WEST:
        if k in org:
            return "서부권"
    for k in EAST:
        if k in org:
            return "동부권"
    for k in MID:
        if k in org:
            return "중부권"
    return "전남"


DESKS = ["사회", "경제", "정치", "문화", "교육"]
DESK_RX = [
    ("사회", r"기탁|후원|나눔|김장|봉사|성금|연탄"),
    ("교육", r"교육청|교육지원청|학교|교직원|학부모|학생"),
    ("정치", r"의회|의원|선거|선관위|시장 취임|군수 취임|공약|정당"),
    ("경제", r"지역화폐|예산|국비|투자|산업|산단|기업|일자리|고용|상품권|캐시백|부동산|농업|농가|수산|어업|김산업|관광객|철도|교통망|푸드|에너지|수출|유통|경제"),
    ("문화", r"축제|공연|연주회|전시|문화|예술|도서관|북콘서트|강연|영화|체육|관광|박물관|시인|작품|공모전"),
]


def desk(org, title, given=""):
    if given in DESKS:
        return given
    if "교육" in org:
        return "교육"
    if re.search(r"경찰|소방|해경|해양경찰|법원|지법|공소청|교도소", org) or re.search(r"소방|경찰|범죄", title):
        return "사회"
    for d, rx in DESK_RX:
        if re.search(rx, title):
            return d
    return "사회"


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
    """수집기 데이터(D.json)가 없어도 기사 파일(D.paper.json)만 있으면 그 날짜를 싣는다."""
    dates = set()
    for pat in ("????-??-??.json", "????-??-??.paper.json"):
        for p in glob.glob(os.path.join(ROOT, "data", pat)):
            dates.add(os.path.basename(p)[:10])
    days = []
    for date in sorted(dates, reverse=True):
        p = os.path.join(ROOT, "data", f"{date}.json")
        d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"orgs": []}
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
                # 링크가 바뀌지 않도록 순서가 아니라 원문 주소로 고정 ID를 만든다
                "id": f"{ymd}-" + hashlib.sha1((a.get("source_url") or a.get("title", "")).encode()).hexdigest()[:6],
                "date": date, "org": short_org(a.get("org", "")),
                "region": (rg := region(a.get("org", ""), a.get("title", ""))),
                # 기자명: 권역별(config.json bylines) → 기사에 직접 적은 byline → 기본값
                "byline": a.get("byline") or CONFIG.get("bylines", {}).get(rg) or CONFIG.get("byline", "전남포스트 기자"),
                "desk": desk(a.get("org", ""), a.get("title", ""), a.get("desk", "")),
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
        "paper": "전남포스트",
        "byline": CONFIG.get("byline", "전남포스트 기자"),
        "built_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "articles": articles, "briefing": briefing,
        "pending": len([b for b in briefs if not b["written"]]),
    }
    json.dump(out, open(os.path.join(OUT, "paper.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"paper: 기사 {len(articles)}건 · 기사화 대기 {out['pending']}건")


if __name__ == "__main__":
    main()
