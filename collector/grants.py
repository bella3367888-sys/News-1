#!/usr/bin/env python3
"""지원사업 수집 결과 → 남도 브리핑 데이터

  reports/grants/latest.json   (기업마당·전남TP·광주TP 수집 결과, 사람이나 클로드가 올림)
        ↓  python collector/grants.py
  paper/data/grants.json       (남도 브리핑 #/p/newsletter 지원사업 코너가 fetch)

latest.json 이 없으면 아무것도 하지 않고 0으로 끝난다(이미 배포된 grants.json 유지).
마감이 지난 공고는 여기서 걸러 낸다. 마감 D-day는 페이지가 그날 날짜로 계산한다.
"""
import datetime
import json
import os
import sys

SRC = "reports/grants/latest.json"
OUT = "paper/data/grants.json"
KST = datetime.timezone(datetime.timedelta(hours=9))


def today():
    return datetime.datetime.now(KST).date()


def clean(it):
    """수집 항목 하나에서 화면에 쓸 값만 추린다."""
    title = str(it.get("title") or "").strip()
    if not title:
        return None
    due = str(it.get("due") or "").strip()
    if due:
        try:
            if datetime.date.fromisoformat(due) < today():
                return None          # 마감 지난 공고는 싣지 않는다
        except ValueError:
            due = ""
    return {
        "title": title,
        "org": str(it.get("org") or "").strip(),
        "source": str(it.get("source") or "bizinfo").strip(),
        "region": str(it.get("region") or "").strip(),
        "area": str(it.get("area") or it.get("region") or "").strip(),
        "sector": str(it.get("sector") or "").strip(),
        "start": str(it.get("start") or "").strip(),
        "due": due,
        "dueText": str(it.get("dueText") or "상시").strip(),
        "url": str(it.get("url") or "").strip(),
        "note": str(it.get("note") or "").strip(),
    }


def uniq(values):
    out = []
    for v in values:
        if v and v not in out:
            out.append(v)
    return out


def main():
    if not os.path.exists(SRC):
        print(f"{SRC} 없음 — 기존 {OUT} 그대로 둡니다.")
        return 0

    with open(SRC, encoding="utf-8") as f:
        raw = json.load(f)

    items = [x for x in (clean(it) for it in raw.get("items") or []) if x]
    # 마감 빠른 순, 마감이 없는 상시 공고는 뒤로
    items.sort(key=lambda x: (x["due"] == "", x["due"], x["title"]))

    missed = []
    for m in raw.get("missed") or []:
        if str(m.get("title") or "").strip():
            missed.append({
                "title": str(m.get("title")).strip(),
                "org": str(m.get("org") or "").strip(),
                "period": str(m.get("period") or "").strip(),
                "note": str(m.get("note") or "").strip(),
                "url": str(m.get("url") or "").strip(),
            })

    data = {
        "_안내": "남도 브리핑 지원사업 코너 데이터입니다. 손으로 고치지 말고 reports/grants/latest.json 을 고친 뒤 python collector/grants.py 를 실행하세요.",
        "updated": today().isoformat(),
        "basisDate": str(raw.get("basisDate") or today().isoformat()),
        "sample": bool(raw.get("sample")),
        "total": raw.get("total") or len(items),
        "sources": raw.get("sources") or {
            "bizinfo": "기업마당",
            "jntp": "전남테크노파크",
            "gjtp": "광주테크노파크",
        },
        "filters": {
            "regions": uniq(x["region"] for x in items),
            "sectors": uniq(x["sector"] for x in items),
        },
        "items": items,
        "missed": missed,
    }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{OUT} 갱신 — 공고 {len(items)}건, 놓치기 쉬운 공고 {len(missed)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
